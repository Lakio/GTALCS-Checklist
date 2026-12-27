"""Sauvegarde de GTA LCS (PS2) et état commun « partie en cours / sauvegarde ».

Le fichier de sauvegarde (102 400 octets, dans le dossier BESLES-54135GTA3… de la carte
mémoire) est une suite de blocs « étiquette + taille » : SIMP (infos générales : position de
sauvegarde, heure…), SRPT (script), GRGE, PLYR, STAT… Le bloc SRPT contient « SCR\\0 », une
taille, puis la taille de l'espace des variables globales et ces variables (4 octets chacune),
telles qu'elles sont dans la RAM de la console pendant la partie.
"""

import struct
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class State:
    source: str = ""                       # "live" ou "save"
    label: str = ""
    vars: bytes = b""
    money: int | None = None
    pos: tuple[float, float] | None = None
    stats: dict = field(default_factory=dict)

    def var(self, n: int) -> int:
        o = 4 * n
        if o + 4 > len(self.vars):
            return 0
        return struct.unpack_from("<i", self.vars, o)[0]

    def fvar(self, n: int) -> float:
        o = 4 * n
        if o + 4 > len(self.vars):
            return 0.0
        return struct.unpack_from("<f", self.vars, o)[0]


class SaveError(Exception):
    pass


def blocks(data: bytes) -> dict[str, tuple[int, int]]:
    """Étiquette -> (début des données, taille)."""
    out, o = {}, 0
    while o + 8 <= len(data):
        tag = data[o:o + 4]
        if not tag.isalpha():
            break
        size = struct.unpack_from("<I", data, o + 4)[0]
        out[tag.decode()] = (o + 8, size)
        o += 8 + size
        o = (o + 3) & ~3
    return out


def parse(data: bytes, label: str = "") -> State:
    if data[:4] != b"SIMP":
        raise SaveError("Ce fichier n'est pas une sauvegarde de GTA Liberty City Stories (PS2).")
    b = blocks(data)
    if "SRPT" not in b:
        raise SaveError("Sauvegarde incomplète (bloc du script absent).")
    o, _size = b["SRPT"]
    if data[o:o + 4] != b"SCR\0":
        raise SaveError("Bloc du script inattendu.")
    n = struct.unpack_from("<I", data, o + 8)[0]
    vars_ = data[o + 12:o + 12 + n]
    st = State(source="save", label=label, vars=vars_)
    if "SIMP" in b:
        so = b["SIMP"][0]
        try:
            x, y = struct.unpack_from("<ff", data, so + 0x48)
            if -3000 < x < 3000 and -3000 < y < 3000:
                st.pos = (x, y)
        except struct.error:
            pass
    return st


def read_save(path: str | Path) -> State:
    p = Path(path)
    card = p.parent.parent.name
    return parse(p.read_bytes(), f"{p.name} ({card})")
