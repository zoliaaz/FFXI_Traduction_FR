"""Missions : plages de lignes (début → fin) par zone, et mode de génération.

Stockage : <dossier de travail>/missions.json
  {"missions": [{"id", "nom", "extension", "zone", "debut", "fin",
                 "debut_texte", "fin_texte", "note"}]}
Les bornes sont retrouvées par leur TEXTE anglais (debut_texte / fin_texte) : la plage
survit à une renumérotation des lignes après une mise à jour d'Horizon. Les numéros
debut / fin ne servent qu'à départager des textes identiques.

Mode de génération (config.json, clé "mode_generation") :
  "tout"     : toutes les lignes ayant une VF ;
  "missions" : seulement les lignes comprises dans une mission marquée.
"""
import json
import os
import shutil
import uuid
from datetime import datetime

import config

EXTENSIONS = ["San d'Oria", "Bastok", "Windurst", "Rise of the Zilart", "Chains of Promathia",
              "Treasures of Aht Urhgan", "Wings of the Goddess", "Quête", "Autre"]


def chemin():
    return os.path.join(config.sortie(), "missions.json")


def lire():
    try:
        return json.load(open(chemin(), encoding="utf-8")).get("missions", [])
    except (OSError, ValueError):
        return []


GARDER = 30  # nombre de sauvegardes automatiques conservées


def sauvegarder():
    """Copie datée de missions.json dans <dossier de travail>/sauvegardes/ (avant chaque modification)."""
    if not os.path.exists(chemin()):
        return None
    d = os.path.join(config.sortie(), "sauvegardes")
    os.makedirs(d, exist_ok=True)
    dest = os.path.join(d, "missions_" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + ".json")
    shutil.copy2(chemin(), dest)
    vieilles = sorted(f for f in os.listdir(d) if f.startswith("missions_") and f.endswith(".json"))
    for f in vieilles[:-GARDER]:
        os.remove(os.path.join(d, f))
    return dest


def ecrire(ms):
    sauvegarder()
    tmp = chemin() + ".tmp"
    json.dump({"missions": ms}, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, chemin())


def importer(donnees):
    """Fusionne une liste de missions exportée. Une mission déjà présente (même zone et
    mêmes textes de début/fin) n'est pas dupliquée. Renvoie (ajoutées, déjà présentes, invalides)."""
    ms = lire()
    cle = lambda m: (int(m["zone"]), m.get("debut_texte"), m.get("fin_texte"))  # noqa: E731
    deja = {cle(m) for m in ms}
    ids = {m["id"] for m in ms}
    ajout = doublon = invalide = 0
    for m in donnees:
        try:
            if not (m.get("debut_texte") and m.get("fin_texte")) or int(m["zone"]) < 0:
                raise ValueError
            k = cle(m)
        except (KeyError, TypeError, ValueError):
            invalide += 1
            continue
        if k in deja:
            doublon += 1
            continue
        m = dict(m)
        if not m.get("id") or m["id"] in ids:
            m["id"] = uuid.uuid4().hex[:8]
        ms.append(m); deja.add(k); ids.add(m["id"]); ajout += 1
    if ajout:
        ecrire(ms)
    return ajout, doublon, invalide


def mode():
    return config.charger().get("mode_generation", "tout")


def regler_mode(m):
    cfg = config.charger()
    cfg["mode_generation"] = "missions" if m == "missions" else "tout"
    config.sauver(cfg)


def _trouver(textes, cible, pres_de):
    if pres_de is not None and 0 <= pres_de < len(textes) and textes[pres_de] == cible:
        return pres_de
    idx = [i for i, t in enumerate(textes) if t == cible]
    if not idx:
        return None
    return min(idx, key=lambda i: abs(i - (pres_de or 0)))


def resoudre(m, textes_en):
    """(début, fin) actuels de la mission dans la liste des textes EN de sa zone, ou None."""
    a = _trouver(textes_en, m.get("debut_texte"), m.get("debut"))
    b = _trouver(textes_en, m.get("fin_texte"), m.get("fin"))
    if a is None or b is None or b < a:
        return None
    return a, b


def plages_zone(zone, textes_en):
    out = []
    for m in lire():
        if int(m["zone"]) == int(zone):
            r = resoudre(m, textes_en)
            if r:
                out.append(r)
    return sorted(out)


def arg_seulement(plages):
    return ",".join(f"{a}-{b}" for a, b in plages)


def enregistrer(zone, debut, fin, nom, extension, textes_en, mid=None, note=""):
    if fin < debut:
        debut, fin = fin, debut
    ms = lire()
    m = next((x for x in ms if x["id"] == mid), None) if mid else None
    if m is None:
        m = {"id": uuid.uuid4().hex[:8]}
        ms.append(m)
    m.update({"nom": nom.strip() or "Sans nom", "extension": extension, "zone": int(zone),
              "debut": debut, "fin": fin, "debut_texte": textes_en[debut], "fin_texte": textes_en[fin],
              "note": note})
    ecrire(ms)
    return m


def supprimer(mid):
    ecrire([m for m in lire() if m["id"] != mid])
