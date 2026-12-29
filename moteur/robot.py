"""Publie ce qui est arrivé à l'heure prévue dans data/planning.csv. Lancé par GitHub Actions (.github/workflows/publier.yml).
Usage : python moteur/robot.py              publie si CESTDU_ACTIF vaut « oui », sinon dit seulement ce qui partirait
        python moteur/robot.py --verifier   teste le jeton, le compte et l'accès aux fichiers, sans rien publier"""
import csv, os, sys, urllib.request
from datetime import datetime, timedelta
import publier
from commun import SORTIES

COMPTE, RETARD_MAX = "cestdu.fr", timedelta(hours=20)

def trier(lignes, maintenant):
    """(à publier, manqués). Au-delà de 20 h de retard on ne publie plus : deux contenus se suivraient de trop près."""
    dus = [(datetime.fromisoformat(f'{l["date"]} {l["heure"]}'), l["id"]) for l in lignes if l["statut"] == "pret"]
    return [i for d, i in dus if d <= maintenant <= d + RETARD_MAX], [i for d, i in dus if maintenant > d + RETARD_MAX]

def verifier():
    j = os.environ.get("CESTDU_IG_JETON", "").strip()
    if not j: raise SystemExit("Secret CESTDU_IG_JETON absent ou vide : vérifier son nom exact dans GitHub")
    if len(j.split()) > 1 or not j.isascii(): raise SystemExit("Le secret contient autre chose que le jeton (espace, retour à la ligne ou accent)")
    genre = ("jeton Facebook, il faut celui de la connexion Instagram" if j.startswith("EAA") else "chiffres seulement : c'est un identifiant" if j.isdigit()
             else "clé secrète de l'application, pas un jeton" if len(j) == 32 and all(x in "0123456789abcdef" for x in j.lower())
             else "" if j.startswith("IG") and len(j) > 100 else "jeton Instagram incomplet" if j.startswith("IG") else "ne commence pas par IG")
    if genre: raise SystemExit(f"Mauvaise valeur dans CESTDU_IG_JETON : {genre}")
    nom = publier.compte()["username"]
    if nom != COMPTE: raise SystemExit(f"Le jeton appartient à « {nom} », pas à « {COMPTE} »")
    print("Jeton valide, compte", nom); base = os.environ["CESTDU_URL_MEDIAS"].rstrip("/"); videos = os.environ.get("CESTDU_URL_VIDEOS", base).rstrip("/"); ko = 0
    fichiers = [f for m in ("carrousels/P*/*.jpg", "reels/*.mp4", "reels/*.jpg") for f in sorted(SORTIES.glob(m))]
    for f in fichiers:
        u = f"{videos if f.suffix == '.mp4' else base}/{f.relative_to(SORTIES).as_posix()}"
        try:
            with urllib.request.urlopen(urllib.request.Request(u, method="HEAD"), timeout=30) as r: genre = r.headers.get("Content-Type", "")
        except OSError as e: genre = str(e)
        if not genre.startswith("image/jpeg" if f.suffix == ".jpg" else "video/mp4"): ko += 1; print("KO", u, genre)
    print(len(fichiers) - ko, "fichiers accessibles sur", len(fichiers)); sys.exit(ko > 0)

def main():
    from zoneinfo import ZoneInfo
    maintenant = datetime.now(ZoneInfo("Europe/Paris")).replace(tzinfo=None); actif = os.environ.get("CESTDU_ACTIF") == "oui"
    a_publier, manques = trier(list(csv.DictReader(open(publier.PLAN, encoding="utf8"))), maintenant)
    print(f"{maintenant:%d/%m/%Y %H:%M}", "| robot", "actif" if actif else "en pause", "| à publier :", a_publier, "| manqués :", manques)
    if not actif: return
    for i in manques: publier.noter(i, "manque")
    for i in a_publier[:1]:
        if publier.compte()["username"] != COMPTE: raise SystemExit("Mauvais compte, rien n'est envoyé")
        publier.main(i, True)
    if manques: raise SystemExit(f"Non publiés, à replacer dans le planning : {manques}")  # l'échec déclenche un e-mail de GitHub

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    try: verifier() if "--verifier" in sys.argv else main()
    except (Exception, SystemExit) as e:  # cause affichée dans le résumé GitHub, sans le jeton
        if isinstance(e, SystemExit) and not isinstance(e.code, str): raise
        t = f"{type(e).__name__} : {e}".replace(os.environ.get("CESTDU_IG_JETON", "").strip() or "\0", "***").replace("\n", " ")
        print(f"::error::{t}"); sys.exit(1)
