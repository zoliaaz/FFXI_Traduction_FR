"""Alignement par contenu d'un DAT de dialogue FR (officiel, figé) sur l'EN actuel.

Usage : python align_dialog.py <EN.DAT> <FR.DAT> <sortie.csv>

Principe :
  1. décodage des deux fichiers (ffxi_dialog) ;
  2. « traits » par entrée : multiset de balises significatives, nombres, noms propres ;
  3. ancres = paires uniques à signature identique et non triviale, gardées si
     monotones (plus longue sous-suite croissante) ;
  4. entre deux ancres : alignement Needleman-Wunsch sur un score de similarité ;
  5. note de confiance par paire.
Sortie CSV (;, UTF-8) : en_id;fr_id;score;confiance;anglais;francais
"""
import csv
import math
import os
import re
import sys
from bisect import bisect_left
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ffxi_dialog import read_dialog  # noqa: E402

TAG = re.compile(r"<[^>]+>")
# balises ignorées pour la comparaison : propres au FR (accord en genre, césure)
# ou placées différemment selon la langue (pause sans invite)
IGNORED = ("<15>", "<7F:85>", "<7F:92:", "<03>",
           # références d'objets/articles (0x01 ... 0x80 0x80) : codées
           # différemment en FR (articles), on ne garde que leur présence via <0B>/texte
           "<01>", "<01:", "<02>", "<04>", "<05:", "<$", "<8", "<9", "<A", "<B", "<C", "<D", "<E", "<F")
WORD = re.compile(r"[A-Za-zÀ-ÿ'][A-Za-zÀ-ÿ'\-]+")
NUM = re.compile(r"\d+")


def strip_tags(s):
    return TAG.sub(" ", s)


def features(s):
    tags = Counter(t for t in TAG.findall(s) if not t.startswith(IGNORED))
    plain = strip_tags(s)
    nums = Counter(NUM.findall(plain))
    words = WORD.findall(plain)
    # noms propres : mots capitalisés (y compris en début de phrase : les noms
    # survivent à la traduction, les mots courants seront rares des deux côtés)
    caps = {w.lower() for w in words if w[0].isupper() and len(w) >= 3}
    nlen = len(re.sub(r"\s+", "", plain))
    return tags, nums, caps, nlen


def csim(a, b):
    if not a and not b:
        return None
    inter = sum((a & b).values())
    return 2 * inter / (sum(a.values()) + sum(b.values()))


def score(fe, ff, cap_df):
    te, ne, ce, le = fe
    tf, nf, cf, lf = ff
    parts = []
    s = csim(te, tf)
    if s is not None:
        parts.append((s, 3.0))
    s = csim(ne, nf)
    if s is not None:
        parts.append((s, 2.0))
    # noms propres partagés, pondérés par leur rareté
    shared = ce & cf
    if ce and cf:
        w = sum(1.0 / cap_df.get(x, 1) for x in shared)
        tot = sum(1.0 / cap_df.get(x, 1) for x in ce | cf)
        parts.append((w / tot if tot else 0.0, 2.0 if shared else 0.5))
    # longueur : le français est en moyenne ~20 % plus long
    if le and lf:
        r = math.log(lf / (le * 1.2))
        parts.append((math.exp(-abs(r) * 1.5), 1.5))
    elif le or lf:
        parts.append((0.0, 1.5))
    else:
        parts.append((1.0, 1.5))
    return sum(s * w for s, w in parts) / sum(w for _, w in parts)


def signature(f):
    tags, nums, caps, nlen = f
    return (tuple(sorted(tags.items())), tuple(sorted(nums.items())), tuple(sorted(caps)))


def lis_pairs(pairs):
    """Plus longue sous-suite strictement croissante en (i, j)."""
    pairs.sort()
    tails, tails_idx, prev = [], [], [None] * len(pairs)
    for k, (_, j) in enumerate(pairs):
        p = bisect_left(tails, j)
        if p == len(tails):
            tails.append(j); tails_idx.append(k)
        else:
            tails[p] = j; tails_idx[p] = k
        prev[k] = tails_idx[p - 1] if p else None
    out, k = [], tails_idx[-1] if tails_idx else None
    while k is not None:
        out.append(pairs[k]); k = prev[k]
    return out[::-1]


def nw(ei, fi, FE, FF, cap_df, gap=-0.35, thr=0.45):
    """Needleman-Wunsch entre deux listes d'indices. Renvoie [(i, j, score)]."""
    n, m = len(ei), len(fi)
    if n == 0 or m == 0:
        return []
    if n * m > 4_000_000:  # sécurité : découpe grossière
        h = n // 2
        hj = int(m * h / n)
        return nw(ei[:h], fi[:hj], FE, FF, cap_df) + nw(ei[h:], fi[hj:], FE, FF, cap_df)
    S = [[0.0] * (m + 1) for _ in range(n + 1)]
    B = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        S[i][0] = i * gap; B[i][0] = 1
    for j in range(1, m + 1):
        S[0][j] = j * gap; B[0][j] = 2
    cache = {}
    for i in range(1, n + 1):
        fe = FE[ei[i - 1]]
        Si, Sp, Bi = S[i], S[i - 1], B[i]
        for j in range(1, m + 1):
            sc = score(fe, FF[fi[j - 1]], cap_df)
            cache[(i, j)] = sc
            d = Sp[j - 1] + (sc - thr) * 2
            u = Sp[j] + gap
            l = Si[j - 1] + gap
            if d >= u and d >= l:
                Si[j] = d; Bi[j] = 0
            elif u >= l:
                Si[j] = u; Bi[j] = 1
            else:
                Si[j] = l; Bi[j] = 2
    out, i, j = [], n, m
    while i > 0 and j > 0:
        b = B[i][j]
        if b == 0:
            out.append((ei[i - 1], fi[j - 1], cache[(i, j)])); i -= 1; j -= 1
        elif b == 1:
            i -= 1
        else:
            j -= 1
    return out[::-1]


def align(en, fr):
    FE = [features(s) for s in en]
    FF = [features(s) for s in fr]
    cap_df = Counter()
    for f in FE + FF:
        cap_df.update(f[2])
    # 1. ancres : texte identique, ou signature identique, non triviale et unique
    sig_en, sig_fr = Counter(), Counter()
    se = [signature(f) for f in FE]
    sf = [signature(f) for f in FF]
    sig_en.update(se); sig_fr.update(sf)
    pos_fr = {}
    for j, s in enumerate(sf):
        pos_fr.setdefault(s, j)
    txt_fr = {}
    for j, s in enumerate(fr):
        txt_fr.setdefault(s, []).append(j)
    cand = []
    for i, s in enumerate(se):
        nontrivial = len(s[0]) + len(s[1]) + len(s[2]) >= 2
        if nontrivial and sig_en[s] == 1 and sig_fr.get(s) == 1:
            cand.append((i, pos_fr[s]))
        elif en[i] and len(txt_fr.get(en[i], ())) == 1 and en.count(en[i]) == 1 if False else False:
            pass
    # textes identiques uniques (lignes japonaises de debug, noms seuls...)
    cnt_en = Counter(en)
    for i, s in enumerate(en):
        if len(s) >= 6 and cnt_en[s] == 1 and len(txt_fr.get(s, ())) == 1:
            cand.append((i, txt_fr[s][0]))
    anchors = lis_pairs(sorted(set(cand)))
    # 2. remplissage entre ancres
    result = {}
    prev_i, prev_j = -1, -1
    for (ai, aj) in anchors + [(len(en), len(fr))]:
        ei = list(range(prev_i + 1, ai))
        fi = list(range(prev_j + 1, aj))
        for i, j, sc in nw(ei, fi, FE, FF, cap_df):
            result[i] = (j, sc, False)
        if ai < len(en):
            result[ai] = (aj, score(FE[ai], FF[aj], cap_df), True)
        prev_i, prev_j = ai, aj
    return result, FE, FF, len(anchors)


def confidence(sc, is_anchor, fe):
    rich = sum(fe[0].values()) + sum(fe[1].values()) + len(fe[2]) >= 2
    if (is_anchor and sc >= 0.6) or (sc >= 0.8 and rich):
        return "haute"
    if sc >= 0.6:
        return "moyenne"
    return "faible"


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    en_p, fr_p, out_p = sys.argv[1:4]
    en, fr = read_dialog(en_p), read_dialog(fr_p)
    res, FE, FF, na = align(en, fr)
    stats = Counter()
    with open(out_p, "w", encoding="utf-8", newline="") as h:
        w = csv.writer(h, delimiter=";")
        w.writerow(["en_id", "fr_id", "score", "confiance", "anglais", "francais"])
        for i, s in enumerate(en):
            if i in res:
                j, sc, anc = res[i]
                c = confidence(sc, anc, FE[i])
                w.writerow([i, j, f"{sc:.2f}", c, s, fr[j]])
            else:
                c = "sans_vf"
                w.writerow([i, "", "", c, s, ""])
            stats[c] += 1
    print(f"EN {len(en)} entrées, FR {len(fr)} entrées, ancres {na}")
    for k in ("haute", "moyenne", "faible", "sans_vf"):
        print(f"  {k:8s} {stats[k]}")
    used = {v[0] for v in res.values()}
    print(f"  FR non utilisées : {len(fr) - len(used)}")


if __name__ == "__main__":
    main()
