"""Search all folders in ~/Music, then rename a track and its sidecar together."""
from pathlib import Path
from PyQt5.QtCore import Qt, QUrl, QSignalBlocker, pyqtSignal
from PyQt5.QtGui import QDesktopServices, QKeySequence, QColor
from PyQt5.QtWidgets import (QMenu, QCheckBox, QFrame, QHBoxLayout, QHeaderView,
                             QLabel, QLineEdit, QPushButton, QShortcut, QTableWidget,
                             QTableWidgetItem, QVBoxLayout, QWidget, QAbstractItemView)
from library import scan, probe, MutagenError
from rename_ops import rename_song, new_stem
from theme import theme
from widgets import ACCENT, MUTED, PATH_ROLE, STAR_ROLE, RowActions, artist_order, icon, set_icon

STYLE = """
QWidget { font-family: "Noto Sans CJK SC"; font-size: 14px; color: @ink; }
QWidget#manager { background: transparent; }
QFrame#card { background: rgba(255,255,255,95); border: 1px solid rgba(255,255,255,158); border-radius: 15px; }
QLabel#brand { font-size: 19px; font-weight: 600; }
QLabel#head { font-size: 19px; font-weight: 600; }
QLabel#count { font-size: 14px; color: @muted; }
QLabel#caption { font-size: 13px; color: @muted; }
QLabel#preview { font-size: 14px; color: @accent; background: rgba(255,255,255,125); padding: 12px; border-radius: 8px; }
QLabel#success { color: @accent; font-size: 13px; }
QLabel#error { color: #ac3a2c; font-size: 13px; }
QLineEdit { background: rgba(255,255,255,155); border: 1px solid #dad7df; border-radius: 9px;
            padding: 8px 10px; selection-background-color: @accent; font-size: 15px; }
QLineEdit:focus { border-color: @bright; }
QPushButton { border: 1px solid #ddd9df; border-radius: 9px; padding: 8px 13px; background: #fff; }
QPushButton:hover { background: @tint; }
QPushButton#save { color: white; background: @accent; border: none; padding: 11px; font-weight: 600; }
QPushButton#save:hover { background: @deep; }
QPushButton#save:disabled { background: @glow; }
QTableWidget { background: transparent; border: none; outline: none; selection-background-color: @tint;
               selection-color: @ink; gridline-color: #eeeef1; }
QTableWidget::item { padding: 6px; border-bottom: 1px solid rgba(255,255,255,85); }
QTableWidget::item:hover { background-color: @tint; }
QHeaderView::section { text-align: left; background: rgba(255,255,255,110); color: @muted;
                       border: 0; padding: 8px 6px; font-size: 13px; }
QTableCornerButton::section { background: white; border: none; }
QCheckBox { spacing: 7px; }
QToolTip { padding: 4px; background: @ink; color: white; border: none; }
"""


def label(text, role="caption"):
    widget = QLabel(text)
    widget.setObjectName(role)
    widget.setTextFormat(Qt.PlainText)
    return widget


def action(text, slot, glyph=None):
    w = QPushButton(text)
    if glyph:
        set_icon(w, glyph, ACCENT)
    w.setCursor(Qt.PointingHandCursor)
    w.clicked.connect(slot)
    return w


class RenameManager(QWidget):
    renamed = pyqtSignal(object, object)
    deleteRequested = pyqtSignal(object)

    def __init__(self, root=None, selected=None, parent=None, *, groups):
        super().__init__(parent)
        self.groups = groups
        self.root = (root or Path.home() / "Music").resolve()
        self.root.mkdir(exist_ok=True)
        self.setObjectName("manager")
        self.setStyleSheet(theme().style(STYLE))
        self.current = None
        self.cache = {}
        main = QVBoxLayout(self)
        main.setContentsMargins(18, 1, 18, 17)
        main.setSpacing(9)
        top = QHBoxLayout()
        top.addWidget(label("曲库管理", "brand"))
        top.addSpacing(6)
        top.addWidget(label(str(self.root)))
        top.addStretch()
        top.addWidget(action(" 所在文件夹", self.open_folder, "folder"))
        top.addWidget(action(" 刷新", self.refresh, "reload"))
        main.addLayout(top)
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search_icon = self.search.addAction(icon("search", MUTED), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("搜索歌名、歌手、文件名或分类")
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.edit_title)
        tools.addWidget(self.search, 1)
        tools.addSpacing(12)
        self.only_lrc = QCheckBox("有歌词")
        self.unknown = QCheckBox("缺少歌手")
        for box in [self.only_lrc, self.unknown]:
            box.toggled.connect(self.filter)
            tools.addWidget(box)
            tools.addSpacing(10)
        self.count = label("", "count")
        tools.addWidget(self.count)
        main.addLayout(tools)
        body = QHBoxLayout()
        body.setSpacing(16)
        main.addLayout(body, 1)
        left = QFrame()
        left.setObjectName("card")
        grid = QVBoxLayout(left)
        grid.setContentsMargins(12, 12, 12, 12)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["歌名", "歌手", "歌词", "操作"])
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setColumnWidth(1, 112)
        self.table.setColumnWidth(2, 57)
        header.setSectionResizeMode(3, QHeaderView.Fixed)
        self.table.setColumnWidth(3, 76)
        self.row_actions = RowActions(self.table)
        self.table.setItemDelegateForColumn(3, self.row_actions)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        self.table.verticalHeader().setDefaultSectionSize(45)
        self.table.currentCellChanged.connect(self.select)
        self.table.cellDoubleClicked.connect(self.edit_title)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.song_menu)
        grid.addWidget(self.table)
        body.addWidget(left, 1)
        right = QFrame()
        right.setObjectName("card")
        right.setFixedWidth(320)
        edit = QVBoxLayout(right)
        edit.setContentsMargins(17, 10, 17, 12)
        edit.setSpacing(3)
        body.addWidget(right)
        edit.addWidget(label("编辑歌曲", "head"))
        self.location = label("")
        self.location.setMinimumWidth(0)
        edit.addWidget(self.location)
        edit.addSpacing(1)
        self.title = QLineEdit()
        self.artist = QLineEdit()
        for caption,field in [("歌名", self.title), ("歌手", self.artist)]:
            edit.addWidget(label(caption))
            edit.addWidget(field)
            field.textChanged.connect(self.preview)
        self.artist.setPlaceholderText("未知时可留空")
        self.title.returnPressed.connect(self.artist.setFocus)
        self.artist.returnPressed.connect(self.save)
        edit.addSpacing(2)
        self.preview_caption = label("改名后")
        edit.addWidget(self.preview_caption)
        self.names = label("", "preview")
        self.names.setWordWrap(True)
        self.names.setMinimumHeight(59)
        edit.addWidget(self.names)
        self.status = label("", "success")
        self.status.setWordWrap(True)
        edit.addWidget(self.status, 1)
        buttons = QHBoxLayout()
        self.delete_button = action("删除", self.request_delete)
        self.delete_button.setStyleSheet("color:#9b3328; background:rgba(255,240,234,161); padding:8px 10px;")
        buttons.addWidget(self.delete_button)
        buttons.addWidget(action("重置", self.select))
        self.save_button = action("保存改名", self.save)
        self.save_button.setObjectName("save")
        buttons.addWidget(self.save_button, 1)
        edit.addLayout(buttons)
        for key,slot in [("Ctrl+S", self.save), ("F2", self.edit_title)]:
            QShortcut(QKeySequence(key),self,activated=slot)
        self.refresh(selected=selected)
        self.search.setFocus()

    def song_menu(self, pos):
        item = self.table.itemAt(pos)
        if not item:
            return
        self.table.setCurrentCell(item.row(), item.column())
        menu = QMenu(self)
        menu.addAction("重命名", self.edit_title)
        menu.addAction("删除", self.request_delete)
        menu.exec_(self.table.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def request_delete(self):
        if self.current:
            self.deleteRequested.emit(self.current)

    def open_folder(self):
        folder = self.current.path.parent if self.current else self.root
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def refresh(self, checked=False, *, selected=None):
        selected = selected or (self.current.path if self.current else None)
        self.songs = scan(self.root)[0]
        self.cache = {s: self.cache[s] if s in self.cache else probe(s.path) for s in self.songs}
        self.songs.sort(key=lambda song: artist_order(self.cache[song]))
        self.filter(selected=selected)

    def filter(self, *args, selected=None):
        words = self.search.text().casefold().split()
        self.visible = []
        for song in self.songs:
            info = self.cache[song]
            if self.only_lrc.isChecked() and not (song.lrc or info.embedded):
                continue
            if self.unknown.isChecked() and info.artist:
                continue
            folders = " ".join(str(d) for d in self.groups.folders(song.path))
            starred = "收藏夹" if self.groups.favorite(song.path) else ""
            text = f"{info.title} {info.artist} {song.path.relative_to(self.root)} {folders} {starred}".casefold()
            if all(w in text for w in words):
                self.visible.append(song)
        self.count.setText(f"{len(self.visible)} / {len(self.songs)} 首")
        with QSignalBlocker(self.table):
            self.table.setUpdatesEnabled(False)
            self.table.clearContents()
            self.table.setRowCount(len(self.visible))
            row = 0
            for i,song in enumerate(self.visible):
                info = self.cache[song]
                lrc = "LRC" if song.lrc else ("内嵌" if info.embedded else "—")
                if song.path == selected:
                    row = i
                for col, value in enumerate([info.title,info.artist or "—",lrc]):
                    item = QTableWidgetItem(value)
                    item.setToolTip(str(song.path.relative_to(self.root)))
                    if col:
                        item.setForeground(QColor(theme().accent if col == 2 and lrc != "—" else theme().muted))
                    self.table.setItem(i,col,item)
                actions = QTableWidgetItem()
                actions.setData(PATH_ROLE, song.path)
                actions.setData(STAR_ROLE, self.groups.favorite(song.path))
                self.table.setItem(i, 3, actions)
            if self.visible:
                self.table.setCurrentCell(row,0)
                self.table.selectRow(row)
                self.table.scrollToItem(self.table.item(row,0))
            self.table.setUpdatesEnabled(True)
        self.select()

    def refresh_theme(self):
        self.setStyleSheet(theme().style(STYLE))
        self.search_icon.setIcon(icon("search", MUTED))
        for row in range(self.table.rowCount()):
            self.table.item(row, 1).setForeground(QColor(theme().muted))
            badge = self.table.item(row, 2)
            badge.setForeground(QColor(theme().accent if badge.text() != "—" else theme().muted))
        self.table.viewport().update()

    def update_group(self, path):
        if self.search.text().strip() and self.current:
            info = self.cache[self.current]
            if self.title.text() == info.title and self.artist.text() == info.artist:
                self.filter(selected=self.current.path)
                return
        for i, song in enumerate(self.visible):
            if song.path == path:
                self.table.item(i, 3).setData(STAR_ROLE, self.groups.favorite(path))
                break

    def select(self,*args):
        row = self.table.currentRow()
        self.current = self.visible[row] if 0 <= row < len(self.visible) else None
        info = self.cache.get(self.current)
        self.delete_button.setEnabled(bool(info))
        for field,value in [(self.title,info.title if info else ""), (self.artist,info.artist if info else "")]:
            with QSignalBlocker(field):
                field.setEnabled(bool(info))
                field.setText(value)
                field.setCursorPosition(0)
        src = str(self.current.path.relative_to(self.root)) if info else "没有匹配的歌曲"
        self.location.setToolTip(src)
        self.location.setText(self.location.fontMetrics().elidedText(src,Qt.ElideMiddle,280))
        self.preview()

    def edit_title(self,*args):
        if self.current:
            self.title.setFocus()
            self.title.selectAll()

    def message(self, text, error=False):
        self.status.setObjectName("error" if error else "success")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.status.setText(text)

    def preview(self):
        self.message("")
        self.save_button.setEnabled(False)
        self.names.clear()
        self.preview_caption.setText("改名后")
        if not self.current:
            return
        try:
            name = new_stem(self.artist.text(), self.title.text())
        except ValueError as exc:
            self.message(str(exc), True)
            return
        src = self.current.path
        files = [name + src.suffix]
        if self.current.lrc:
            self.preview_caption.setText("歌曲和歌词将同步改名")
            files.append(name + self.current.lrc.suffix)
        self.names.setToolTip("\n".join(files))
        self.names.setText("\n".join(self.names.fontMetrics().elidedText(f,Qt.ElideMiddle,255) for f in files))
        info = self.cache[self.current]
        self.save_button.setEnabled(name != src.stem or info.title != self.title.text().strip()
                                    or info.artist != self.artist.text().strip())

    def save(self):
        if not self.current or not self.save_button.isEnabled():
            return
        old = self.current.path
        paired = bool(self.current.lrc)
        try:
            dest = rename_song(self.root,self.current,self.artist.text(),self.title.text())
        except (ValueError, OSError, MutagenError, TypeError) as exc:
            self.message(str(exc), True)
            return
        with QSignalBlocker(self.search), QSignalBlocker(self.unknown):
            self.search.clear()
            self.unknown.setChecked(False)
        self.renamed.emit(old, dest)
        self.refresh(selected=dest)
        self.message("歌曲和歌词已同步改名" if paired else "歌曲已改名")
