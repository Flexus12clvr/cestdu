"""Contrôle avant publication. Code retour 1 si un contenu n'est pas publiable. Usage : python moteur/controle.py"""
import csv, sys
from datetime import date
from PIL import Image
from commun import PUBS, RACINE, REELS, SORTIES, charger

def verifier(c, jour):
    e, i, leg = [], c["id"], c["legende"] + "\n\n" + " ".join(c["hashtags"])
    if len(leg) > 2200: e.append(f"légende trop longue ({len(leg)})")
    if len(c["hashtags"]) > 5: e.append("plus de 5 hashtags")
    if not c["sources"] or not all(s["url"].startswith("https://") for s in c["sources"]): e.append("source manquante")
    if date.fromisoformat(c["a_revoir_le"]) < jour: e.append(f"faits à revérifier depuis le {c['a_revoir_le']}")
    if c.get("affiliation") and not leg.lower().startswith(("publicité", "collaboration commerciale")): e.append("mention commerciale absente en tête de légende")
    if not c.get("alt"): e.append("texte alternatif manquant")
    if i[0] == "P":
        im = sorted((SORTIES / "carrousels" / i).glob("*.jpg"))
        if len(im) != len(c["diapos"]): e.append(f"{len(im)} images pour {len(c['diapos'])} diapos")
        if len(im) > 10: e.append("plus de 10 images")
        if not (SORTIES / "carrousels" / i / ".empreinte").exists(): e.append("mise en page non contrôlée")
        for f in im:
            if Image.open(f).size != (1080, 1350) or f.stat().st_size > 8e6: e.append(f"{f.name} hors format")
    elif not (SORTIES / "reels" / f"{i}.mp4").exists(): e.append("vidéo absente")
    return e

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    plan = {r["id"]: date.fromisoformat(r["date"]) for r in csv.DictReader(open(RACINE / "data/planning.csv", encoding="utf8"))}
    ko = 0
    for c in charger(PUBS) + charger(REELS):
        e = verifier(c, plan.get(c["id"], date.today())); ko += bool(e)
        print(c["id"], "OK" if not e else "BLOQUÉ : " + " ; ".join(e))
    sys.exit(ko > 0)
