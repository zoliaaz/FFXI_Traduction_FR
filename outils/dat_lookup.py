"""Résolution ID de fichier FFXI -> chemin ROMx\\dir\\file.DAT via VTABLE/FTABLE.

Usage : python dat_lookup.py <dossier FINAL FANTASY XI> <id> [<id> ...]
Lecture seule sur l'installation.
"""
import os
import struct
import sys

ROMS = [("ROM", "VTABLE.DAT", "FTABLE.DAT")] + [
    (f"ROM{n}", f"ROM{n}/VTABLE{n}.DAT", f"ROM{n}/FTABLE{n}.DAT") for n in range(2, 11)
]


def load_tables(ffxi):
    tables = []
    for rom, v, f in ROMS:
        vp, fp = os.path.join(ffxi, v), os.path.join(ffxi, f)
        if os.path.exists(vp) and os.path.exists(fp):
            with open(vp, "rb") as h:
                vt = h.read()
            with open(fp, "rb") as h:
                ft = h.read()
            tables.append((rom, vt, ft))
    return tables


def resolve(ffxi, file_id, tables=None):
    """Renvoie la liste des chemins (normalement un seul) pour cet ID."""
    tables = tables or load_tables(ffxi)
    hits = []
    for rom, vt, ft in tables:
        if file_id < len(vt) and vt[file_id] != 0:
            (val,) = struct.unpack_from("<H", ft, file_id * 2)
            d, f = val >> 7, val & 0x7F
            hits.append(os.path.join(ffxi, rom, str(d), f"{f}.DAT"))
    return hits


if __name__ == "__main__":
    ffxi = sys.argv[1]
    tables = load_tables(ffxi)
    for a in sys.argv[2:]:
        i = int(a)
        for p in resolve(ffxi, i, tables) or ["(absent)"]:
            print(i, p, os.path.getsize(p) if os.path.exists(p) else "")
