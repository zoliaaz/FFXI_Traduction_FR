"""Menus des missions (journal de missions) : fichiers « d_msg ».

Ces textes (titre + « Ordres de mission ») ne sont pas dans les DAT de dialogue mais dans des
fichiers de menu. Format (vérifié octet par octet sur ROM/176/70.DAT EN et ROM/178/59.DAT FR) :
  - en-tête de 0x40 octets (« d_msg », taille d'un enregistrement en 0x20, taille des données en 0x24) ;
  - données : chaque octet est inversé (XOR 0xFF) ;
  - enregistrements de taille fixe (0x280) : table de 3 champs, numéro, titre, description ;
    la description commence juste après le titre (arrondi à 4 octets) ;
  - les enregistrements inutilisés contiennent un texte japonais de remplissage (« ZLシナリオ1 »...).
Le texte est codé comme dans les dialogues (accents = 0x85 xx) mais le saut de ligne est 0x0A.

Principe, comme pour les dialogues : la structure reste celle du DAT anglais actuel ; pour chaque
enregistrement utilisé on met la traduction perso, sinon la VF officielle (même numéro), sinon
l'anglais. Fichiers : <dossier de travail>/menus.json (lots + réglage de largeur),
traductions_perso/menu_<lot>.json (vos traductions), overlays/traduction_fr/<chemin du DAT anglais>.
"""
import json
import os
import re
import struct
import textwrap
import time
from collections import Counter

import config
from ffxi_dialog import EncodeError, encode, tok_to_str

ENTETE = 0x40
LARGEUR_DEFAUT = 34  # largeur des lignes de l'anglais officiel (~34 caractères)
_REMPLISSAGE = re.compile(r"<\$(?!855C>)")  # texte japonais : enregistrement inutilisé


class FormatInconnu(ValueError):
    pass


# ---------------------------------------------------------------- texte
def vers_texte(b):
    """Octets d'une chaîne d_msg -> texte lisible et réversible (balises <XX>, <$XXXX>)."""
    out, i = [], 0
    while i < len(b):
        c = b[i]
        if c == 0x85 and i + 1 < len(b) and 0x9F <= b[i + 1] <= 0xDE:
            n = 2
        elif (0x81 <= c <= 0x9F or 0xE0 <= c <= 0xFC) and i + 1 < len(b):
            n = 2
        else:
            n = 1
        t = b[i:i + n]
        i += n
        if n == 2:
            out.append(tok_to_str(t))
        elif c == 0x0A:
            out.append("\n")
        elif 0x20 <= c < 0x7F:
            out.append(chr(c))
        else:
            out.append(f"<{c:02X}>")
    return "".join(out).replace("<$855C>", "œ")


def vers_octets(s):
    """Inverse de vers_texte. Lève EncodeError pour un caractère que le jeu ne sait pas afficher."""
    return b"\n".join(encode(p) for p in s.replace("\r", "").split("\n"))


def habiller(desc, largeur):
    """Coupe le corps d'une description en lignes de `largeur` caractères, avec la présentation de
    l'anglais : première ligne (« Ordres de mission : ») puis chaque ligne précédée d'un espace.
    largeur = 0 : texte laissé tel quel."""
    if not largeur:
        return desc
    tete, sep, corps = desc.partition("\n")
    if not sep or re.search(r"<[0-9A-F$]", corps):
        return desc
    plat = re.sub(r"\s*\n\s*", " ", corps).strip()
    lignes = textwrap.wrap(plat, width=largeur, break_long_words=False, break_on_hyphens=False)
    return tete + "".join("\n " + ligne for ligne in lignes)


# ---------------------------------------------------------------- fichiers d_msg
def _construire(p, taille):
    t = p["titre"] + b"\x00"
    d_off = 32 + 28 + (len(t) + 3) // 4 * 4
    d = p["desc"] + b"\x00"
    if d_off + 28 + len(d) > taille:
        raise ValueError("texte trop long pour l'enregistrement du jeu")
    r = bytearray(taille)
    struct.pack_into("<I", r, 0, 3)
    for k, (o, ty) in enumerate(((28, 1), (32, 0), (d_off, 0))):
        struct.pack_into("<II", r, 4 + 8 * k, o, ty)
    struct.pack_into("<I", r, 28, p["num"])
    r[32:60] = p["t_hdr"]
    r[60:60 + len(t)] = t
    r[d_off:d_off + 28] = p["d_hdr"]
    r[d_off + 28:d_off + 28 + len(d)] = d
    return bytes(r)


def _analyser(r, taille):
    try:
        n, = struct.unpack_from("<I", r, 0)
        ent = [struct.unpack_from("<II", r, 4 + 8 * k) for k in range(3)]
        if n != 3 or ent[0] != (28, 1) or ent[1] != (32, 0) or ent[2][1] != 0:
            raise ValueError
        p = {"num": struct.unpack_from("<I", r, 28)[0], "t_hdr": bytes(r[32:60]),
             "titre": bytes(r[60:r.index(b"\x00", 60)]), "d_hdr": bytes(r[ent[2][0]:ent[2][0] + 28])}
        p["desc"] = bytes(r[ent[2][0] + 28:r.index(b"\x00", ent[2][0] + 28)])
    except (ValueError, struct.error, IndexError):
        raise FormatInconnu("structure d'enregistrement non reconnue") from None
    if _construire(p, taille) != bytes(r):  # garde-fou : on sait réécrire ce fichier à l'identique
        raise FormatInconnu("structure d'enregistrement non reconnue (réécriture non identique)")
    return p


def lire(path):
    """Renvoie (en-tête, [enregistrements], taille d'un enregistrement)."""
    d = open(path, "rb").read()
    if d[:5] != b"d_msg" or len(d) < ENTETE + 8:
        raise FormatInconnu("ce n'est pas un fichier de menu (d_msg)")
    taille, donnees = struct.unpack_from("<II", d, 0x20)
    if taille < 64 or donnees % taille or ENTETE + donnees != len(d):
        raise FormatInconnu("tailles d'en-tête incohérentes")
    corps = bytes(b ^ 0xFF for b in d[ENTETE:])
    recs = [_analyser(corps[i * taille:(i + 1) * taille], taille) for i in range(donnees // taille)]
    return d[:ENTETE], recs, taille


def est_remplissage(titre_texte):
    return bool(_REMPLISSAGE.search(titre_texte))


# ---------------------------------------------------------------- réglages et lots
def _cfg_p():
    return os.path.join(config.sortie(), "menus.json")


def lire_cfg():
    try:
        d = json.load(open(_cfg_p(), encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    if not isinstance(d.get("paires"), list):
        d["paires"] = []
    if not isinstance(d.get("largeur"), int):
        d["largeur"] = LARGEUR_DEFAUT
    return d


def _ecrire_json(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as h:
        json.dump(data, h, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def _normaliser(rel):
    parts = [p for p in str(rel or "").strip().strip('"').replace("\\", "/").split("/") if p]
    if not parts or any(p in ("..", ".") or ":" in p for p in parts):
        raise ValueError("chemin invalide : indiquez-le depuis le dossier du jeu, ex. ROM\\176\\70.DAT")
    return parts


def _chemin_jeu(rel):
    parts = _normaliser(rel)
    p = os.path.join(config.jeu(), *parts)
    if not os.path.isfile(p):
        raise ValueError(f"fichier introuvable dans le dossier du jeu : {os.path.join(*parts)}")
    return p, "/".join(parts)


def _slug(nom):
    return re.sub(r"[^a-z0-9]+", "-", nom.lower()).strip("-") or "lot"


def _perso_p(nom):
    return os.path.join(config.sortie(), "traductions_perso", f"menu_{_slug(nom)}.json")


def _lire_perso(nom):
    try:
        d = json.load(open(_perso_p(nom), encoding="utf-8"))
    except (OSError, ValueError):
        return {"lignes": {}}
    if not isinstance(d.get("lignes"), dict):
        d["lignes"] = {}
    return d


def _paire(nom):
    p = next((x for x in lire_cfg()["paires"] if x["nom"] == nom), None)
    if not p:
        raise ValueError("lot de menus inconnu")
    return p


def ajouter_paire(nom, en, fr, ancien=None):
    nom = (nom or "").strip()
    if not nom:
        raise ValueError("donnez un nom au lot (ex. Zilart)")
    _, en_n = _chemin_jeu(en)
    _, fr_n = _chemin_jeu(fr)
    cfg = lire_cfg()
    cle = ancien or nom
    cfg["paires"] = [x for x in cfg["paires"] if x["nom"] not in (cle, nom)]
    cfg["paires"].append({"nom": nom, "en": en_n, "fr": fr_n})
    _ecrire_json(_cfg_p(), cfg)
    if ancien and ancien != nom and os.path.exists(_perso_p(ancien)) and not os.path.exists(_perso_p(nom)):
        os.replace(_perso_p(ancien), _perso_p(nom))


def supprimer_paire(nom):
    cfg = lire_cfg()
    cfg["paires"] = [x for x in cfg["paires"] if x["nom"] != nom]
    _ecrire_json(_cfg_p(), cfg)


def regler_largeur(n):
    cfg = lire_cfg()
    cfg["largeur"] = max(0, min(80, int(n)))
    _ecrire_json(_cfg_p(), cfg)


# ---------------------------------------------------------------- vues pour l'interface
def _charger_paire(p):
    h, en, taille = lire(_chemin_jeu(p["en"])[0])
    _, fr, taille_fr = lire(_chemin_jeu(p["fr"])[0])
    if taille != taille_fr:
        raise ValueError("les fichiers anglais et français n'ont pas la même taille d'enregistrement")
    if len(fr) > len(en):
        raise ValueError(
            f"le fichier français contient plus d'enregistrements que l'anglais "
            f"({len(fr)} contre {len(en)})"
        )
    # La structure de sortie suit toujours le DAT anglais. Si la VF est plus courte,
    # les enregistrements manquants sont représentés par None : ils seront traités
    # comme des traductions absentes et apparaîtront dans « À traduire ».
    fr.extend([None] * (len(en) - len(fr)))
    return h, en, fr, taille


def _lignes(p):
    """[{i, cle, en_titre, en_desc, fr_titre, fr_desc, perso, statut}] pour les enregistrements utilisés."""
    _, en, fr, _t = _charger_paire(p)
    perso = _lire_perso(p["nom"])["lignes"]
    out = []
    for i, (e, f) in enumerate(zip(en, fr)):
        te = vers_texte(e["titre"])
        if est_remplissage(te):
            continue
        tf = vers_texte(f["titre"]) if f is not None else ""
        vf = f is not None and not est_remplissage(tf)
        mien = perso.get(te)
        out.append({"i": i, "cle": te, "en_titre": te, "en_desc": vers_texte(e["desc"]),
                    "fr_titre": tf.rstrip("\t").replace("<09>", "").strip() if vf else None,
                    "fr_desc": vers_texte(f["desc"]) if vf else None,
                    "mon_titre": mien["titre"] if mien else "", "mon_desc": mien["desc"] if mien else "",
                    "statut": "perso" if mien else ("vf" if vf else "anglais")})
    return out


def lister_paires():
    cfg = lire_cfg()
    res = []
    for p in cfg["paires"]:
        info = dict(p, erreur=None, utilises=0, vf=0, perso=0, a_traduire=0)
        try:
            for l in _lignes(p):
                info["utilises"] += 1
                info[{"perso": "perso", "vf": "vf", "anglais": "a_traduire"}[l["statut"]]] += 1
        except (ValueError, OSError) as e:
            info["erreur"] = str(e)
        res.append(info)
    return {"largeur": cfg["largeur"], "paires": res}


def lignes(nom, filtre="tous"):
    out = _lignes(_paire(nom))
    sel = {"a_traduire": "anglais", "perso": "perso", "vf": "vf"}.get(filtre)
    for l in out:
        if l["statut"] != "perso":  # préremplissage : la VF officielle (à retoucher si besoin)
            l["mon_titre"] = l["fr_titre"] or ""
            l["mon_desc"] = l["fr_desc"] or ""
    return {"lignes": [l for l in out if not sel or l["statut"] == sel]}


def _verifier(titre, desc, largeur, modele, taille):
    """Construit l'enregistrement : lève ValueError / EncodeError si le jeu ne pourrait pas l'afficher."""
    return _construire(dict(modele, titre=vers_octets(titre), desc=vers_octets(habiller(desc, largeur))), taille)


def enregistrer(nom, cle, titre, desc):
    p = _paire(nom)
    _, en, fr, taille = _charger_paire(p)
    titre, desc = titre.replace("\r", "").strip(), desc.replace("\r", "").strip()
    if not titre or not desc:
        raise ValueError("le titre et la description ne peuvent pas être vides")
    modele = next((e for e in en if vers_texte(e["titre"]) == cle), None)
    if modele is None:
        raise ValueError("ligne introuvable dans le fichier anglais actuel")
    try:
        _verifier(titre, desc, lire_cfg()["largeur"], modele, taille)
    except EncodeError as e:
        raise ValueError(str(e)) from None
    d = _lire_perso(nom)
    d["lignes"][cle] = {"titre": titre, "desc": desc, "origine": "perso", "date": time.strftime("%Y-%m-%d %H:%M")}
    _ecrire_json(_perso_p(nom), d)


def retablir(nom, cle):
    d = _lire_perso(nom)
    if d["lignes"].pop(cle, None) is not None:
        _ecrire_json(_perso_p(nom), d)


# ---------------------------------------------------------------- génération
def generer_paire(p, largeur):
    h, en, fr, taille = _charger_paire(p)
    perso = _lire_perso(p["nom"])["lignes"]
    out, stats, rapport = [], Counter(), []
    for i, (e, f) in enumerate(zip(en, fr)):
        te = vers_texte(e["titre"])
        brut = _construire(e, taille)  # identique à l'enregistrement anglais d'origine
        if est_remplissage(te):
            out.append(brut)
            stats["remplissage"] += 1
            continue
        mien = perso.get(te)
        tf = vers_texte(f["titre"]) if f is not None else ""
        if mien:
            titre, desc, src = mien["titre"], mien["desc"], "perso"
        elif f is not None and not est_remplissage(tf):
            # la VF officielle termine parfois ses titres par une tabulation : retirée
            titre, desc, src = tf.replace("<09>", "").strip(), vers_texte(f["desc"]), "vf"
        else:
            out.append(brut)
            stats["anglais"] += 1
            rapport.append([i, te, "anglais : pas de VF ni de traduction perso"])
            continue
        try:
            out.append(_verifier(titre, desc, largeur, e, taille))
            stats[src] += 1
        except (ValueError, EncodeError) as ex:
            out.append(brut)
            stats["refus"] += 1
            rapport.append([i, te, f"{src} refusée : {ex}"])
    return h + bytes(b ^ 0xFF for b in b"".join(out)), stats, rapport


def generer():
    """Écrit le DAT de chaque lot dans overlays/traduction_fr/<chemin du DAT anglais>."""
    cfg = lire_cfg()
    res = []
    for p in cfg["paires"]:
        r = {"nom": p["nom"], "ok": False}
        try:
            data, stats, rapport = generer_paire(p, cfg["largeur"])
            sortie = os.path.join(config.sortie(), "overlays", "traduction_fr", *p["en"].split("/"))
            os.makedirs(os.path.dirname(sortie), exist_ok=True)
            tmp = sortie + ".tmp"
            with open(tmp, "wb") as h:
                h.write(data)
            os.replace(tmp, sortie)
            r.update(ok=True, sortie=os.path.relpath(sortie, config.sortie()), stats=dict(stats), rapport=rapport)
        except (ValueError, OSError) as e:
            r["erreur"] = str(e)
        res.append(r)
    return {"lots": res}
