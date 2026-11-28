"""Lecture des DAT de dialogue FFXI (format XOR 0x80 + table d'offsets).

Le texte est converti en chaîne Unicode « lisible » et réversible :
  - caractères accentués (0x85 xx, xx in 9F..DE) -> lettres latin-1 (xx + 0x21)
  - 0x07 -> saut de ligne
  - codes de contrôle -> balises <XX> ou <XX:pp> (hex)
  - autres doubles octets Shift-JIS -> <$XXYY>
"""
import re
import struct

# Codes de contrôle suivis d'un octet de paramètre
PARAM1 = {0x05, 0x0A, 0x0C, 0x1C, 0x1E, 0x1F}
# Sous-codes 0x7F suivis d'un octet de paramètre supplémentaire
PARAM7F = {0x34, 0x36, 0x80, 0x92, 0x94, 0x95} | set(range(0xA0, 0xB0))


def _sjis_lead(b):
    return 0x81 <= b <= 0x9F or 0xE0 <= b <= 0xFC


def tokenize(raw):
    """Découpe une entrée brute en tokens (bytes) jusqu'au terminateur 0x00.
    Renvoie (tokens, reste_après_terminateur)."""
    toks, i, n = [], 0, len(raw)
    while i < n:
        b = raw[i]
        if b == 0x00:
            return toks, raw[i + 1:]
        if b == 0x01 and i + 1 < n and 1 <= raw[i + 1] < 0x20:
            # champ de référence : 01, longueur, puis <longueur> octets (type + données)
            ln = 2 + raw[i + 1]
        elif b == 0x7F and i + 1 < n:
            ln = 3 if raw[i + 1] in PARAM7F else 2
        elif b in PARAM1:
            ln = 2
        elif _sjis_lead(b) and i + 1 < n:
            ln = 2
        else:
            ln = 1
        toks.append(raw[i:i + ln]); i += ln
    return toks, b""


def read_raw_entries(path):
    data = open(path, "rb").read()
    (hdr,) = struct.unpack_from("<I", data, 0)
    assert hdr >> 28 == 1 and (hdr & 0x0FFFFFFF) + 4 == len(data), "pas un DAT de dialogue"
    body = bytes(b ^ 0x80 for b in data[4:])
    count = struct.unpack_from("<I", body, 0)[0] // 4
    offs = [struct.unpack_from("<I", body, i * 4)[0] for i in range(count)] + [len(body)]
    return [body[offs[i]:offs[i + 1]] for i in range(count)]


def write_dat(path, entries):
    """Écrit un DAT de dialogue à partir d'entrées brutes (déjà terminées par 0x00
    et éventuel bourrage), dans le même format que read_raw_entries les rend."""
    count = len(entries)
    offs, pos = [], count * 4
    for e in entries:
        offs.append(pos); pos += len(e)
    body = b"".join(struct.pack("<I", o) for o in offs) + b"".join(entries)
    body = bytes(b ^ 0x80 for b in body)
    data = struct.pack("<I", len(body) | 0x10000000) + body
    with open(path, "wb") as h:
        h.write(data)


def tok_to_str(t):
    b = t[0]
    if b == 0x85 and len(t) == 2 and 0x9F <= t[1] <= 0xDE:
        return chr(t[1] + 0x21)
    if len(t) == 1:
        if b == 0x07:
            return "\n"
        if 0x20 <= b < 0x7F:
            return chr(b)
        return f"<{b:02X}>"
    if b == 0x7F or b in PARAM1 or b == 0x01:
        return "<" + ":".join(f"{x:02X}" for x in t) + ">"
    return "<$" + t.hex().upper() + ">"


def decode(raw):
    toks, _ = tokenize(raw)
    return "".join(tok_to_str(t) for t in toks)


_TAG_RE = re.compile(r"<(\$[0-9A-F]+|[0-9A-F]{2}(?::[0-9A-F]{2})*)>")
# caractères saisis au clavier sans équivalent dans la police du jeu
_SUBST = {"’": "'", "‘": "'", "“": '"', "”": '"', "«": '"', "»": '"',
          "…": "...", " ": " ", " ": " ", "–": "-", "—": "-", "œ": "<$855C>",
          "\r": ""}


class EncodeError(ValueError):
    pass


def encode(s):
    """Inverse de decode : texte lisible (avec balises) -> octets, SANS terminateur."""
    for a, b in _SUBST.items():
        s = s.replace(a, b)
    out, i = bytearray(), 0
    while i < len(s):
        c = s[i]
        if c == "<":
            m = _TAG_RE.match(s, i)
            if m:
                body = m.group(1)
                out += bytes.fromhex(body[1:] if body[0] == "$" else body.replace(":", ""))
                i = m.end()
                continue
        if c == "\n":
            out.append(0x07)
        elif 0x20 <= ord(c) < 0x7F:
            out.append(ord(c))
        elif 0xC0 <= ord(c) <= 0xFF:
            out += bytes((0x85, ord(c) - 0x21))
        else:
            raise EncodeError(f"caractère non pris en charge par le jeu : {c!r}")
        i += 1
    return bytes(out)


def read_dialog(path):
    return [decode(r) for r in read_raw_entries(path)]
