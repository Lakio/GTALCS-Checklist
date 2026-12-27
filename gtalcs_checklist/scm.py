"""Lecture du script des missions de LCS (DATA/MAIN.SCM, version PS2).

Format (déduit du fichier) : instruction = opcode u16 (bit 15 = NOT), puis ses arguments,
chacun précédé d'un octet de type :
    00 fin de liste   01 entier 0   02 réel 0   03/04/05 réel sur 1/2/3 octets (poids forts)
    06 entier 32 bits   07 entier 8 bits   08 entier 16 bits   09 réel 32 bits
    0A/0B TIMERA/TIMERB   0C-6B variable locale   6C-CB tableau local (3 octets)
    CC-E5 variable globale n = (type - 0xCC) * 256 + octet suivant
    E6-FF tableau global, base = (type - 0xE6) * 256 + octet, index, taille (4 octets)
Les chaînes (nom de script, clé de texte, zone) sont 8 octets bruts, sans octet de type.
Les étiquettes sont des positions dans le fichier, moins 8 (taille de l'en-tête).

La variable globale n est à l'octet 4n de l'espace des variables, qui commence 8 octets
après le début du fichier, et se retrouve telle quelle dans le bloc SRPT de la sauvegarde
et dans la RAM de la console.
"""

import re
import struct

HEADER = 8


class ScmError(Exception):
    pass


def _gvar_bytes(n: int) -> bytes:
    return bytes((0xCC + n // 256, n % 256))


def read_arg(d: bytes, o: int):
    """(position suivante, valeur) ; valeur = ('g', n), ('l', n), nombre ou None."""
    t = d[o]
    if t == 0x01:
        return o + 1, 0
    if t == 0x02:
        return o + 1, 0.0
    if t in (0x03, 0x04, 0x05):
        n = t - 2
        return o + 1 + n, struct.unpack("<f", b"\0" * (4 - n) + d[o + 1:o + 1 + n])[0]
    if t == 0x06:
        return o + 5, struct.unpack_from("<i", d, o + 1)[0]
    if t == 0x07:
        return o + 2, struct.unpack_from("<b", d, o + 1)[0]
    if t == 0x08:
        return o + 3, struct.unpack_from("<h", d, o + 1)[0]
    if t == 0x09:
        return o + 5, struct.unpack_from("<f", d, o + 1)[0]
    if t in (0x0A, 0x0B):
        return o + 1, ("timer", t)
    if 0x0C <= t < 0x6C:
        return o + 1, ("l", t - 0x0C)
    if 0x6C <= t < 0xCC:
        return o + 3, ("la", t - 0x6C)
    if 0xCC <= t < 0xE6:
        return o + 2, ("g", (t - 0xCC) * 256 + d[o + 1])
    if t >= 0xE6:
        return o + 4, ("ga", (t - 0xE6) * 256 + d[o + 1])
    raise ScmError(f"type d'argument inconnu {t:#x} à {o:#x}")


def read_args(d: bytes, o: int, n: int):
    out = []
    for _ in range(n):
        o, v = read_arg(d, o)
        out.append(v)
    return o, out


class Script:
    def __init__(self, data: bytes):
        self.d = d = data
        if len(d) < 0x8000 or d[8:11] != b"\x02\x00\x06":
            raise ScmError("MAIN.SCM : en-tête inattendu.")
        self.main_size = struct.unpack_from("<I", d, 0)[0]
        self.var_space = struct.unpack_from("<i", d, 11)[0]          # 1er GOTO : fin des variables
        seg2 = self.var_space + HEADER
        seg3 = struct.unpack_from("<i", d, seg2 + 3)[0] + HEADER
        if d[seg3:seg3 + 3] != b"\x02\x00\x06":
            raise ScmError("MAIN.SCM : table des missions introuvable.")
        count = struct.unpack_from("<I", d, seg3 + 0x10)[0]
        offs = [struct.unpack_from("<I", d, seg3 + 0x14 + 4 * i)[0] + HEADER for i in range(count)]
        self.main_code = (struct.unpack_from("<i", d, seg3 + 3)[0] + HEADER, self.main_size + HEADER)
        self.missions = [(offs[i], offs[i + 1] if i + 1 < count else len(d)) for i in range(count)]
        self.names = [d[a + 2:a + 10].split(b"\0")[0].decode("latin-1")
                      if d[a:a + 2] == b"\xa9\x03" else "" for a, _ in self.missions]

    def segment(self, name: str) -> tuple[int, int]:
        try:
            return self.missions[self.names.index(name)]
        except ValueError:
            raise ScmError(f"script {name} introuvable dans MAIN.SCM.") from None

    def float_assignments(self, lo: int, hi: int, seg=None) -> dict[int, float]:
        """Valeurs constantes données aux variables globales lo..hi-1 par SET_VAR_FLOAT."""
        a, b = seg or self.main_code
        out = {}
        for m in re.finditer(rb"\x05\x00([\xcc-\xe5])(.)", self.d[a:b], re.S):
            n = (m.group(1)[0] - 0xCC) * 256 + m.group(2)[0]
            if lo <= n < hi and n not in out:
                try:
                    _o, v = read_arg(self.d, a + m.end())
                except (ScmError, struct.error):
                    continue
                if isinstance(v, float):
                    out[n] = v
        return out


# ------------------------------------------------------------- extraction
def packages(s: Script) -> list[dict]:
    """INITHP : « si g:N = 0 alors CREATE_PICKUP modèle, type, x, y, z → handle »."""
    a, b = s.segment("INITHP")
    d, out = s.d, []
    for m in re.finditer(rb"\x38\x00([\xcc-\xe5].)\x01\x4d\x00\x06....\x18\x02", d[a:b], re.S):
        flag = (m.group(1)[0] - 0xCC) * 256 + m.group(1)[1]
        o, (_model, _kind, x, y, z) = read_args(d, a + m.end(), 5)
        out.append({"n": len(out) + 1, "var": flag, "pos": [round(x, 1), round(y, 1), round(z, 1)]})
    if len(out) != 100:
        raise ScmError(f"{len(out)} paquets cachés trouvés au lieu de 100.")
    return out


def stunt_jumps(s: Script, done_base: int, pos_base: int, count: int) -> list[dict]:
    """INITUSJ : départ du saut (x, y, z) dans trois tableaux de `count` réels."""
    seg = s.segment("INITUSJ")
    fl = s.float_assignments(pos_base, pos_base + 3 * count, seg)
    out = []
    for i in range(count):
        x, y, z = (fl.get(pos_base + k * count + i) for k in range(3))
        out.append({"n": i + 1, "var": done_base + i,
                    "pos": [round(x, 1), round(y, 1), round(z or 0, 1)]
                    if x is not None and y is not None else None})
    return out


def rampages(s: Script, done_base: int, kills_base: int, pos_base: int, count: int) -> list[dict]:
    fl = s.float_assignments(pos_base, pos_base + 3 * count)
    kills = {}
    a, b = s.main_code
    for m in re.finditer(rb"\x04\x00([\xcc-\xe5])(.)", s.d[a:b], re.S):
        n = (m.group(1)[0] - 0xCC) * 256 + m.group(2)[0]
        if kills_base <= n < kills_base + count and n not in kills:
            _o, v = read_arg(s.d, a + m.end())
            if isinstance(v, int):
                kills[n] = v
    out = []
    for i in range(count):
        x, y = fl.get(pos_base + i), fl.get(pos_base + count + i)
        out.append({"n": i + 1, "var": done_base + i, "kills": kills.get(kills_base + i),
                    "text": f"PAGE_{i + 1:02d}",
                    "pos": [round(x, 1), round(y, 1)] if x is not None and y is not None else None})
    return out


def story_missions(s: Script, helpers: dict[int, list[int]]) -> list[dict]:
    """Missions de l'histoire : chaque mission réussie fait CALL <aide> (donneur, numéro),
    qui met le compteur du donneur à numéro + 1. Le préfixe de la clé de texte (VIC, SAL…)
    vient de REGISTER_MISSION_PASSED dans le même script."""
    d, found, prefix = s.d, set(), {}
    for a, b in s.missions:
        seg = d[a:b]
        pre = re.findall(rb"\x1d\x03([A-Z]{3,4})\d\x00", seg)
        for m in re.finditer(rb"\xae\x05\x02\x00.\x06(....)", seg, re.S):
            label = struct.unpack("<i", m.group(1))[0]
            if label not in helpers:
                continue
            try:
                _o, (contact, num) = read_args(d, a + m.end(), 2)
            except ScmError:
                continue
            if not (isinstance(contact, int) and isinstance(num, int)) \
                    or not 0 <= contact < len(helpers[label]):
                continue
            found.add((label, contact, num))
            if pre:
                prefix.setdefault((label, contact), pre[0].decode())
    out = []
    for label, contact, num in sorted(found):
        p = prefix.get((label, contact))
        if p:
            out.append({"key": f"{p}{num}", "counter": helpers[label][contact], "n": num})
    return out


def helper_counters(s: Script) -> dict[int, list[int]]:
    """Trouve les sous-programmes qui tiennent les compteurs de missions par donneur :
    « si l0 = c … SET_VAR_INT_TO_LVAR_INT g:X, l1 ; ADD_VAL_TO_INT_VAR g:X, 1 »."""
    d = s.d
    a, b = s.main_code
    out = {}
    pat = rb"\x8a\x00([\xcc-\xe5].)\x0d\x08\x00\1\x07\x01"
    hits = [m for m in re.finditer(pat, d[a:b], re.S)]
    # regrouper les compteurs qui se suivent (moins de 80 octets d'écart)
    groups, cur = [], []
    for m in hits:
        if cur and m.start() - cur[-1].start() > 80:
            groups.append(cur)
            cur = []
        cur.append(m)
    if cur:
        groups.append(cur)
    for g in groups:
        # début du sous-programme : premier « IS_INT_LVAR_EQUAL_TO_NUMBER l0, 0 » avant le groupe
        start = d.rfind(b"\x39\x00\x0c\x01", a, a + g[0].start())
        if start < 0:
            continue
        counters = {}
        for m in g:
            # contact testé juste avant : 39 00 0c (01 | 07 c)
            back = d[start:a + m.start()]
            k = max(back.rfind(b"\x39\x00\x0c\x01"), back.rfind(b"\x39\x00\x0c\x07"))
            c = 0 if back[k + 3] == 0x01 else back[k + 4]
            counters[c] = (m.group(1)[0] - 0xCC) * 256 + m.group(1)[1]
        out[start - HEADER] = [counters[c] for c in sorted(counters)]
    return out
