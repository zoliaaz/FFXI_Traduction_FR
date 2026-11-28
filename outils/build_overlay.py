"""Construit un DAT de dialogue « EN actuel + VF officielle » pour XIPivot.

Usage :
  python build_overlay.py <EN.DAT> <FR.DAT> <alignement.csv> <sortie.DAT>
                          [--min haute|moyenne|faible] [--rapport rapport.csv]

Principe : la structure (nombre et ordre des entrées) reste celle du DAT anglais
actuel, donc les ID envoyés par le serveur restent valides. Pour chaque entrée
anglaise ayant une VF alignée, on copie les octets bruts de l'entrée française
officielle, uniquement si sa structure est compatible :
  - même nombre d'invites <7F:31> et d'attentes d'animation <7F:34>/<7F:36> ;
  - même nombre de menus <0B> et même nombre d'options dans le menu ;
  - mêmes paramètres <0A:xx> (nombres) et <0C:xx> (choix), en multiset ;
  - présence du nom du joueur <08> des deux côtés ou d'aucun.
Sinon l'anglais est conservé et la raison est notée dans le rapport.
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ffxi_dialog import EncodeError, decode, encode, read_raw_entries, tokenize, write_dat  # noqa: E402

ORDER = {"haute": 3, "moyenne": 2, "faible": 1}
TAG = re.compile(r"<[^>]+>")


def options(s):
    """Nombre d'options du dernier menu <0B> (séparées par des sauts de ligne)."""
    if "<0B>" not in s:
        return 0
    tail = s.rsplit("<0B>", 1)[1]
    tail = re.sub(r"<7F:31>.*$", "", tail, flags=re.S)
    return len([x for x in tail.split("\n") if x.strip()])


def structure(s):
    tags = TAG.findall(s)
    return {
        "invites": sum(t == "<7F:31>" for t in tags),
        "attentes": sum(t.startswith(("<7F:34", "<7F:36")) for t in tags),
        "menus": sum(t == "<0B>" for t in tags),
        "options": options(s),
        "params": Counter(t for t in tags if t.startswith(("<0A:", "<0C:"))),
        "joueur": "<08>" in tags,
    }


def incompatibilite(en, fr):
    a, b = structure(en), structure(fr)
    for k in ("invites", "attentes", "menus", "options", "params", "joueur"):
        if a[k] != b[k]:
            return k
    return None


def _is_field(t):
    return t[0] == 0x01 and len(t) >= 2 and len(t) == 2 + t[1]


def champs_objets(toks):
    """Indices des champs de référence (objets, objets clés...) : longueur >= 2
    et non suivis d'un choix [a/b] (ceux-là sont des accords)."""
    out = []
    for k, t in enumerate(toks):
        if _is_field(t) and t[1] >= 2 and not (k + 1 < len(toks) and toks[k + 1] == b"["):
            out.append(k)
    return out


def objets_en_anglais(en_raw, fr_raw):
    """Phrase FR + champs d'objets au format EN (copiés de la ligne EN, dans l'ordre).
    Retire les articles automatiques FR (champs de longueur 1) et résout les accords
    [masc/fém] liés à un objet en gardant la première forme.
    Renvoie les octets, ou None si le nombre d'objets diffère."""
    et, _ = tokenize(en_raw)
    ft, rest = tokenize(fr_raw)
    eo = [et[k] for k in champs_objets(et)]
    fo = champs_objets(ft)
    if len(eo) != len(fo):
        return None
    repl = dict(zip(fo, eo))
    out, k = [], 0
    while k < len(ft):
        t = ft[k]
        if k in repl:
            out.append(repl[k]); k += 1
        elif _is_field(t) and t[1] == 1:  # article automatique FR
            k += 1
            if k < len(ft) and ft[k] == b" ":
                k += 1
        elif _is_field(t) and k + 1 < len(ft) and ft[k + 1] == b"[":
            # accord lié à l'objet : [a/b] -> a
            k += 2
            first, seen_slash = [], False
            while k < len(ft) and ft[k] != b"]":
                if ft[k] == b"/":
                    seen_slash = True
                elif not seen_slash:
                    first.append(ft[k])
                k += 1
            out.extend(first); k += 1
        else:
            out.append(t); k += 1
    return b"".join(out) + b"\x00" + rest


def lire_alignement(path):
    return {int(r["en_id"]): r for r in csv.DictReader(open(path, encoding="utf-8"), delimiter=";")}


def lire_perso(path):
    """Base perso : {"lignes": {texte_EN_décodé: {"texte": ..., "origine": ...}}}.
    Renvoie (communes, zone) : communes = commun.json du même dossier."""
    def lit(p):
        if p and os.path.exists(p):
            return json.load(open(p, encoding="utf-8")).get("lignes", {})
        return {}
    if not path:
        return {}, {}
    return lit(os.path.join(os.path.dirname(path), "commun.json")), lit(path)


def ligne_se(raw, fr_raw, r, min_conf="faible", objets_fr=False, garder_15=False):
    """VF SE prête à écrire pour une entrée EN.
    Renvoie (octets ou None, raison du refus ou None, [infos])."""
    if not r or not r["fr_id"]:
        return None, "sans_vf", []
    if ORDER[r["confiance"]] < ORDER[min_conf]:
        return None, "confiance", []
    fraw = fr_raw[int(r["fr_id"])]
    e_txt, f_txt = decode(raw), decode(fraw)
    info = []
    why = incompatibilite(e_txt, f_txt)
    if not why and len(champs_objets(tokenize(raw)[0])) != len(champs_objets(tokenize(fraw)[0])):
        why = "objet"
    if not why and not objets_fr and any(_is_field(t) for t in tokenize(fraw)[0]):
        conv = objets_en_anglais(raw, fraw)
        if conv is None:
            why = "objet"
        else:
            fraw = conv
            info.append("objets_convertis")
    if not why and not garder_15 and "<15>" in f_txt:
        toks, rest = tokenize(fraw)
        fraw = b"".join(t for t in toks if t != b"\x15") + b"\x00" + rest
        info.append("15_retires")
    if why:
        return None, why, info
    return fraw, None, info


def valider_texte(en_raw, texte):
    """Contrôle une traduction saisie à la main pour l'entrée EN donnée.
    Renvoie (octets prêts à écrire, None) ou (None, raison lisible)."""
    try:
        b = encode(texte)
    except EncodeError as e:
        return None, str(e)
    toks, reste = tokenize(b + b"\x00")
    # Un octet 0 DANS une balise (ex. <0A:00>, champ d'objet) est normal : seul un
    # terminateur isolé (balise <00> tapée à la main) coupe la ligne en plein milieu.
    if reste:
        return None, ("balise <00> interdite : en jeu, elle marque la fin de la ligne "
                      "et couperait la phrase (supprimez-la)")
    if b"".join(toks) != b:
        return None, "balise incomplète à la fin du texte (un code attend un paramètre)"
    t_txt = decode(b + b"\x00")
    e_txt = decode(en_raw)
    why = incompatibilite(e_txt, t_txt)
    if why:
        noms = {"invites": "nombre d'invites <7F:31>", "attentes": "attentes d'animation <7F:34>/<7F:36>",
                "menus": "menus <0B>", "options": "nombre d'options du menu",
                "params": "nombres/choix variables <0A:..>/<0C:..>", "joueur": "nom du joueur <08>"}
        return None, "différent de l'anglais : " + noms.get(why, why)
    et, _ = tokenize(en_raw)
    ef = {t for t in et if _is_field(t)}
    for t in toks:
        if _is_field(t) and t not in ef:
            return None, "champ d'objet inconnu (recopiez ceux de la ligne anglaise)"
    if len(champs_objets(et)) != len(champs_objets(toks)):
        return None, "nombre d'objets différent de l'anglais"
    return b + b"\x00", None


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("en"); ap.add_argument("fr"); ap.add_argument("alignement"); ap.add_argument("sortie")
    ap.add_argument("--min", default="moyenne", choices=ORDER)
    ap.add_argument("--rapport")
    ap.add_argument("--garder-15", action="store_true",
                    help="garder les codes 0x15 (césures FR) ; par défaut ils sont retirés")
    ap.add_argument("--objets-fr", action="store_true",
                    help="DANGEREUX (bloque le jeu) : garder les champs d'objets au format FR")
    ap.add_argument("--perso", help="base de traductions perso (JSON) : prioritaire sur la VF SE")
    ap.add_argument("--fin-commun", type=int, default=0,
                    help="les traductions communes ne s'appliquent qu'aux lignes d'index inférieur")
    ap.add_argument("--seulement", default=None,
                    help="ne traduire que ces plages de lignes EN, ex. 10021-10068,10100-10120")
    a = ap.parse_args()
    garder = None
    if a.seulement is not None:
        garder = set()
        for part in a.seulement.split(","):
            if part.strip():
                x, _, y = part.partition("-")
                garder.update(range(int(x), int(y or x) + 1))

    en_raw, fr_raw = read_raw_entries(a.en), read_raw_entries(a.fr)
    al = lire_alignement(a.alignement)
    perso_commun, perso_zone = lire_perso(a.perso)
    out, stats, rep = [], Counter(), []
    for i, raw in enumerate(en_raw):
        r = al.get(i)
        if garder is not None and i not in garder:
            out.append(raw); stats["hors_missions"] += 1; continue
        e_txt = decode(raw)
        p = perso_zone.get(e_txt) or (perso_commun.get(e_txt) if i < a.fin_commun else None)
        if p:
            b, why = valider_texte(raw, p["texte"])
            if b is not None:
                out.append(b); stats["perso"] += 1; continue
            stats["perso_invalide"] += 1
            rep.append([i, r["fr_id"] if r else "", "", "perso_invalide:" + why, e_txt, p["texte"]])
        b, why, info = ligne_se(raw, fr_raw, r, a.min, a.objets_fr, a.garder_15)
        for k in info:
            stats[k] += 1
        if b is not None:
            out.append(b); stats["francais"] += 1
        else:
            out.append(raw)
            stats[why if why == "sans_vf" else "refus_" + why] += 1
            if why != "sans_vf":
                rep.append([i, r["fr_id"], r["confiance"], why, e_txt, decode(fr_raw[int(r["fr_id"])])])
    os.makedirs(os.path.dirname(os.path.abspath(a.sortie)), exist_ok=True)
    write_dat(a.sortie, out)
    if a.rapport:
        with open(a.rapport, "w", encoding="utf-8", newline="") as h:
            w = csv.writer(h, delimiter=";")
            w.writerow(["en_id", "fr_id", "confiance", "raison", "anglais", "francais"])
            w.writerows(rep)
    print(f"{len(en_raw)} entrées écrites dans {a.sortie}")
    for k, v in sorted(stats.items(), key=lambda x: -x[1]):
        print(f"  {k:24s} {v}")


if __name__ == "__main__":
    main()
