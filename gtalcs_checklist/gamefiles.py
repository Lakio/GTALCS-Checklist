"""Réglages, image disque du jeu, données tirées du script (mises en cache) et fond de carte."""

import json
import os
import re
import struct
from pathlib import Path

from . import gxt, scm
from .iso import Iso, IsoError

APPDATA_NAME = "GTALCS_Checklist"
DATA_VERSION = 1
GAME_ID = "SLES_541.35"          # version européenne PS2
SIG_AT = 0x4454                  # octets du script juste après les variables (repère en RAM)
SIG_LEN = 32
WORLD_HALF = 2000.0              # le monde va de -2000 à +2000 (comme GTA III)
WATER = (38, 56, 86)

# Variables du script (version PS2 européenne), voir catalog.py
V_RAMPAGE_DONE, V_RAMPAGE_KILLS, V_RAMPAGE_POS = 163, 2645, 2665
V_USJ_DONE, V_USJ_POS = 183, 671
N_RAMPAGES, N_USJ = 20, 26

# Modèles de véhicules 130 à 207 (table des modèles du jeu) : clé du nom dans le GXT
VEHICLE_KEYS = [
    "SPIDER", "LANDSTK", "IDAHO", "STINGER", "LINERUN", "PEREN", "SENTINL", "PATRIOT",
    "FIRETRK", "TRASHM", "STRETCH", "MANANA", "INFERNS", "BLISTA", "PONY", "MULE", "CHEETAH",
    "AMBULAN", "FBICAR", "MOONBM", "ESPERAN", "TAXI", "KURUMA", "BOBCAT", "WHOOPEE", "BFINJC",
    "HEARSE", "POLICAR", "ENFORCR", "SECURI", "BANSHEE", "BUS", "RHINO", "BARRCKS", "DODO",
    "COACH", "CABBIE", "STALION", "RUMPO", "RCBANDT", "BELLYUP", "MRWONGS", "MAFIACR",
    "YARDICR", "YAKUZCR", "DIABLCR", "COLOMCR", "HOODSCR", "PANLANT", "FLATBED", "YANKEE",
    "BORGNIN", "TOYZ", "CAMPVAN", "BALLOT", "SHELBY", "PONTIAC", "ESPRIT", "BARRACK", "HOTROD",
    "SINDACO", "FORELLI", "FERRY", "GHOST", "SPEEDER", "REEFER", "PREDATR", "TRAIN", "HELI",
    "HELI", "AEROPL", "DODO", "ANGEL", "PIZZABO", "NOODLBO", "PCJ600", "FAGGIO", "FREEWAY",
]
FIRST_VEHICLE = 130


def app_dir() -> Path:
    base = Path(os.environ.get("APPDATA", Path.home())) / APPDATA_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def load_json(name: str, default):
    try:
        return json.loads((app_dir() / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save_json(name: str, data) -> None:
    path = app_dir() / name
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


# ------------------------------------------------------------ Image disque
def is_iso(path: str | Path | None) -> bool:
    if not path:
        return False
    try:
        if not Path(path).is_file():
            return False
        with Iso(path) as iso:
            return iso.find(GAME_ID) is not None and iso.find("DATA/MAIN.SCM") is not None
    except (OSError, IsoError, struct.error, IndexError):
        return False


def find_iso() -> str | None:
    saved = load_json("settings.json", {}).get("iso_path")
    if is_iso(saved):
        return saved
    dirs = [Path(f"{d}:\\") / sub for d in "CDEFG"
            for sub in (r"Rockstar Games\Grand Theft Auto Liberty City Stories",
                        r"Grand Theft Auto Liberty City Stories", r"GTA LCS", r"Roms\PS2",
                        r"ROMs\PS2", r"Jeux\PS2", r"Games\PS2", r"PS2")]
    dirs.append(Path.home() / "Downloads")
    for d in dirs:
        try:
            for f in d.glob("*.iso"):
                if is_iso(f):
                    return str(f)
        except OSError:
            continue
    return None


# ------------------------------------------------------------ Cartes mémoire de PCSX2
def memcard_dirs() -> list[Path]:
    """Dossiers des cartes mémoire de PCSX2 (réglage MemoryCards du .ini, sinon Documents)."""
    out = []
    docs = Path.home() / "Documents" / "PCSX2"
    ini = docs / "inis" / "PCSX2.ini"
    try:
        m = re.search(r"^MemoryCards\s*=\s*(.+)$", ini.read_text(encoding="utf-8", errors="replace"),
                      re.M)
        if m:
            p = Path(m.group(1).strip())
            out.append(p if p.is_absolute() else docs / p)
    except OSError:
        pass
    out.append(docs / "memcards")
    seen, res = set(), []
    for p in out:
        if p.is_dir() and str(p).lower() not in seen:
            seen.add(str(p).lower())
            res.append(p)
    return res


def find_saves() -> list[Path]:
    """Sauvegardes de LCS (version européenne) sur les cartes mémoire « dossier » de PCSX2."""
    out = []
    for base in memcard_dirs():
        for card in base.glob("*.ps2"):
            if not card.is_dir():
                continue
            for folder in card.glob("BESLES-54135*"):
                for f in folder.iterdir():
                    try:
                        if f.is_file() and f.stat().st_size >= 0x8000 and f.read_bytes()[:4] == b"SIMP":
                            out.append(f)
                    except OSError:
                        continue
    return sorted(out, key=lambda p: (p.parent.parent.name.lower(), p.name.lower()))


# ------------------------------------------------------------ Fond de carte
def _img_entries(directory: Path) -> dict[str, tuple[int, int]]:
    raw = directory.read_bytes()
    entries = {}
    for i in range(len(raw) // 32):
        offset, size = struct.unpack_from("<II", raw, 32 * i)
        name = raw[32 * i + 8:32 * i + 32].split(b"\0")[0].decode("latin-1").lower()
        entries[name] = (offset * 2048, size * 2048)
    return entries


def _decode_texture(txd: bytes):
    from PIL import Image
    if struct.unpack_from("<I", txd, 0)[0] != 0x16:
        raise ValueError("TXD invalide")
    o = 12
    o += 12 + struct.unpack_from("<I", txd, o + 4)[0]
    if struct.unpack_from("<I", txd, o)[0] != 0x15:
        raise ValueError("Texture native absente")
    o += 24
    width, height, depth = struct.unpack_from("<HHB", txd, o + 80)
    size = struct.unpack_from("<I", txd, o + 88)[0]
    if depth != 32 or size < width * height * 4:
        raise ValueError(f"Format de texture non géré (profondeur {depth})")
    return Image.frombuffer("RGBA", (width, height), txd[o + 92:o + 92 + size], "raw", "BGRA", 0, 1)


def gta3_dirs() -> list[Path]:
    return [Path(f"{d}:\\") / sub for d in "CDEFG"
            for sub in (r"Rockstar Games\Grand Theft Auto III", r"Rockstar Games\GTA III",
                        r"Program Files (x86)\Rockstar Games\Grand Theft Auto III",
                        r"Program Files (x86)\Steam\steamapps\common\Grand Theft Auto 3",
                        r"SteamLibrary\steamapps\common\Grand Theft Auto 3")]


def build_radar_map(game_dir: Path, out: Path) -> bool:
    """Liberty City de LCS a le même plan que celui de GTA III (PC) : on assemble ses 64 tuiles
    radar si le jeu est installé."""
    from PIL import Image
    models = game_dir / "models"
    entries = _img_entries(models / "gta3.dir")
    canvas = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    found = 0
    with open(models / "gta3.img", "rb") as f:
        for k in range(64):
            entry = entries.get(f"radar{k:02d}.txd")
            if not entry:
                continue
            f.seek(entry[0])
            try:
                tile = _decode_texture(f.read(entry[1]))
            except (ValueError, OSError, struct.error):
                continue
            canvas.paste(tile.resize((128, 128)), ((k % 8) * 128, (k // 8) * 128))
            found += 1
    if found < 32:
        return False
    bg = Image.new("RGB", canvas.size, WATER)
    bg.paste(canvas, (0, 0), canvas)
    bg.resize((2048, 2048), Image.LANCZOS).save(out)
    return True


def radar_map(say=lambda _t: None) -> str | None:
    """Fond de carte : celui de la checklist de GTA III s'il existe, sinon fabriqué à partir de
    GTA III installé. Sans GTA III, la carte n'a pas de fond (les points restent justes)."""
    custom = load_json("settings.json", {}).get("map_path")
    if custom and Path(custom).is_file():
        return custom
    own = app_dir() / "radar_map.png"
    if own.is_file():
        return str(own)
    gta3 = Path(os.environ.get("APPDATA", Path.home())) / "GTA3_Checklist" / "radar_map.png"
    if gta3.is_file():
        return str(gta3)
    for d in gta3_dirs():
        if (d / "models" / "gta3.img").is_file() and (d / "models" / "gta3.dir").is_file():
            say("Dessin de la carte à partir de GTA III…")
            try:
                if build_radar_map(d, own):
                    return str(own)
            except OSError:
                continue
    return None


# ------------------------------------------------------------ Données tirées du jeu
def _model_ids(s: scm.Script) -> list[int]:
    """IMPORT : les 16 modèles demandés par Love Media (SET_LVAR_INT l:20..35)."""
    a = s.d.find(b"\xa9\x03IMPORT\0\0")
    if a < 0:
        return [0] * 16
    out = {}
    for m in re.finditer(rb"\x06\x00([\x20-\x2f])\x08(..)", s.d[a:a + 0x200], re.S):
        out.setdefault(m.group(1)[0] - 0x20, struct.unpack("<h", m.group(2))[0])
    return [out.get(k, 0) for k in range(16)]


def read_game(iso_path: str) -> dict:
    with Iso(iso_path) as iso:
        raw = iso.read("DATA/MAIN.SCM")
        texts = gxt.load(iso.read("TEXT/FRENCH.GXT")).get("MAIN", {})
    s = scm.Script(raw)
    txt = lambda k: gxt.clean(texts.get(k, "")) or k

    helpers = scm.helper_counters(s)
    missions = []
    for m in scm.story_missions(s, helpers):
        m["giver"] = re.match(r"[A-Z]+", m["key"]).group(0)
        m["name"] = txt(m["key"])
        missions.append(m)
    if len(missions) != 70:
        raise scm.ScmError(f"{len(missions)} missions de l'histoire trouvées au lieu de 70.")

    rampages = scm.rampages(s, V_RAMPAGE_DONE, V_RAMPAGE_KILLS, V_RAMPAGE_POS, N_RAMPAGES)
    for r in rampages:
        desc = gxt.clean(texts.get(r["text"], ""))
        r["desc"] = desc.replace("~1~", str(r["kills"])) if r.get("kills") else desc.replace("~1~", "…")

    cars = []
    for k, model in enumerate(_model_ids(s)):
        i = model - FIRST_VEHICLE
        key = VEHICLE_KEYS[i] if 0 <= i < len(VEHICLE_KEYS) else ""
        cars.append({"n": k + 1, "model": model, "name": txt(key) if key else f"modèle {model}"})

    names = {k: txt(k) for k in ("RAC1", "RAC2", "RAC3", "BIK1", "BIK2", "BIK3")}
    return {"missions": missions, "packages": scm.packages(s), "rampages": rampages,
            "usj": scm.stunt_jumps(s, V_USJ_DONE, V_USJ_POS, N_USJ), "love_cars": cars,
            "names": names, "var_count": s.var_space // 4,
            "signature": raw[SIG_AT:SIG_AT + SIG_LEN].hex(), "signature_at": SIG_AT}


def build_game_data(iso_path: str, say=lambda _t: None) -> dict:
    say("Lecture du script des missions dans l'image disque…")
    data = read_game(iso_path)
    st = Path(iso_path).stat()
    data.update(version=DATA_VERSION, iso_path=iso_path, iso_size=st.st_size, iso_mtime=st.st_mtime)
    save_json("game_data.json", data)
    return data


def load_game_data(iso_path: str | None, say=lambda _t: None) -> dict:
    cached = load_json("game_data.json", {})
    if iso_path:
        try:
            st = Path(iso_path).stat()
            fresh = (cached.get("version") == DATA_VERSION and cached.get("iso_path") == iso_path
                     and cached.get("iso_size") == st.st_size
                     and cached.get("iso_mtime") == st.st_mtime)
            if not fresh:
                return build_game_data(iso_path, say)
        except OSError as exc:
            print("Image disque illisible :", exc)
    elif cached.get("version") != DATA_VERSION:
        return {}
    return cached


def world_to_map(x: float, y: float, size: float) -> tuple[float, float]:
    s = size / (2 * WORLD_HALF)
    return (x + WORLD_HALF) * s, (WORLD_HALF - y) * s


def map_to_world(px: float, py: float, size: float) -> tuple[float, float]:
    s = size / (2 * WORLD_HALF)
    return px / s - WORLD_HALF, WORLD_HALF - py / s
