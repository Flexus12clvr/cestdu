"""Publie ce qui est arrivé à l'heure prévue dans data/planning.csv. Lancé par GitHub Actions (.github/workflows/publier.yml).
Usage : python moteur/robot.py              publie si CESTDU_ACTIF vaut « oui », sinon dit seulement ce qui partirait
        python moteur/robot.py --verifier   teste le jeton, le compte et l'accès aux fichiers, sans rien publier"""
import csv, os, sys, urllib.request
from datetime import datetime, timedelta
import publier
from commun import SORTIES

RETARD_MAX = timedelta(hours=20)

def trier(lignes, maintenant):
    """(à publier, manqués). Au-delà de 20 h de retard on ne publie plus : deux contenus se suivraient de trop près."""
    dus = [(datetime.fromisoformat(f'{l["date"]} {l["heure"]}'), l["id"]) for l in lignes if l["statut"] == "pret"]
    return [i for d, i in dus if d <= maintenant <= d + RETARD_MAX], [i for d, i in dus if maintenant > d + RETARD_MAX]

def verifier():
    j = os.environ.get("CESTDU_IG_JETON", "").strip()
    if not j: raise SystemExit("Secret CESTDU_IG_JETON absent ou vide : vérifier son nom exact dans GitHub")
    if len(j.split()) > 1 or not j.isascii(): raise SystemExit("Le secret contient autre chose que le jeton (espace, retour à la ligne ou accent)")
    ig = publier.compte()["id"]
    publier.appel(f"{ig}/content_publishing_limit", "GET"); publier.appel(f"{ig}/media", "GET", fields="caption,permalink", limit=1)
    prochain = next((f'{l["id"]} le {l["date"]} à {l["heure"]}' for l in csv.DictReader(open(publier.PLAN, encoding="utf8")) if l["statut"] == "pret"), "aucun")
    bilan = f"robot {'ACTIF' if os.environ.get('CESTDU_ACTIF') == 'oui' else 'EN PAUSE'}, prochain : {prochain}, compte {publier.COMPTE} relié, publication autorisée"
    try:
        d = publier.appel("debug_token", "GET", input_token=j)["data"]
        if "instagram_content_publish" not in d.get("scopes", ["instagram_content_publish"]): raise SystemExit("Il manque l'autorisation instagram_content_publish")
        bilan += ", jeton " + (f"valable jusqu'au {datetime.fromtimestamp(d['expires_at']):%d/%m/%Y}" if d.get("expires_at") else "sans date de fin")
    except publier.ErreurApi: bilan += ", échéance du jeton inconnue"
    base = os.environ["CESTDU_URL_MEDIAS"].rstrip("/"); videos = os.environ.get("CESTDU_URL_VIDEOS", base).rstrip("/"); ko = 0
    fichiers = [f for m in ("carrousels/P*/*.jpg", "reels/*.mp4", "reels/*.jpg") for f in sorted(SORTIES.glob(m))]
    for f in fichiers:
        u = f"{videos if f.suffix == '.mp4' else base}/{f.relative_to(SORTIES).as_posix()}"
        try:
            with urllib.request.urlopen(urllib.request.Request(u, method="HEAD"), timeout=30) as r: genre = r.headers.get("Content-Type", "")
        except OSError as e: genre = str(e)
        if not genre.startswith("image/jpeg" if f.suffix == ".jpg" else "video/mp4"): ko += 1; print("KO", u, genre)
    print(f"::{'error' if ko else 'notice'}::{bilan}, {len(fichiers) - ko} fichiers accessibles sur {len(fichiers)}"); sys.exit(ko > 0)

def main():
    from zoneinfo import ZoneInfo
    maintenant = datetime.now(ZoneInfo("Europe/Paris")).replace(tzinfo=None); actif = os.environ.get("CESTDU_ACTIF") == "oui"
    a_publier, manques = trier(list(csv.DictReader(open(publier.PLAN, encoding="utf8"))), maintenant)
    print(f"{maintenant:%d/%m/%Y %H:%M}", "| robot", "actif" if actif else "en pause", "| à publier :", a_publier, "| manqués :", manques)
    if not actif: return
    for i in manques: publier.noter(i, "manque")
    for i in a_publier[:1]:
        publier.main(i, True)
    if manques: raise SystemExit(f"Non publiés, à replacer dans le planning : {manques}")  # l'échec déclenche un e-mail de GitHub

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    try: verifier() if "--verifier" in sys.argv else main()
    except (Exception, SystemExit) as e:  # cause affichée dans le résumé GitHub, sans le jeton
        if isinstance(e, SystemExit) and not isinstance(e.code, str): raise
        t = f"{type(e).__name__} : {e}".replace(os.environ.get("CESTDU_IG_JETON", "").strip() or "\0", "***").replace("\n", " ")
        print(f"::error::{t}"); sys.exit(1)
