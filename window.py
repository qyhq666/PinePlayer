"""Main window layout and desktop window interactions."""
from PyQt5.QtCore import Qt, QPoint, QEvent
from PyQt5.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import (QApplication, QPushButton, QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QLabel,
                             QLineEdit, QListWidget, QMenu, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from artwork import Cover
from glass import Glass
from theme import DEFAULT_THEME, THEMES, theme, theme_key
from song_groups import FAVORITES
from widgets import (ACCENT, ASSETS, LYRIC_COLORS, LYRIC_SIZES, LYRIC_SPACING, MUTED,
                     Elided, Slider, SongDelegate, Switch, Volume, button, icon, set_icon)


def label(text, style):
    item = QLabel(text)
    item.setObjectName(style)
    item.setTextFormat(Qt.PlainText)
    return item


def rule(vertical=False):
    widget = QFrame()
    widget.setObjectName("rule")
    if vertical:
        widget.setFixedSize(1, 18)
    else:
        widget.setFixedHeight(1)
    return widget


class Window(QWidget):
    def __init__(self):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("爱听")
        self.setMinimumSize(808, 552)
        self.resize(944, 634)
        self.setAcceptDrops(True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.setFocusPolicy(Qt.StrongFocus)
        self.shell = Glass()
        self.shell.setObjectName("shell")
        outer.addWidget(self.shell)
        root = QVBoxLayout(self.shell)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.title_bar = self.header()
        self.title_bar.setContextMenuPolicy(Qt.CustomContextMenu)
        self.title_bar.customContextMenuRequested.connect(self.title_menu)
        self.title_bar.setToolTip("右键置顶或退出 · Ctrl + Alt + M 显示或隐藏歌词")
        root.addWidget(self.title_bar)
        self.sections = QStackedWidget()
        self.listening = QWidget()
        self.sections.addWidget(self.listening)
        root.addWidget(self.sections, 1)
        self.manager = None
        body = QHBoxLayout(self.listening)
        body.setSpacing(0)
        body.setContentsMargins(0, 0, 15, 15)
        body.addWidget(self.panel(), 39)
        self.sheet = self.library()
        body.addWidget(self.sheet, 61)

    def header(self):
        bar = QWidget()
        bar.setFixedHeight(64)
        row = QHBoxLayout(bar)
        row.setContentsMargins(22, 0, 13, 0)
        row.setSpacing(5)
        logo = QLabel()
        logo.setPixmap(QPixmap(str(ASSETS / "icon.svg")).scaled(36, 36, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        row.addWidget(logo)
        row.addSpacing(5)
        row.addWidget(label("爱听", "brand"))
        row.addStretch()
        self.manager_button = button("edit", "搜索 Music 曲库，同步改名歌曲与歌词", self.toggle_manager,
                                     text=" 曲库管理", style="manage", glyph=17, color=ACCENT, size=34)
        row.addWidget(self.manager_button)
        row.addSpacing(7)
        self.lyrics_switch = Switch()
        row.addWidget(self.lyrics_switch)
        self.theme_button = button("palette", "切换配色与封面", self.theme_menu, size=34, glyph=21, color=ACCENT)
        row.addWidget(self.theme_button)
        self.glass_button = button("glass", "调整窗口透明度", self.glass_menu, size=34, glyph=19)
        row.addWidget(self.glass_button)
        row.addSpacing(10)
        row.addWidget(rule(True))
        row.addSpacing(10)
        row.addWidget(button("min", "收起播放器，保留桌面歌词", self.showMinimized, size=32, glyph=17))
        self.max_button = button("max", "最大化", self.maximize, size=32, glyph=17)
        row.addWidget(self.max_button)
        row.addWidget(button("close", "关闭播放器", self.close, style="quit", size=32, glyph=17))
        return bar

    def panel(self):
        panel = QFrame()
        panel.setObjectName("panel")
        panel.setMinimumWidth(318)
        panel.setMaximumWidth(490)
        column = QVBoxLayout(panel)
        column.setContentsMargins(32, 3, 32, 16)
        column.setSpacing(0)
        self.cover = Cover()
        self.cover.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        column.addWidget(self.cover, 1)
        column.addSpacing(18)
        self.title = Elided("title")
        self.title.setFixedHeight(43)
        self.artist = Elided("artist")
        self.artist.setFixedHeight(29)
        column.addWidget(self.title)
        column.addWidget(self.artist)
        column.addSpacing(17)
        self.seek = Slider("播放进度", 0)
        self.seek.setSingleStep(5000)
        column.addWidget(self.seek)
        clocks = QHBoxLayout()
        clocks.setContentsMargins(4, 0, 4, 0)
        self.elapsed = label("0:00", "clock")
        self.length = label("0:00", "clock")
        clocks.addWidget(self.elapsed)
        clocks.addStretch()
        clocks.addWidget(self.length)
        column.addLayout(clocks)
        column.addSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(0)
        self.mode_button = button("repeat", "列表循环", self.cycle_mode, style="minor", color=MUTED)
        self.prev_button = button("prev", "上一首  Ctrl + ←", lambda: self.skip(-1),
                                  size=40, glyph=23, style="transport")
        self.play_button = button("play", "播放  空格", self.toggle_play, size=64, glyph=28,
                                  color="#ffffff", style="play")
        self.next_button = button("next", "下一首  Ctrl + →", lambda: self.skip(1),
                                  size=40, glyph=23, style="transport")
        self.volume = Volume(self)
        self.volume_button = button("volume", "调节音量", lambda: self.volume.popup(self.volume_button),
                                    color=MUTED, style="minor")
        for i, btn in enumerate((self.mode_button, self.prev_button, self.play_button,
                                 self.next_button, self.volume_button)):
            if i:
                row.addStretch()
            row.addWidget(btn)
        column.addLayout(row)
        return panel

    def library(self):
        page = Glass(inner=True)
        column = QVBoxLayout(page)
        column.setContentsMargins(22, 20, 22, 12)
        column.setSpacing(0)
        row = QHBoxLayout()
        row.setSpacing(7)
        row.addWidget(label("本地音乐", "heading"))
        row.addSpacing(3)
        self.count = label("0 首", "count")
        self.count.setFixedHeight(24)
        row.addWidget(self.count)
        row.addStretch()
        self.favorites_button = button("starred", "打开收藏夹", self.toggle_favorites, text=" 0",
                                       style="favorites", glyph=18, size=32)
        self.favorites_button.setCheckable(True)
        row.addWidget(self.favorites_button)
        self.folder_button = button("folder", "打开歌曲文件夹", self.open_folder, color=MUTED)
        row.addWidget(self.folder_button)
        self.refresh_button = button("reload", "重新扫描  F5", self.refresh, color=MUTED)
        row.addWidget(self.refresh_button)
        row.addSpacing(3)
        self.add_button = button("folder", "打开待处理目录、放入新歌或查看转化规则", self.inbox_menu,
                                 text=" 待处理", style="add", glyph=18, size=38, color="#ffffff")
        row.addWidget(self.add_button)
        column.addLayout(row)
        column.addSpacing(17)
        tools = QHBoxLayout()
        tools.setSpacing(6)
        self.categories = QComboBox()
        self.categories.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.categories.setMinimumContentsLength(4)
        self.categories.setFixedSize(144, 38)
        self.categories.setToolTip("选择播放器分类")
        self.categories.setContextMenuPolicy(Qt.CustomContextMenu)
        self.categories.customContextMenuRequested.connect(self.category_menu)
        self.categories.currentIndexChanged.connect(self.change_category)
        tools.addWidget(self.categories)
        self.new_button = button("new_folder", "在当前分类下新建文件夹", self.new_category, color=ACCENT)
        tools.addWidget(self.new_button)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索歌曲或歌手")
        self.search_icon = self.search.addAction(icon("search", MUTED), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setFixedHeight(38)
        self.search.textChanged.connect(self.filter_list)
        tools.addWidget(self.search, 1)
        column.addLayout(tools)
        column.addSpacing(9)
        self.pages = QStackedWidget()
        self.empty = QWidget()
        center = QVBoxLayout(self.empty)
        center.setSpacing(0)
        center.addStretch(4)
        drawing = QLabel()
        drawing.setPixmap(QPixmap(str(ASSETS / "empty.svg")))
        center.addWidget(drawing, 0, Qt.AlignHCenter)
        center.addSpacing(20)
        self.empty_heading = label("这个分类还没有歌曲", "emptyHeading")
        center.addWidget(self.empty_heading, 0, Qt.AlignHCenter)
        center.addSpacing(7)
        self.empty_hint = label("点击歌曲右侧的 ＋ 即可加入分类", "desc")
        center.addWidget(self.empty_hint, 0, Qt.AlignHCenter)
        center.addSpacing(22)
        self.empty_folder = button("back", "返回全部歌曲", lambda: self.categories.setCurrentIndex(0), text=" 全部歌曲",
                                   style="folder", size=38, glyph=17, color=ACCENT)
        center.addWidget(self.empty_folder, 0, Qt.AlignHCenter)
        center.addStretch(6)
        self.pages.addWidget(self.empty)
        self.list = QListWidget()
        self.song_actions = SongDelegate(self.list)
        self.song_actions.starClicked.connect(self.toggle_favorite)
        self.song_actions.plusClicked.connect(self.folder_menu)
        self.list.setItemDelegate(self.song_actions)
        self.list.setUniformItemSizes(True)
        self.list.setMouseTracking(True)
        self.list.installEventFilter(self)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setSelectionMode(QAbstractItemView.NoSelection)
        self.list.setCursor(Qt.PointingHandCursor)
        self.list.setAcceptDrops(False)
        self.list.itemClicked.connect(self.select_song)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.song_menu)
        self.pages.addWidget(self.list)
        self.no_match = label("没有找到匹配的歌曲", "desc")
        self.no_match.setAlignment(Qt.AlignCenter)
        self.pages.addWidget(self.no_match)
        column.addWidget(self.pages, 1)
        column.addSpacing(10)
        column.addWidget(rule())
        column.addSpacing(11)
        foot = QHBoxLayout()
        self.footer_icon = QLabel()
        self.footer_icon.setPixmap(icon("lyrics", ACCENT).pixmap(19, 19))
        foot.addWidget(self.footer_icon)
        foot.addSpacing(3)
        self.footer = Elided("footer")
        self.footer.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.footer.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        foot.addWidget(self.footer, 1)
        self.preview_button = button(None, "在屏幕底部预览歌词样式", self.preview, text="预览歌词", style="link", size=30)
        foot.addWidget(self.preview_button)
        column.addLayout(foot)
        return page

    def title_menu(self, pos):
        menu = QMenu(self)
        pin = menu.addAction("窗口置顶")
        pin.setCheckable(True)
        pin.setChecked(bool(self.windowFlags() & Qt.WindowStaysOnTopHint))
        pin.triggered.connect(self.set_pinned)
        self.lyric_actions(menu)
        menu.addAction("收起播放器", self.showMinimized)
        menu.addSeparator()
        menu.addAction("彻底退出爱听", self.close)
        menu.exec_(self.title_bar.mapToGlobal(pos))
        menu.deleteLater()

    def lyric_actions(self, menu):
        label = "隐藏桌面歌词" if self.overlay.isVisible() else "显示桌面歌词"
        menu.addAction(label + "\tCtrl+Alt+M", self.toggle_overlay)
        vertical = menu.addAction("纵向排列")
        vertical.setCheckable(True)
        vertical.setChecked(self.overlay.vertical)
        vertical.triggered.connect(self.overlay.set_vertical)
        for title, options, current, setter in (
            ("歌词字号", LYRIC_SIZES, self.overlay.size_name, self.overlay.set_size),
            ("字间距", LYRIC_SPACING, self.overlay.spacing_name, self.overlay.set_spacing),
        ):
            submenu = menu.addMenu(title)
            for name in options:
                action = submenu.addAction(name)
                action.setCheckable(True)
                action.setChecked(name == current)
                action.triggered.connect(lambda checked, key=name, change=setter: self.apply_type(change, key))
        colors = menu.addMenu("歌词颜色")
        for name in LYRIC_COLORS:
            action = colors.addAction(name)
            action.setCheckable(True)
            action.setChecked(self.overlay.color == name)
            action.triggered.connect(lambda checked, key=name: self.set_lyric_color(key))
        menu.addAction("歌词移回主屏底部", self.overlay.reset_position)

    def apply_type(self, change, key):
        change(key)
        if not self.overlay.isVisible():
            self.preview()

    def overlay_menu(self, pos):
        menu = QMenu(self.overlay)
        self.lyric_actions(menu)
        menu.addSeparator()
        menu.addAction("显示播放器" if self.isMinimized() else "收起播放器", self.toggle_visibility)
        menu.exec_(self.overlay.mapToGlobal(pos))
        menu.deleteLater()

    def set_pinned(self, value):
        geometry = self.geometry()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, value)
        if not self.isMaximized():
            self.setGeometry(geometry)
        self.show()
        self.settings.setValue("pinned", value)

    def inbox_menu(self):
        menu = QMenu(self)
        menu.addAction("打开待处理文件夹", lambda: self.open_path(self.inbox))
        menu.addAction("放入新歌…", self.choose)
        guide = self.inbox / "转化规则.md"
        if not guide.is_file():
            guide = ASSETS.parent / "docs" / "import.md"
        menu.addAction("查看转化规则", lambda: self.open_path(guide))
        menu.exec_(self.add_button.mapToGlobal(QPoint(0, self.add_button.height())))
        menu.deleteLater()

    def category_menu(self, pos):
        menu = QMenu(self)
        if self.category in self.groups.categories:
            menu.addAction("新建子分类…", self.new_category)
            menu.addAction("重命名分类…", self.edit_category)
            menu.addSeparator()
            menu.addAction("删除分类…", lambda: self.edit_category(delete=True))
        else:
            menu.addAction("新建分类…", self.new_category)
        menu.exec_(self.categories.mapToGlobal(pos))
        menu.deleteLater()

    def folder_menu(self, path, global_pos):
        if path not in self.tracks:
            return
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        favorite = menu.addAction(icon("starred" if self.groups.favorite(path) else "star", ACCENT),
                                  "取消收藏" if self.groups.favorite(path) else "加入收藏夹")
        favorite.triggered.connect(lambda: self.toggle_favorite(path))
        menu.addSeparator()
        folders = self.groups.folders(path)
        for directory in self.category_list:
            entry = menu.addAction(self.category_name(directory).replace("&", "&&"))
            entry.setCheckable(True)
            entry.setChecked(directory in folders)
            entry.setToolTip("取消勾选只移出分类，保留原文件" if directory in folders else "加入分类，保留原文件位置")
            entry.triggered.connect(lambda checked, d=directory: self.change_group(path, d, checked))
        menu.addSeparator()
        menu.addAction(icon("new_folder", ACCENT), "新建文件夹并加入…",
                       lambda: self.new_category(song=path, link=True))
        menu.exec_(global_pos)
        menu.deleteLater()

    def song_menu(self, pos):
        item = self.list.itemAt(pos)
        if not item:
            return
        path = item.data(Qt.UserRole + 1)
        menu = QMenu(self)
        song = self.tracks[path]
        menu.addAction("重命名", lambda: self.open_manager(path))
        menu.addAction("删除", lambda: self.confirm_delete(song))
        menu.addSeparator()
        menu.addAction("取消收藏" if self.groups.favorite(path) else "加入收藏夹",
                       lambda: self.toggle_favorite(path))
        origin = self.category
        if origin != FAVORITES and origin in self.groups.folders(path):
            name = self.category_name(origin).replace("&", "&&")
            menu.addAction(f"从「{name}」移入收藏夹", lambda: self.change_group(path, FAVORITES, True, remove_from=origin))
        menu.addSeparator()
        menu.addAction("打开所在文件夹", lambda: self.open_path(path.parent))
        moving = origin in self.groups.folders(path)
        move = menu.addMenu("移动到分类" if moving else "加入分类")
        for directory in self.category_list:
            action = move.addAction(self.category_name(directory).replace("&", "&&"))
            action.setEnabled(directory != origin if moving else directory not in self.groups.folders(path))
            action.triggered.connect(lambda checked, target=directory: self.relocate(path, target))
        move.addSeparator()
        move.addAction("新建文件夹并移入…" if moving else "新建文件夹并加入…",
                       lambda: self.new_category(song=path))
        menu.exec_(self.list.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def set_theme(self, key):
        if key not in THEMES:
            key = DEFAULT_THEME
        app = QApplication.instance()
        app.setProperty("playerTheme", key)
        app.setStyleSheet(theme().style((ASSETS.parent / "style.qss").read_text(encoding="utf-8")))
        self.settings.setValue("theme", key)
        for control in self.findChildren(QPushButton):
            if hasattr(control, "theme_icon"):
                set_icon(control, *control.theme_icon)
        self.footer_icon.setPixmap(icon("lyrics", ACCENT).pixmap(19, 19))
        self.search_icon.setIcon(icon("search", MUTED))
        self.cover.refresh_artwork()
        self.theme_button.setToolTip(f"配色与封面 · {theme().name}")
        for pane in (self.shell, self.sheet):
            pane.set_transparency(pane.transparency)
        if self.manager is not None:
            self.manager.refresh_theme()
        self.list.viewport().update()

    def theme_menu(self):
        menu = QMenu(self)
        for key, palette in THEMES.items():
            swatch = QPixmap(20, 20)
            swatch.fill(Qt.transparent)
            p = QPainter(swatch)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QColor(palette.accent))
            p.setBrush(QColor(palette.glow))
            p.drawEllipse(2, 2, 16, 16)
            p.end()
            item = menu.addAction(QIcon(swatch), palette.name + ("    ✓" if key == theme_key() else ""))
            item.triggered.connect(lambda checked, value=key: self.set_theme(value))
        menu.addSeparator()
        album = menu.addAction("优先显示专辑封面")
        album.setCheckable(True)
        album.setChecked(self.cover.use_album)
        album.triggered.connect(self.set_album_first)
        menu.exec_(self.theme_button.mapToGlobal(QPoint(0, self.theme_button.height())))
        menu.deleteLater()

    def set_glass(self, value):
        self.shell.set_transparency(value)
        self.sheet.set_transparency(value)
        self.settings.setValue("transparency", value)

    def glass_menu(self):
        menu = QMenu(self)
        for percent in (15, 35, 50, 65):
            action = menu.addAction(f"透明度  {percent}%")
            action.setCheckable(True)
            action.setChecked(percent == self.shell.transparency)
            action.triggered.connect(lambda checked, n=percent: self.set_glass(n))
        menu.exec_(self.glass_button.mapToGlobal(QPoint(0, self.glass_button.height())))
        menu.deleteLater()

    def eventFilter(self, obj, event):
        if obj is self.list and event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Space, Qt.Key_Left, Qt.Key_Right):
            self.keyPressEvent(event)
            return True
        return super().eventFilter(obj, event)

    def maximize(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def changeEvent(self, event):
        if event.type() == QEvent.WindowStateChange:
            full = self.isMaximized()
            set_icon(self.max_button, "restore" if full else "max")
            self.max_button.setToolTip("还原" if full else "最大化")
            self.shell.set_transparency(self.shell.transparency)
        super().changeEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and event.y() < 64:
            self.maximize()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        edges = Qt.Edges()
        if not self.isMaximized():
            if event.x() < 7:
                edges |= Qt.LeftEdge
            elif self.width() - event.x() < 7:
                edges |= Qt.RightEdge
            if event.y() < 7:
                edges |= Qt.TopEdge
            elif self.height() - event.y() < 7:
                edges |= Qt.BottomEdge
        if edges:
            self.windowHandle().startSystemResize(edges)
        elif event.y() < 64:
            self.windowHandle().startSystemMove()
