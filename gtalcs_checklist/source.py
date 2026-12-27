"""Lecture de la partie (PCSX2) et des sauvegardes (cartes mémoire) dans un thread à part."""

import traceback
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer, Signal, Slot

from . import gamefiles, memory, savedata

POLL_MS = 1000
POS_MS = 250             # la position seule est relue 4 fois par seconde
SAVES_EVERY = 5          # relire la liste des sauvegardes toutes les 5 secondes


class SourceWorker(QObject):
    live = Signal(object)             # State de la partie en cours, ou None
    pos = Signal(object)              # position de Toni (x, y), en direct
    saves = Signal(object)            # liste de (chemin, State ou message d'erreur)
    status = Signal(str, str)         # niveau ("ok", "warn", "off"), message
    diag = Signal(object)

    def __init__(self, game: dict, extra_save: str | None):
        super().__init__()
        self.game = game
        self.extra_save = extra_save
        self._keys = None
        self._cache: dict[str, tuple] = {}
        self._mem: memory.EmulatorMemory | None = None
        self._timer: QTimer | None = None
        self._last_error = ""
        self._ticks = 0

    @Slot()
    def start(self):
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.tick)
        self._timer.start(POLL_MS)
        self._pos_timer = QTimer(self)
        self._pos_timer.timeout.connect(self.tick_pos)
        self._pos_timer.start(POS_MS)
        self.tick()

    @Slot()
    def tick_pos(self):
        if self._mem and self._mem.scm is not None:
            try:
                p = self._mem.position()
            except Exception:                          # ne jamais tuer le thread
                return
            if p:
                self.pos.emit(p)

    @Slot()
    def rescan(self):
        if self._mem:
            self._mem.resolve(force=True)
        self._keys = None
        self.tick()

    @Slot(str)
    def set_extra_save(self, path: str):
        self.extra_save = path or None
        self._keys = None
        self._ticks = 0
        self.tick()

    @Slot()
    def tick(self):
        try:
            if self._ticks % SAVES_EVERY == 0:
                self._read_saves()
            self._ticks += 1
            self._read_live()
        except Exception as exc:                       # ne jamais tuer le thread
            msg = f"Erreur : {exc}"
            if msg != self._last_error:
                traceback.print_exc()
                self._last_error = msg
            self.status.emit("warn", msg)

    def _read_saves(self):
        paths = gamefiles.find_saves()
        if self.extra_save and Path(self.extra_save).is_file() \
                and all(str(p).lower() != self.extra_save.lower() for p in paths):
            paths.append(Path(self.extra_save))
        keys = []
        for p in paths:
            try:
                st = p.stat()
                keys.append((str(p), st.st_mtime, st.st_size))
            except OSError:
                keys.append((str(p), None, None))
        if keys == self._keys:
            return
        self._keys = keys
        out = []
        for path, mtime, size in keys:
            cached = self._cache.get(path)
            if cached and cached[0] == (mtime, size):
                out.append((path, cached[1]))
                continue
            try:
                res = savedata.read_save(path)
                self._cache[path] = ((mtime, size), res)
            except PermissionError:
                # PCSX2 garde parfois le fichier ouvert : garder la lecture précédente
                res = cached[1] if cached else "fichier occupé par PCSX2"
                self._keys = None
            except (OSError, savedata.SaveError) as exc:
                res = str(exc)
            out.append((path, res))
        self.saves.emit(out)

    def _read_live(self):
        if self._mem and not self._mem.alive():
            self._mem.close()
            self._mem = None
        if not self._mem:
            found = memory.find_emulator()
            if not found:
                self.status.emit("off", "PCSX2 non lancé — progression lue dans la sauvegarde")
                self.live.emit(None)
                return
            try:
                self._mem = memory.EmulatorMemory(*found, self.game)
            except PermissionError as exc:
                self.status.emit("warn", str(exc))
                return
        try:
            st = self._mem.state()
        except memory.GameNotRunning:
            self.live.emit(None)
            return
        self.diag.emit(dict(self._mem.diag))
        if st is None:
            self.status.emit("warn", "PCSX2 lancé — GTA Liberty City Stories n'est pas chargé")
            self.live.emit(None)
        else:
            self.status.emit("ok", "Partie en cours lue dans PCSX2")
            self.live.emit(st)


class SourceController(QObject):
    rescan = Signal()
    set_extra_save = Signal(str)

    def __init__(self, game: dict, extra_save: str | None, parent=None):
        super().__init__(parent)
        self.thread = QThread()
        self.worker = SourceWorker(game, extra_save)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.start)
        self.rescan.connect(self.worker.rescan)
        self.set_extra_save.connect(self.worker.set_extra_save)

    def start(self):
        self.thread.start()

    def stop(self):
        self.thread.quit()
        self.thread.wait(3000)
