"""Textes du jeu (TEXT/FRENCH.GXT) : table TABL, puis TKEY/TDAT par table, en 16 bits.

Les lettres accentuées sont décalées de 0x40 par rapport au Latin-1 (é = 0xA9 au lieu de 0xE9).
"""

import re
import struct


def _decode(chars) -> str:
    out = []
    for c in chars:
        if 0x80 <= c < 0xC0:
            c += 0x40
        out.append(chr(c))
    return "".join(out)


def _table(g: bytes, o: int) -> dict[str, str]:
    if g[o:o + 4] != b"TKEY":
        return {}
    n = struct.unpack_from("<I", g, o + 4)[0]
    keys = [(struct.unpack_from("<I", g, o + 8 + i * 12)[0],
             g[o + 12 + i * 12:o + 20 + i * 12].split(b"\0")[0].decode("latin-1")) for i in range(n // 12)]
    dat = o + 8 + n
    if g[dat:dat + 4] != b"TDAT":
        return {}
    base = dat + 8
    out = {}
    for off, key in keys:
        p, chars = base + off, []
        while p + 1 < len(g):
            c = struct.unpack_from("<H", g, p)[0]
            if c == 0:
                break
            chars.append(c)
            p += 2
        out[key] = _decode(chars)
    return out


def load(data: bytes) -> dict[str, dict[str, str]]:
    if data[:4] != b"TABL":
        raise ValueError("fichier GXT inattendu")
    n = struct.unpack_from("<I", data, 4)[0]
    tables = {}
    for i in range(n // 12):
        name = data[8 + i * 12:16 + i * 12].split(b"\0")[0].decode("latin-1")
        off = struct.unpack_from("<I", data, 16 + i * 12)[0]
        tables[name] = _table(data, off if name == "MAIN" else off + 8)
    return tables


def clean(text: str) -> str:
    """Retire les codes de couleur (~w~, ~r~…) et les espaces en trop."""
    return re.sub(r"\s+", " ", re.sub(r"~[a-zA-Z]~", "", text)).strip()
