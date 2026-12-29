"""Publication par l'API officielle Instagram. SIMULATION par défaut ; rien ne part sans --confirmer.
Jamais testé en réel. La publication à l'heure prévue est faite par robot.py.

Variables d'environnement (jamais dans un fichier du projet) :
  CESTDU_IG_JETON                 jeton du compte, « connexion unifiée » de Meta
  CESTDU_URL_MEDIAS               adresse https publique du dossier sorties/ (Instagram vient y chercher les fichiers)
  CESTDU_URL_VIDEOS               idem pour les .mp4 (facultatif : GitHub les sert avec un mauvais type, jsDelivr non)
Usage : python moteur/publier.py P07 [--confirmer]"""
import csv, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import date
from commun import PUBS, RACINE, REELS, SORTIES, charger
from controle import verifier

API = os.environ.get("CESTDU_IG_API", "https://graph.facebook.com/v27.0")
PLAN = RACINE / "data/planning.csv"
COMPTE = "cestdu.fr"

class ErreurApi(Exception):
    def __init__(self, texte, code): super().__init__(texte); self.code = code

def noter(i, statut, lien=""):
    lignes = list(csv.DictReader(open(PLAN, encoding="utf8"))); ligne = next(l for l in lignes if l["id"] == i)
    ligne["statut"], ligne["lien"] = statut, lien
    with open(PLAN, "w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, lignes[0].keys(), lineterminator="\n"); w.writeheader(); w.writerows(lignes)

def appel(chemin, methode="POST", **p):
    req = urllib.request.Request(f"{API}/{chemin}" + ("" if methode == "POST" else "?" + urllib.parse.urlencode(p)), method=methode,
        data=urllib.parse.urlencode(p).encode() if methode == "POST" else None, headers={"Authorization": f"Bearer {os.environ['CESTDU_IG_JETON'].strip()}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return json.load(r)
    except urllib.error.HTTPError as e:  # le message d'Instagram, jamais le jeton
        raise ErreurApi(f"Instagram répond {e.code} : {e.read().decode('utf8', 'replace')[:400]}", e.code) from None

def compte():
    """Le compte de la page parmi ceux que le jeton autorise ; aucun autre ne peut recevoir une publication."""
    vus = appel("me/assigned_instagram_accounts", "GET", fields="id,username")["data"]
    for d in vus:
        if d["username"] == COMPTE: return d
    raise SystemExit(f"Le jeton donne accès à {[d['username'] for d in vus]}, pas à « {COMPTE} »")

def deja_en_ligne(ig, legende):
    """Lien de la publication si la même légende est déjà sur le compte : évite un doublon après une panne."""
    debut = legende.strip()[:80]
    return next((m.get("permalink", m["id"]) for m in appel(f"{ig}/media", "GET", fields="caption,permalink", limit=25)["data"] if (m.get("caption") or "").strip()[:80] == debut), None)

def image(ig, url, alt):
    p = dict(image_url=url, is_carousel_item="true")
    try: return appel(f"{ig}/media", **p, alt_text=alt)["id"]
    except ErreurApi as e:  # texte alternatif refusé sur un carrousel : on publie sans
        if e.code != 400: raise
        return appel(f"{ig}/media", **p)["id"]

def attendre(cid):
    for _ in range(40):
        s = appel(cid, "GET", fields="status_code")["status_code"]
        if s == "FINISHED": return
        if s in ("ERROR", "EXPIRED"): raise SystemExit(f"Instagram a refusé le média : {s}")
        time.sleep(8)
    raise SystemExit("Traitement trop long côté Instagram, rien n'a été publié")

def main(i, confirmer):
    c = {x["id"]: x for x in charger(PUBS) + charger(REELS)}.get(i)
    if c is None: raise SystemExit(f"{i} : contenu inconnu")
    lignes = list(csv.DictReader(open(PLAN, encoding="utf8"))); ligne = next((l for l in lignes if l["id"] == i), None)
    if ligne is None: raise SystemExit(f"{i} n'est pas dans data/planning.csv")
    if ligne["statut"] != "pret": raise SystemExit(f"{i} est « {ligne['statut']} » : refus de publier deux fois")
    if e := verifier(c, date.today()): raise SystemExit(f"{i} bloqué : " + " ; ".join(e))
    base = os.environ.get("CESTDU_URL_MEDIAS", "https://EXEMPLE.invalid").rstrip("/")
    leg = c["legende"] + "\n\n" + " ".join(c["hashtags"])
    if i[0] == "P": urls = [f"{base}/carrousels/{i}/{f.name}" for f in sorted((SORTIES / "carrousels" / i).glob("*.jpg"))]
    else: urls = [f"{os.environ.get('CESTDU_URL_VIDEOS', base).rstrip('/')}/reels/{i}.mp4"]
    if not confirmer:
        print("SIMULATION, rien n'est envoyé.\n" + "\n".join(urls) + "\n\n" + leg); return
    ig = compte()["id"]
    if lien := deja_en_ligne(ig, leg): noter(i, "publie", lien); print("Déjà en ligne, rien renvoyé :", lien); return
    if i[0] == "P":
        enfants = [image(ig, u, f'{c["alt"]} Image {n}.') for n, u in enumerate(urls, 1)]
        for e in enfants: attendre(e)
        cid = appel(f"{ig}/media", media_type="CAROUSEL", children=",".join(enfants), caption=leg)["id"]
    else: cid = appel(f"{ig}/media", media_type="REELS", video_url=urls[0], cover_url=f"{base}/reels/{i}_couverture.jpg", caption=leg)["id"]
    attendre(cid)
    mid = appel(f"{ig}/media_publish", creation_id=cid)["id"]
    noter(i, "publie", mid)  # noté tout de suite : protège d'une double publication
    lien = appel(mid, "GET", fields="permalink").get("permalink", mid); noter(i, "publie", lien); print("Publié :", lien)

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    ids = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(ids) != 1: raise SystemExit(__doc__)
    main(ids[0], "--confirmer" in sys.argv)
