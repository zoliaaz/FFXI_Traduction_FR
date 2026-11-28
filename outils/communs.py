"""Bloc commun du début des DAT de dialogue (tablettes mog, Kupo Power, messages système...).

Une ligne est « commune » si son texte EN se retrouve dans au moins 3 des zones de
référence ET si elle est située avant la première ligne propre à la zone. Ses
traductions perso sont rangées une seule fois dans traductions_perso/commun.json.
"""
import os

from dat_lookup import load_tables, resolve
from ffxi_dialog import read_dialog

ZONES_REF = (230, 50, 131, 102, 245, 26)
EN_BASE = 6420
_cache = {"key": None, "set": set()}


def textes_communs(ffxi):
    t = load_tables(ffxi)
    chemins = [p for z in ZONES_REF for p in (resolve(ffxi, EN_BASE + z, t) or [])[-1:]]
    key = tuple((p, os.path.getmtime(p)) for p in chemins)
    if _cache["key"] != key:
        cnt = {}
        for p in chemins:
            for s in set(read_dialog(p)):
                cnt[s] = cnt.get(s, 0) + 1
        _cache["set"] = {s for s, k in cnt.items() if k >= 3 and s.strip()}
        _cache["key"] = key
    return _cache["set"]


def fin_bloc(textes_en, cs):
    """Index de la première ligne propre à la zone (les lignes avant sont communes)."""
    return next((i for i, s in enumerate(textes_en) if s not in cs), len(textes_en))
