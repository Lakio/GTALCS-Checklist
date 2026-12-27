"""Lecture en direct (lecture seule) de GTA LCS dans l'émulateur PCSX2.

PCSX2 exporte le symbole EEmem : un pointeur vers les 32 Mo de RAM de la console (EE). Le jeu y
charge MAIN.SCM tel quel ; les variables globales du script commencent 8 octets après. On
repère le script en cherchant, dans la RAM, les octets qui suivent l'espace des variables
(ils ne changent jamais), puis on relit les variables à chaque tour.

Dans la zone fixe du programme du jeu (SLES_541.35), la fiche du joueur : à 0x409040 le
pointeur vers Toni (sa position x, y, z est à +0x30, comme dans GTA III) et à 0x4090FC
l'argent (suivi de l'argent affiché).
"""

import math

import ctypes
import ctypes.wintypes as wt
import struct

from . import savedata

PROCESS_NAMES = ("pcsx2-qt.exe", "pcsx2.exe", "pcsx2x64.exe", "pcsx2-avx2.exe")
PROCESS_VM_READ = 0x0010
PROCESS_QUERY_INFORMATION = 0x0400
EE_SIZE = 32 * 1024 * 1024
PLAYER_AT = 0x409040
MONEY_AT = 0x4090FC
POS_IN_PED = 0x30


class GameNotRunning(Exception):
    pass


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wt.DWORD),
                ("cntThreads", wt.DWORD), ("th32ParentProcessID", wt.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wt.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


k32 = ctypes.WinDLL("kernel32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)
k32.OpenProcess.restype = wt.HANDLE
k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
k32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                  ctypes.POINTER(ctypes.c_size_t)]
k32.ReadProcessMemory.restype = wt.BOOL
k32.GetExitCodeProcess.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD)]
k32.CloseHandle.argtypes = [wt.HANDLE]
k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
k32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
psapi.EnumProcessModulesEx.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_void_p), wt.DWORD,
                                       ctypes.POINTER(wt.DWORD), wt.DWORD]


def find_emulator() -> tuple[int, str] | None:
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)          # TH32CS_SNAPPROCESS
    if not snap or snap == wt.HANDLE(-1).value:
        return None
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() in PROCESS_NAMES:
                return entry.th32ProcessID, entry.szExeFile
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)
    return None


class EmulatorMemory:
    def __init__(self, pid: int, exe: str, game: dict):
        self.pid, self.exe = pid, exe
        self.sig = bytes.fromhex(game.get("signature", ""))
        self.sig_at = int(game.get("signature_at", 0x4454))
        self.var_size = 4 * int(game.get("var_count", 4371))
        self.h = k32.OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_INFORMATION, False, pid)
        if not self.h:
            raise PermissionError(f"Impossible d'ouvrir {exe} en lecture "
                                  f"(erreur {ctypes.get_last_error()}).")
        self.ee: int | None = None
        self.scm: int | None = None              # adresse EE du début de MAIN.SCM
        self.diag: dict = {"émulateur": f"{exe} (pid {pid})"}

    def close(self):
        if self.h:
            k32.CloseHandle(self.h)
            self.h = None

    def alive(self) -> bool:
        code = wt.DWORD()
        return bool(self.h) and k32.GetExitCodeProcess(self.h, ctypes.byref(code)) \
            and code.value == 259                       # STILL_ACTIVE

    def raw(self, addr: int, size: int) -> bytes:
        buf = ctypes.create_string_buffer(size)
        got = ctypes.c_size_t()
        if not k32.ReadProcessMemory(self.h, ctypes.c_void_p(addr), buf, size, ctypes.byref(got)) \
                or got.value != size:
            raise OSError("lecture impossible")
        return buf.raw

    def read(self, ee_addr: int, size: int) -> bytes:
        return self.raw(self.ee + (ee_addr & (EE_SIZE - 1)), size)

    # -- EEmem --------------------------------------------------------
    def _module_base(self) -> int:
        mods = (ctypes.c_void_p * 1)()
        need = wt.DWORD()
        if not psapi.EnumProcessModulesEx(self.h, mods, ctypes.sizeof(mods), ctypes.byref(need), 3):
            raise OSError("modules illisibles")
        return mods[0]

    def _export(self, base: int, name: bytes) -> int | None:
        """Adresse d'un symbole exporté, lue dans l'en-tête PE chargé en mémoire."""
        pe = struct.unpack("<I", self.raw(base + 0x3C, 4))[0]
        opt = base + pe + 24
        exp_rva, exp_size = struct.unpack("<II", self.raw(opt + 112, 8))
        if not exp_rva:
            return None
        ed = self.raw(base + exp_rva, 40)
        n_names, funcs, names, ords = struct.unpack_from("<IIII", ed, 24)
        name_ptrs = struct.unpack(f"<{n_names}I", self.raw(base + names, 4 * n_names))
        for i, rva in enumerate(name_ptrs):
            if self.raw(base + rva, len(name) + 1) == name + b"\0":
                o = struct.unpack("<H", self.raw(base + ords + 2 * i, 2))[0]
                return base + struct.unpack("<I", self.raw(base + funcs + 4 * o, 4))[0]
        return None

    def _resolve_ee(self) -> bool:
        if self.ee is not None:
            return True
        base = self._module_base()
        sym = self._export(base, b"EEmem")
        if not sym:
            self.diag["RAM"] = "symbole EEmem absent (version de PCSX2 non gérée)"
            return False
        ee = struct.unpack("<Q", self.raw(sym, 8))[0]
        if not ee:
            self.diag["RAM"] = "RAM de la console pas encore allouée"
            return False
        self.ee = ee
        self.diag["RAM"] = hex(ee)
        return True

    def resolve(self, force: bool = False) -> bool:
        """Cherche MAIN.SCM dans la RAM de la console. Vrai si trouvé."""
        if force:
            self.scm = None
        if self.scm is not None:
            return True
        try:
            if not self._resolve_ee() or not self.sig:
                return False
            ram = self.read(0, EE_SIZE)
        except OSError:
            self.ee = None
            return False
        at = ram.find(self.sig)
        if at < 0:
            self.diag["script"] = "LCS non chargé (script introuvable)"
            return False
        self.scm = at - self.sig_at
        self.diag["script"] = f"MAIN.SCM à {self.scm:#x} (EE)"
        return True

    def state(self) -> savedata.State | None:
        """Variables du script de la partie en cours ; None si le jeu n'est pas chargé."""
        if not self.alive():
            raise GameNotRunning()
        if not self.resolve():
            return None
        try:
            if self.read(self.scm + self.sig_at, len(self.sig)) != self.sig:
                self.scm = None
                return None
            vars_ = self.read(self.scm + 8, self.var_size)
            money = struct.unpack("<i", self.read(MONEY_AT, 4))[0]
        except OSError:
            self.ee = self.scm = None
            return None
        st = savedata.State(source="live", label="partie en cours (PCSX2)", vars=vars_)
        if 0 <= money < 1_000_000_000:
            st.money = money
        st.pos = self.position()
        return st

    def position(self) -> tuple[float, float] | None:
        """Position de Toni (x, y), lue seule (assez rapide pour être lue souvent)."""
        if self.ee is None or self.scm is None:
            return None
        try:
            ped = struct.unpack("<I", self.read(PLAYER_AT, 4))[0]
            if not 0x100000 <= ped < EE_SIZE:
                return None
            x, y, z = struct.unpack("<3f", self.read(ped + POS_IN_PED, 12))
        except OSError:
            return None
        if all(math.isfinite(v) for v in (x, y, z)) and abs(x) < 2500 and abs(y) < 2500 \
                and (x, y) != (0.0, 0.0):
            return (x, y)
        return None
