"""Fusion de traductions perso venues d'un autre dossier de travail (ex. un dépôt GitHub).

Fichiers importés : ceux de traductions_perso/ (050.json, 252.json, commun.json...).
Le nom du fichier donne la cible : numéro de zone sur 3 chiffres, ou « commun ».

Pour chaque ligne importée (clé = texte anglais) :
  - absente chez vous                 -> ajoutée tout de suite ;
  - même traduction des deux côtés    -> rien à faire ;
  - traductions différentes (conflit) -> RIEN n'est modifié : le conflit est mis de côté dans
    <dossier de travail>/fusion/conflits.json, à trancher quand vous voulez (même après avoir
    fermé l'outil) : garder la vôtre ou prendre l'importée, ligne par ligne ou en bloc.
  - « garder la mienne » est mémorisé : réimporter le même fichier ne reposera pas la question.

Avant de modifier un fichier de traductions perso, une copie datée est faite dans sauvegardes/
(perso_<date>_<cible>.json, les 60 dernières sont gardées).
"""
import hashlib
import json
import os
import re
import shutil
import threading
import uuid
from collections import Counter
from datetime import datetime

VERROU = threading.Lock()
GARDER = 60
CHOIX = ("locale", "importee", "recente")
_NOM = re.compile(r"^(\d{1,3})\.json$")


def cible_depuis_nom(nom):
    """'050.json' -> '050' ; 'commun.json' -> 'commun' ; autre nom -> None."""
    nom = os.path.basename(str(nom or "")).strip().lower()
    if nom == "commun.json":
        return "commun"
    m = _NOM.match(nom)
    if m and int(m.group(1)) <= 255:
        return f"{int(m.group(1)):03d}"
    return None


def _chemin(perso_dir, cible):
    return os.path.join(perso_dir, f"{cible}.json")


def _lire_json(p, defaut):
    try:
        with open(p, encoding="utf-8") as h:
            d = json.load(h)
        return d if isinstance(d, dict) else defaut
    except (OSError, ValueError):
        return defaut


def _ecrire_json(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as h:
        json.dump(data, h, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def _charger(perso_dir, cible):
    d = _lire_json(_chemin(perso_dir, cible), {})
    if not isinstance(d.get("lignes"), dict):
        d["lignes"] = {}
    return d


def _etat(fusion_dir):
    d = _lire_json(os.path.join(fusion_dir, "conflits.json"), {})
    if not isinstance(d.get("conflits"), list):
        d["conflits"] = []
    if not isinstance(d.get("refuses"), list):
        d["refuses"] = []
    return d


def _ecrire_etat(fusion_dir, etat):
    _ecrire_json(os.path.join(fusion_dir, "conflits.json"), etat)


def _sauvegarder_fichier(perso_dir, sauv_dir, cible):
    p = _chemin(perso_dir, cible)
    if not sauv_dir or not os.path.exists(p):
        return
    os.makedirs(sauv_dir, exist_ok=True)
    dest = os.path.join(sauv_dir, f"perso_{datetime.now():%Y-%m-%d_%H-%M-%S}_{cible}.json")
    shutil.copy2(p, dest)
    vieilles = sorted(f for f in os.listdir(sauv_dir) if f.startswith("perso_") and f.endswith(".json"))
    for f in vieilles[:-GARDER]:
        os.remove(os.path.join(sauv_dir, f))


def _valide(v):
    return isinstance(v, dict) and isinstance(v.get("texte"), str) and v["texte"].strip() != ""


def _norm(t):
    return (t or "").replace("\r", "").strip()


def _h(cible, en, texte):
    return hashlib.sha1(f"{cible}\0{en}\0{_norm(texte)}".encode("utf-8")).hexdigest()


def _plus_recente(mien, imp):
    """'importee', 'locale', ou None (dates égales ou absentes des deux côtés)."""
    if mien is None:
        return "importee"
    dm, di = mien.get("date") or "", imp.get("date") or ""
    if di > dm:
        return "importee"
    if dm > di:
        return "locale"
    return None


def importer(perso_dir, fusion_dir, sauv_dir, fichiers):
    """fichiers : [{"nom": "050.json", "donnees": {...}}]. Renvoie un bilan (compteurs)."""
    bilan = {"ajoutees": 0, "identiques": 0, "conflits": 0, "en_attente": 0, "refuses": 0,
             "invalides": 0, "ignores": []}
    with VERROU:
        etat = _etat(fusion_dir)
        refuses = set(etat["refuses"])
        attente = {_h(c["cible"], c["en"], c["importee"]["texte"]) for c in etat["conflits"]}
        for f in fichiers or []:
            nom = (f or {}).get("nom") or "?"
            d = (f or {}).get("donnees")
            cible = cible_depuis_nom(nom)
            if cible is None or not isinstance(d, dict) or not isinstance(d.get("lignes"), dict):
                bilan["ignores"].append(str(nom))
                continue
            local, modifie = _charger(perso_dir, cible), False
            for en, v in d["lignes"].items():
                if not isinstance(en, str) or not _valide(v):
                    bilan["invalides"] += 1
                    continue
                v = dict(v, texte=v["texte"].replace("\r", ""))
                mien = local["lignes"].get(en)
                if not _valide(mien):
                    local["lignes"][en] = v
                    modifie = True
                    bilan["ajoutees"] += 1
                elif _norm(mien["texte"]) == _norm(v["texte"]):
                    bilan["identiques"] += 1
                else:
                    h = _h(cible, en, v["texte"])
                    if h in refuses:
                        bilan["refuses"] += 1
                    elif h in attente:
                        bilan["en_attente"] += 1
                    else:
                        etat["conflits"].append({
                            "id": uuid.uuid4().hex[:10], "cible": cible, "en": en, "importee": v,
                            "source": str(nom), "date_import": datetime.now().strftime("%Y-%m-%d %H:%M")})
                        attente.add(h)
                        bilan["conflits"] += 1
            if modifie:
                _sauvegarder_fichier(perso_dir, sauv_dir, cible)
                _ecrire_json(_chemin(perso_dir, cible), local)
        _ecrire_etat(fusion_dir, etat)
    return bilan


def _purger(etat, perso_dir, cache):
    """Retire les conflits devenus sans objet (vous avez entre-temps saisi la même traduction)."""
    garde = []
    for c in etat["conflits"]:
        if c["cible"] not in cache:
            cache[c["cible"]] = _charger(perso_dir, c["cible"])
        mien = cache[c["cible"]]["lignes"].get(c["en"])
        if _valide(mien) and _norm(mien["texte"]) == _norm(c["importee"]["texte"]):
            continue
        garde.append(c)
    return len(garde) != len(etat["conflits"]), garde


def lister(perso_dir, fusion_dir, offset=0, limit=20, cible=""):
    with VERROU:
        etat, cache = _etat(fusion_dir), {}
        change, etat["conflits"] = _purger(etat, perso_dir, cache)
        if change:
            _ecrire_etat(fusion_dir, etat)
        par = Counter(c["cible"] for c in etat["conflits"])
        sel = sorted((c for c in etat["conflits"] if not cible or c["cible"] == cible), key=lambda c: c["cible"])
        out = []
        for c in sel[offset:offset + limit]:
            mien = cache[c["cible"]]["lignes"].get(c["en"])
            mien = mien if _valide(mien) else None
            imp = c["importee"]
            out.append({
                "id": c["id"], "cible": c["cible"], "en": c["en"], "source": c.get("source", ""),
                "locale": {"texte": mien["texte"] if mien else "", "date": (mien or {}).get("date", ""),
                           "origine": (mien or {}).get("origine", "")},
                "importee": {"texte": imp["texte"], "date": imp.get("date", ""), "origine": imp.get("origine", "")},
                "plus_recente": _plus_recente(mien, imp)})
        return {"total": len(sel), "total_general": len(etat["conflits"]),
                "cibles": dict(sorted(par.items())), "conflits": out}


def resoudre(perso_dir, fusion_dir, sauv_dir, choix, ids=None, cible=""):
    """choix : 'locale' (garder la mienne), 'importee', 'recente' (la plus récente ; si les dates
    sont égales ou absentes, le conflit reste en attente).
    ids : conflits visés ; sinon tous (ou ceux de `cible`)."""
    if choix not in CHOIX:
        raise ValueError("choix inconnu")
    with VERROU:
        etat, cache = _etat(fusion_dir), {}
        refuses = set(etat["refuses"])
        ids = set(ids) if ids is not None else None
        garde, modifiees = [], set()
        n = {"locale": 0, "importee": 0, "egalites": 0}
        for c in etat["conflits"]:
            vise = c["id"] in ids if ids is not None else (not cible or c["cible"] == cible)
            if not vise:
                garde.append(c)
                continue
            if c["cible"] not in cache:
                cache[c["cible"]] = _charger(perso_dir, c["cible"])
            lignes = cache[c["cible"]]["lignes"]
            mien = lignes.get(c["en"])
            mien = mien if _valide(mien) else None
            imp = c["importee"]
            if mien and _norm(mien["texte"]) == _norm(imp["texte"]):
                continue  # déjà identiques : le conflit n'a plus d'objet
            ch = _plus_recente(mien, imp) if choix == "recente" else choix
            if ch is None:
                garde.append(c)
                n["egalites"] += 1
            elif ch == "importee":
                lignes[c["en"]] = dict(imp)
                modifiees.add(c["cible"])
                n["importee"] += 1
            else:
                refuses.add(_h(c["cible"], c["en"], imp["texte"]))
                n["locale"] += 1
        for cb in sorted(modifiees):
            _sauvegarder_fichier(perso_dir, sauv_dir, cb)
            _ecrire_json(_chemin(perso_dir, cb), cache[cb])
        etat["conflits"], etat["refuses"] = garde, sorted(refuses)
        _ecrire_etat(fusion_dir, etat)
        return {"gardees": n["locale"], "importees": n["importee"], "egalites": n["egalites"],
                "restants": len(garde)}
