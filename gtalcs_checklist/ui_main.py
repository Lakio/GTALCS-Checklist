"""Fenêtre principale : checklist à gauche, carte de Liberty City à droite."""

import math
import re
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QBrush, QColor, QFont, QKeySequence
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QDialogButtonBox,
                               QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar,
                               QPushButton, QSplitter, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from . import APP_NAME, __version__, gamefiles, savedata
from .catalog import (SIDE, TOTAL_POINTS, V_LOVE_CARS, Item, all_items, build_catalog, evaluate,
                      percent, progress, where)
from .source import SourceController
from .ui_map import LAYERS, MapView

STATUS_COLORS = {"ok": "#2ecc71", "warn": "#f39c12", "off": "#7f8c8d"}
ROLE_ITEM = Qt.UserRole + 1


class MainWindow(QMainWindow):
    def __init__(self, iso_path: str | None, game_data: dict, map_path: str | None):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1500, 900)
        self.settings = gamefiles.load_json("settings.json", {})
        self.manual: dict[str, bool] = gamefiles.load_json("progress.json", {})
        self.iso_path = iso_path
        self.game_data = game_data
        self.map_path = map_path
        self.cats = build_catalog(game_data)
        self.items = all_items(self.cats)
        self.by_id = {it.id: it for it in self.items}
        self.live: savedata.State | None = None
        self.saves: list = []                                # (chemin, State ou erreur)
        self.save_path: str | None = self.settings.get("save_path")
        self.extra_save: str | None = self.settings.get("extra_save")
        self.emu_diag: dict = {}
        self.auto: dict[str, bool | None] = {}
        self.my_pos: tuple[float, float] | None = None       # position utilisée (monde)
        self.typed_pos: tuple[float, float] | None = None    # saisie à la main
        self.live_pos = False                                # position suivie en direct

        self._build_ui()
        self._build_menu()
        self.refresh()

        self.source = SourceController(game_data, self.extra_save, self)
        self.source.worker.live.connect(self.on_live)
        self.source.worker.pos.connect(self.on_pos)
        self.source.worker.saves.connect(self.on_saves)
        self.source.worker.status.connect(self.on_status)
        self.source.worker.diag.connect(lambda d: setattr(self, "emu_diag", d))
        self.source.start()

    # ================================================================ UI
    def _build_ui(self):
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 4)

        head = QHBoxLayout()
        self.lbl_pct = QLabel()
        self.lbl_pct.setFont(QFont(self.font().family(), 13, QFont.Bold))
        self.bar_pct = QProgressBar()
        self.bar_pct.setMaximumWidth(260)
        self.lbl_total = QLabel()
        head.addWidget(self.lbl_pct)
        head.addWidget(self.bar_pct)
        head.addSpacing(16)
        head.addWidget(self.lbl_total)
        head.addStretch(1)
        self.lbl_source = QLabel()
        self.lbl_source.setTextFormat(Qt.RichText)
        head.addWidget(self.lbl_source)
        root.addLayout(head)

        self.lbl_live = QLabel()
        self.lbl_live.setTextFormat(Qt.RichText)
        self.lbl_live.setWordWrap(True)
        self.lbl_live.setStyleSheet("QLabel { background: #16191d; border: 1px solid #2c3138; "
                                    "border-radius: 4px; padding: 5px 8px; }")
        root.addWidget(self.lbl_live)

        split = QSplitter(Qt.Horizontal)
        root.addWidget(split, 1)

        # -- Checklist ------------------------------------------------------
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.apply_filter)
        self.chk_hide_done = QCheckBox("Masquer les terminés")
        self.chk_hide_done.setChecked(self.settings.get("hide_done", False))
        self.chk_hide_done.toggled.connect(self.apply_filter)
        self.chk_hide_done.toggled.connect(self._save_settings)
        tools.addWidget(self.search, 1)
        tools.addWidget(self.chk_hide_done)
        lv.addLayout(tools)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Élément", "État", "Détecté par"])
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tree.itemChanged.connect(self.on_item_changed)
        self.tree.itemClicked.connect(self.on_item_clicked)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.on_context_menu)
        lv.addWidget(self.tree, 1)
        split.addWidget(left)

        # -- Carte ----------------------------------------------------------
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        bar.addStretch(1)
        bar.addWidget(QLabel("Ma position :"))
        self.ed_pos = QLineEdit()
        self.ed_pos.setPlaceholderText("x y (coordonnées du monde)")
        self.ed_pos.setToolTip("Tape tes coordonnées (par exemple « 1140 -243 ») : la carte les "
                               "montre et l'appli indique ce qui reste à faire le plus près. Sans "
                               "saisie, c'est l'endroit de la sauvegarde qui sert.")
        self.ed_pos.setMaximumWidth(190)
        self.ed_pos.setClearButtonEnabled(True)
        self.ed_pos.textChanged.connect(self.on_pos_changed)
        bar.addWidget(self.ed_pos)
        rv.addLayout(bar)

        layer_bar = QHBoxLayout()
        self.layer_checks: dict[str, QCheckBox] = {}
        hidden = set(self.settings.get("hidden_layers", []))
        for key, (label, color, _r) in LAYERS.items():
            cb = QCheckBox(label)
            cb.setChecked(key not in hidden)
            cb.setStyleSheet(f"QCheckBox::indicator:checked {{ background: {color}; "
                             f"border: 1px solid #222; border-radius: 3px; }}")
            cb.toggled.connect(lambda on, k=key: self.on_layer_toggled(k, on))
            self.layer_checks[key] = cb
            layer_bar.addWidget(cb)
        self.chk_map_done = QCheckBox("Montrer les terminés (gris)")
        self.chk_map_done.setChecked(self.settings.get("map_show_done", True))
        layer_bar.addWidget(self.chk_map_done)
        self.chk_follow = QCheckBox("Suivre ma position")
        self.chk_follow.setChecked(self.settings.get("map_follow", False))
        layer_bar.addWidget(self.chk_follow)
        layer_bar.addStretch(1)
        btn_fit = QPushButton("Carte entière")
        layer_bar.addWidget(btn_fit)
        self.lbl_coords = QLabel()
        self.lbl_coords.setMinimumWidth(110)
        layer_bar.addWidget(self.lbl_coords)
        rv.addLayout(layer_bar)

        self.map = MapView()
        self.map.set_background(self.map_path)
        self.map.follow_player = self.chk_follow.isChecked()
        self.chk_follow.toggled.connect(self.on_follow_toggled)
        for key in LAYERS:
            self.map.set_layer_visible(key, self.layer_checks[key].isChecked())
        self.map.set_show_done(self.chk_map_done.isChecked())
        self.chk_map_done.toggled.connect(self.on_map_done_toggled)
        btn_fit.clicked.connect(self.map.fit)
        self.map.coordsHovered.connect(
            lambda x, y: self.lbl_coords.setText(f"{x:.0f}, {y:.0f}"))
        rv.addWidget(self.map, 1)
        split.addWidget(right)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([600, 900])

        self.setCentralWidget(central)
        self._populate_tree()

    def _build_menu(self):
        m = self.menuBar().addMenu("&Fichier")
        self.save_menu = m.addMenu("Sauvegarde lue")
        self.save_group = QActionGroup(self)
        act = QAction("Ouvrir un fichier de sauvegarde…", self)
        act.setShortcut(QKeySequence.Open)
        act.triggered.connect(self.choose_save)
        m.addAction(act)
        m.addSeparator()
        act = QAction("Image disque du jeu (.iso)…", self)
        act.triggered.connect(self.choose_iso)
        m.addAction(act)
        act = QAction("Fond de carte (image)…", self)
        act.triggered.connect(self.choose_map)
        m.addAction(act)
        m.addSeparator()
        act = QAction("Quitter", self)
        act.setShortcut(QKeySequence.Quit)
        act.triggered.connect(self.close)
        m.addAction(act)

        m = self.menuBar().addMenu("&Outils")
        act = QAction("Diagnostic de lecture…", self)
        act.triggered.connect(self.show_diagnostics)
        m.addAction(act)
        act = QAction("Relancer la recherche dans PCSX2", self)
        act.triggered.connect(lambda: self.source.rescan.emit())
        m.addAction(act)
        act = QAction("Effacer toutes les coches manuelles…", self)
        act.triggered.connect(self.clear_manual)
        m.addAction(act)

        m = self.menuBar().addMenu("&Aide")
        act = QAction("À propos", self)
        act.triggered.connect(self.show_about)
        m.addAction(act)

    def _populate_tree(self):
        self.tree.blockSignals(True)
        self.tree.clear()
        self.cat_nodes: dict[str, QTreeWidgetItem] = {}
        self.item_nodes: dict[str, QTreeWidgetItem] = {}
        bold = QFont(self.tree.font())
        bold.setBold(True)
        for cat in self.cats:
            cnode = QTreeWidgetItem([cat.name, "", ""])
            cnode.setFont(0, bold)
            self.tree.addTopLevelItem(cnode)
            self.cat_nodes[cat.id] = cnode
            groups: dict[str, QTreeWidgetItem] = {}
            for it in cat.items:
                parent = cnode
                if it.group:
                    if it.group not in groups:
                        g = QTreeWidgetItem([it.group, "", ""])
                        g.setData(0, ROLE_ITEM, f"group:{it.group}")
                        g.setForeground(0, QBrush(QColor("#8e9aaf")))
                        cnode.addChild(g)
                        groups[it.group] = g
                    parent = groups[it.group]
                node = QTreeWidgetItem([it.name, "", ""])
                node.setData(0, ROLE_ITEM, it.id)
                node.setFlags(node.flags() | Qt.ItemIsUserCheckable)
                node.setCheckState(0, Qt.Unchecked)
                tip = [it.note] if it.note else []
                if it.positions:
                    tip.append("Clic : voir sur la carte")
                node.setToolTip(0, "\n".join(tip))
                parent.addChild(node)
                self.item_nodes[it.id] = node
            cnode.setExpanded(cat is self.cats[0])
        self.tree.blockSignals(False)

    # ======================================================= Données
    def saved_state(self) -> savedata.State | None:
        for path, st in self.saves:
            if path == self.save_path and isinstance(st, savedata.State):
                return st
        return None

    def state(self) -> savedata.State | None:
        return self.live or self.saved_state()

    def on_live(self, st):
        self.live = st
        pos = st.pos if st and st.pos else None
        if pos:
            self.live_pos = True
            self.my_pos = pos
            self.ed_pos.blockSignals(True)
            self.ed_pos.setText(f"{pos[0]:.0f} {pos[1]:.0f}")
            self.ed_pos.blockSignals(False)
            self.ed_pos.setReadOnly(True)
            self.ed_pos.setClearButtonEnabled(False)
        elif self.live_pos:                          # plus de position en direct
            self.live_pos = False
            self.my_pos = self.typed_pos
            self.ed_pos.setReadOnly(False)
            self.ed_pos.setClearButtonEnabled(True)
        self.refresh()

    def on_pos(self, pos):
        """Position en direct, entre deux relectures complètes : seulement la carte et le champ."""
        if not self.live_pos or pos == self.my_pos:
            return
        self.my_pos = pos
        self.ed_pos.blockSignals(True)
        self.ed_pos.setText(f"{pos[0]:.0f} {pos[1]:.0f}")
        self.ed_pos.blockSignals(False)
        self.map.set_player(pos)

    def _pos_here(self) -> tuple[float, float] | None:
        if self.my_pos:
            return self.my_pos
        st = self.saved_state()
        return st.pos if st and not self.live else None

    def on_saves(self, saves):
        self.saves = saves
        valid = [p for p, s in saves if isinstance(s, savedata.State)]
        if valid and self.save_path not in valid:
            def mtime(p):                            # par défaut : la plus récente
                try:
                    return Path(p).stat().st_mtime
                except OSError:
                    return 0
            self.save_path = max(valid, key=mtime)
        self.save_menu.clear()
        for a in self.save_group.actions():
            self.save_group.removeAction(a)
        if not saves:
            self.save_menu.addAction("Aucune sauvegarde trouvée").setEnabled(False)
        for path, st in saves:
            ok = isinstance(st, savedata.State)
            a = QAction(st.label if ok else f"{Path(path).name} — {st}", self, checkable=True)
            a.setChecked(path == self.save_path)
            a.setEnabled(ok)
            a.triggered.connect(lambda _on, p=path: self.set_save(p))
            self.save_group.addAction(a)
            self.save_menu.addAction(a)
        self.refresh()

    def set_save(self, path: str):
        self.save_path = path
        self.settings["save_path"] = path
        self._save_settings()
        self.refresh()

    def on_status(self, level: str, text: str):
        color = STATUS_COLORS.get(level, "#7f8c8d")
        self.lbl_source.setText(f'<span style="color:{color}; font-size:16px">●</span> {text}')

    def effective(self, it: Item) -> bool:
        if it.id in self.manual:
            return self.manual[it.id]
        return self.auto.get(it.id) is True

    def refresh(self):
        st = self.state()
        self.auto = {it.id: evaluate(it.rule, st) for it in self.items}
        self._refresh_tree(st)
        self._refresh_header(st)
        self._refresh_map()

    def _source_text(self, st) -> str:
        if st is None:
            return "inconnu"
        return "partie" if st.source == "live" else "sauvegarde"

    def _refresh_tree(self, st):
        self.tree.blockSignals(True)
        green, grey, orange = QColor("#27ae60"), QColor("#95a5a6"), QColor("#e67e22")
        for cat in self.cats:
            done = total = 0
            for it in cat.items:
                node = self.item_nodes[it.id]
                eff = self.effective(it)
                auto = self.auto.get(it.id)
                node.setCheckState(0, Qt.Checked if eff else Qt.Unchecked)
                prog = progress(it.rule, st)
                node.setText(0, it.name + (f"  ({prog})" if prog and not eff else ""))
                node.setText(1, "Fait" if eff else "À faire")
                node.setForeground(1, QBrush(green if eff else orange))
                if it.id in self.manual:
                    node.setText(2, "manuel")
                    node.setForeground(2, QBrush(QColor("#9b59b6")))
                elif auto is None:
                    node.setText(2, "inconnu")
                    node.setForeground(2, QBrush(grey))
                else:
                    node.setText(2, self._source_text(st))
                    node.setForeground(2, QBrush(green))
                total += 1
                done += eff
            cnode = self.cat_nodes[cat.id]
            cnode.setText(1, f"{done}/{total}")
            cnode.setForeground(1, QBrush(green if total and done == total else grey))
            for gi in range(cnode.childCount()):
                g = cnode.child(gi)
                its = [self.by_id[g.child(k).data(0, ROLE_ITEM)] for k in range(g.childCount())]
                if its:
                    n = sum(self.effective(i) for i in its)
                    g.setText(1, f"{n}/{len(its)}")
                    g.setForeground(1, QBrush(green if n == len(its) else grey))
        self.tree.blockSignals(False)
        self.apply_filter()

    def _refresh_header(self, st):
        total = len(self.items)
        done = sum(self.effective(it) for it in self.items)
        self.lbl_total.setText(f"Checklist : {done}/{total}")
        rom = self.game_data
        if st and rom.get("missions"):
            pct, n, of = percent(st, rom)
            self.lbl_pct.setText(f"{pct:.2f} % terminé".replace(".", ","))
            self.bar_pct.setRange(0, of)
            self.bar_pct.setValue(n)
            self.bar_pct.setFormat(f"{n}/{of} points")
            self.bar_pct.setToolTip(f"Pourcentage calculé comme le jeu : {TOTAL_POINTS} points "
                                    "(70 missions de l'histoire, 43 missions annexes, une par "
                                    "tranche de 10 paquets, 20 saccages, 26 sauts uniques et leur "
                                    "bonus, les 16 voitures de Love Media).")
        else:
            self.lbl_pct.setText("— % terminé")
            self.bar_pct.setRange(0, 1)
            self.bar_pct.setValue(0)
            self.bar_pct.setFormat("")

        if not st:
            if not rom.get("missions"):
                msg = ("Image disque du jeu non lue : indique-la dans <b>Fichier → Image disque du "
                       "jeu</b>. Elle sert à lire les missions, les paquets et leurs positions.")
            elif not self.saves:
                msg = ("Aucune sauvegarde trouvée sur les cartes mémoire « dossier » de PCSX2. "
                       "Lance la partie dans PCSX2, ou ouvre un fichier de sauvegarde.")
            else:
                msg = "Aucune sauvegarde lisible : choisis-en une dans <b>Fichier → Sauvegarde lue</b>."
            self.lbl_live.setText(f'<span style="color:#7d8590">{msg}</span>')
            return
        v = st.var
        miss = rom.get("missions", [])
        src = "Partie en cours" if st.source == "live" else f"Sauvegarde {st.label}"
        parts = [f"<b>{src}</b>"]
        if st.money is not None:
            parts.append(f"Argent <b>{st.money:,} $</b>".replace(",", " "))
        parts.append(f"Missions <b>{sum(v(m['counter']) >= m['n'] + 1 for m in miss)}</b>/{len(miss)}")
        parts.append(f"Paquets <b>{sum(v(p['var']) != 0 for p in rom['packages'])}</b>/100")
        parts.append(f"Saccages <b>{sum(v(r['var']) == 1 for r in rom['rampages'])}</b>/20")
        parts.append(f"Sauts <b>{sum(v(u['var']) == 1 for u in rom['usj'])}</b>/26")
        parts.append(f"Love Media <b>{sum(v(V_LOVE_CARS + k) != 0 for k in range(16))}</b>/16")
        near = self._nearest()
        text = "   ·   ".join(parts)
        if near:
            text += "<br>Le plus près de toi : " + "   ·   ".join(near)
        self.lbl_live.setText(text)

    def _nearest(self, n: int = 3) -> list[str]:
        here = self._pos_here()
        if not here:
            return []
        cands = []
        for it in self.items:
            if not it.positions or self.effective(it) or it.layer == "love":
                continue
            p = min(it.positions, key=lambda q: math.dist(here, q))
            cands.append((math.dist(here, p), it, p))
        cands.sort(key=lambda c: c[0])
        return [f"{it.name.split(' — ')[0]} ({where(p)}, à {d:.0f} m)" for d, it, p in cands[:n]]

    def _refresh_map(self):
        for layer in LAYERS:
            entries = []
            if layer == "love":
                cars = [it for it in self.items if it.layer == "love"]
                if cars:
                    missing = [it.name for it in cars if not self.effective(it)]
                    p = cars[0].positions[0]
                    tip = (f"Garage de Love Media\n{where(p)}\n"
                           + (f"Il manque : {', '.join(missing)}" if missing
                              else "Toutes les voitures sont livrées"))
                    entries.append((p[0], p[1], tip, not missing))
            else:
                for it in self.items:
                    if it.layer != layer:
                        continue
                    done = self.effective(it)
                    for p in it.positions:
                        tip = f"{it.name.split(' — ')[0]}\n{where(p)} — {'fait' if done else 'à faire'}"
                        if " — " in it.name:
                            tip += "\n" + it.name.split(" — ", 1)[-1]
                        entries.append((p[0], p[1], tip, done))
            self.map.set_markers(layer, entries)
        self.map.set_player(self._pos_here())

    # ======================================================= Actions
    def apply_filter(self):
        text = self.search.text().strip().lower()
        hide_done = self.chk_hide_done.isChecked()
        for cat in self.cats:
            cnode = self.cat_nodes[cat.id]
            any_visible = False
            for gi in range(cnode.childCount()):
                child = cnode.child(gi)
                nodes = [child.child(k) for k in range(child.childCount())] if child.childCount() else [child]
                group_visible = False
                for node in nodes:
                    it = self.by_id.get(node.data(0, ROLE_ITEM))
                    if not it:
                        continue
                    visible = (not (hide_done and self.effective(it))
                               and (not text or text in it.name.lower() or text in it.note.lower()
                                    or text in cat.name.lower() or text in it.group.lower()))
                    node.setHidden(not visible)
                    group_visible |= visible
                child.setHidden(not group_visible)
                any_visible |= group_visible
            cnode.setHidden(not any_visible)
            if text and any_visible:
                cnode.setExpanded(True)

    def on_item_changed(self, node: QTreeWidgetItem, column: int):
        it = self.by_id.get(node.data(0, ROLE_ITEM))
        if not it or column != 0:
            return
        checked = node.checkState(0) == Qt.Checked
        if checked == bool(self.auto.get(it.id)):
            self.manual.pop(it.id, None)
        else:
            self.manual[it.id] = checked
        gamefiles.save_json("progress.json", self.manual)
        QTimer.singleShot(0, self.refresh)

    def on_item_clicked(self, node: QTreeWidgetItem, _col: int):
        it = self.by_id.get(node.data(0, ROLE_ITEM))
        if not it or not it.positions:
            return
        if it.layer in self.layer_checks:
            self.layer_checks[it.layer].setChecked(True)
        target = it.positions[0]
        here = self._pos_here()
        if here and len(it.positions) > 1:
            target = min(it.positions, key=lambda p: math.dist(here, p))
        self.map.focus_world(target[0], target[1])

    def on_pos_changed(self, text: str):
        nums = re.findall(r"-?\d+(?:[.,]\d+)?", text)
        self.typed_pos = (float(nums[0].replace(",", ".")), float(nums[1].replace(",", "."))) \
            if len(nums) >= 2 else None
        if not self.live_pos:
            self.my_pos = self.typed_pos
        self.refresh()

    def on_follow_toggled(self, on: bool):
        self.map.follow_player = on
        self.settings["map_follow"] = on
        self._save_settings()
        if on:
            self.map.center_on_player()

    def on_context_menu(self, point):
        node = self.tree.itemAt(point)
        item_id = node.data(0, ROLE_ITEM) if node else None
        if not item_id or item_id not in self.manual:
            return
        menu = QMenu(self)
        act = menu.addAction("Revenir à la détection automatique")
        if menu.exec(self.tree.viewport().mapToGlobal(point)) == act:
            self.manual.pop(item_id, None)
            gamefiles.save_json("progress.json", self.manual)
            self.refresh()

    def on_layer_toggled(self, key: str, on: bool):
        self.map.set_layer_visible(key, on)
        self._save_settings()

    def on_map_done_toggled(self, on: bool):
        self.map.set_show_done(on)
        self._save_settings()

    def choose_save(self):
        start = str(Path(self.save_path).parent) if self.save_path else ""
        path, _ = QFileDialog.getOpenFileName(self, "Ouvrir une sauvegarde de GTA LCS (PS2)", start,
                                              "Tous les fichiers (*)")
        if not path:
            return
        try:
            savedata.read_save(path)
        except (OSError, savedata.SaveError) as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
            return
        self.extra_save = str(Path(path))
        self.settings["extra_save"] = self.extra_save
        self.set_save(self.extra_save)
        self.source.set_extra_save.emit(self.extra_save)

    def choose_iso(self):
        start = str(Path(self.iso_path).parent) if self.iso_path else ""
        path, _ = QFileDialog.getOpenFileName(self, "Image disque de GTA LCS (PS2, version européenne)",
                                              start, "Image disque (*.iso);;Tous (*)")
        if not path:
            return
        if not gamefiles.is_iso(path):
            QMessageBox.warning(self, APP_NAME, "Ce fichier n'est pas l'image disque européenne de "
                                                "GTA Liberty City Stories (SLES-54135).")
            return
        self.settings["iso_path"] = path
        self._save_settings()
        QMessageBox.information(self, APP_NAME, "Image disque enregistrée. Relance l'application "
                                                "pour relire les missions et les positions.")

    def choose_map(self):
        path, _ = QFileDialog.getOpenFileName(self, "Fond de carte (image carrée de -2000 à 2000)",
                                              "", "Images (*.png *.jpg *.bmp);;Tous (*)")
        if not path:
            return
        self.settings["map_path"] = path
        self._save_settings()
        self.map_path = path
        self.map.set_background(path)
        self._refresh_map()

    def clear_manual(self):
        if QMessageBox.question(self, APP_NAME, "Effacer toutes les coches manuelles ?") \
                == QMessageBox.Yes:
            self.manual.clear()
            gamefiles.save_json("progress.json", self.manual)
            self.refresh()

    def show_diagnostics(self):
        rom = self.game_data
        lines = [f"Image disque : {self.iso_path}", f"Fond de carte : {self.map_path}",
                 f"Sauvegarde lue : {self.save_path}", ""]
        for k, v in self.emu_diag.items():
            lines.append(f"PCSX2 — {k} : {v}")
        if not self.emu_diag:
            lines.append("PCSX2 : non lancé")
        lines.append("")
        counters = sorted({m["counter"] for m in rom.get("missions", [])})
        for title, st in [("Partie en cours", self.live)] + [(f"Sauvegarde {p}", s) for p, s in self.saves]:
            if not isinstance(st, savedata.State):
                lines.append(f"{title} : {st or 'rien'}")
                continue
            pct, n, of = percent(st, rom) if rom.get("missions") else (0, 0, 0)
            lines.append(f"{title} : {pct:.2f} % ({n}/{of}), position {st.pos}")
            lines.append("  compteurs des missions : " + ", ".join(f"g{c}={st.var(c)}" for c in counters))
            lines.append("  missions annexes : " + ", ".join(
                f"{sid}={st.var(rule[1])}" for sid, _n, _g, _i, rule, _t in SIDE))
        lines.append("")
        lines.append(f"Données lues dans le jeu : {len(rom.get('missions', []))} missions, "
                     f"{len(rom.get('packages', []))} paquets, {len(rom.get('rampages', []))} "
                     f"saccages, {len(rom.get('usj', []))} sauts")
        lines.append(f"Dossier des données : {gamefiles.app_dir()}")
        lines.append("Cartes mémoire : " + ", ".join(str(p) for p in gamefiles.memcard_dirs()))

        dlg = QDialog(self)
        dlg.setWindowTitle("Diagnostic")
        dlg.resize(780, 600)
        lay = QVBoxLayout(dlg)
        txt = QPlainTextEdit("\n".join(lines))
        txt.setReadOnly(True)
        txt.setFont(QFont("Consolas", 9))
        lay.addWidget(txt)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dlg.reject)
        btn_copy = buttons.addButton("Copier", QDialogButtonBox.ActionRole)
        btn_copy.clicked.connect(lambda: QApplication.clipboard().setText(txt.toPlainText()))
        lay.addWidget(buttons)
        dlg.exec()

    def show_about(self):
        QMessageBox.about(self, APP_NAME, (
            f"<b>{APP_NAME} {__version__}</b><br><br>"
            "Checklist 100 % de GTA Liberty City Stories (PS2, version européenne) : 70 missions "
            "de l'histoire, 43 missions annexes, 100 paquets cachés, 20 saccages, 26 sauts uniques "
            "et les 16 voitures de Love Media.<br>"
            "Lit la partie en cours dans l'émulateur PCSX2 (lecture seule) et les sauvegardes des "
            "cartes mémoire « dossier ». Le pourcentage est calculé comme dans le jeu.<br><br>"
            "Les missions, les paquets et leurs positions sont tirés de ton image disque. Le fond "
            "de carte est celui de GTA III (même ville), s'il est installé."))

    def _save_settings(self):
        self.settings["hide_done"] = self.chk_hide_done.isChecked()
        self.settings["map_show_done"] = self.chk_map_done.isChecked()
        self.settings["hidden_layers"] = [k for k, cb in self.layer_checks.items() if not cb.isChecked()]
        stored = gamefiles.load_json("settings.json", {})
        stored.update(self.settings)
        gamefiles.save_json("settings.json", stored)

    def closeEvent(self, event):
        self._save_settings()
        self.source.stop()
        super().closeEvent(event)
