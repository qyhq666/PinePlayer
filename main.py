#!/usr/bin/python3
"""爱听 — local desktop music player."""
from pathlib import Path, PurePosixPath
import sys

from PyQt5.QtCore import (Qt, QFileSystemWatcher, QObject, QRunnable, QSettings,
                          QStandardPaths, QThreadPool, QTimer, QUrl, pyqtSignal)
from PyQt5.QtGui import QDesktopServices, QIcon, QKeySequence
from PyQt5.QtNetwork import QLocalServer, QLocalSocket
from PyQt5.QtWidgets import (QApplication, QFileDialog, QInputDialog, QListWidgetItem, QMessageBox,
                             QShortcut, QStyleFactory)

from library import (AUDIO_FILTER, INBOX_FORMATS, cover_bytes, fallback,
                     import_files, order_key, probe, scan)
from lyrics import Lyrics
from playback import MODES, Player, adjacent
from rename_ops import follow_rename, trash_song
from song_groups import FAVORITES, SongGroups
from theme import DEFAULT_THEME, theme
from widgets import (ACCENT, ASSETS, LYRIC_COLORS, MUTED, STAR_ROLE, LyricsBar,
                     artist_order, clock_text, icon, register_fonts, set_icon)
from window import Window

ROOT = Path(__file__).resolve().parent
MUSIC = Path.home() / "Music"


class Completion(QObject):
    ready = pyqtSignal(object)


class Task(QRunnable):
    def __init__(self, fn, args, done):
        super().__init__()
        self.fn, self.args = fn, args
        self.result = Completion()
        self.result.ready.connect(done)

    def run(self):
        self.result.ready.emit((self.args, self.fn(*self.args)))


class MusicWindow(Window):
    def __init__(self, folder=MUSIC, *, silent=False):
        super().__init__()
        self.folder = folder
        workspace = ROOT if folder == MUSIC else folder.parent
        self.inbox = workspace / "待处理"
        self.inbox.mkdir(exist_ok=True)
        self.scan_dirs = []
        self.folder.mkdir(exist_ok=True)
        self.settings = QSettings(str(workspace / ".preferences.ini"), QSettings.IniFormat)
        selected = self.settings.value("category", "", type=str)
        self.groups = SongGroups(self.folder, workspace)
        self.last_folder = PurePosixPath(selected) if selected else None
        self.category = FAVORITES if self.settings.value("favoritesView", False, type=bool) else self.last_folder
        if self.settings.value("pinned", False, type=bool):
            self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.set_theme(self.settings.value("theme", DEFAULT_THEME, type=str))
        self.cover.use_album = self.settings.value("albumFirst", self.cover.box.isNull(), type=bool)
        self.set_glass(max(15, min(65, self.settings.value("transparency", 35, type=int))))
        self.player = Player(silent=silent)
        self.overlay = LyricsBar(self.settings)
        self.overlay.clicked.connect(self.click_lyric)
        self.overlay.setContextMenuPolicy(Qt.CustomContextMenu)
        self.overlay.customContextMenuRequested.connect(self.overlay_menu)
        self.idle_lyrics = False
        color = self.settings.value("lyricColor", "琥珀金", type=str)
        if color in LYRIC_COLORS:
            self.overlay.color = color
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(3)
        self.tracks = {}
        self.items = {}
        self.info = {}
        self.pending = set()
        self.current = None
        self.loaded = self.playing = self.importing = False
        self.lyrics = Lyrics()
        self.position = 0
        self.current_art = None
        self.message = ""
        self.notice_timer = self.single_timer(self.clear_message)
        self.preview_timer = self.single_timer(self.show_line)
        self.rescan_timer = self.single_timer(lambda: self.refresh(automatic=True))
        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(self.schedule_scan)
        self.watcher.fileChanged.connect(self.schedule_scan)
        self.lyrics_switch.setChecked(self.settings.value("desktopLyrics", True, type=bool))
        self.lyrics_switch.toggled.connect(self.toggle_lyrics)
        self.mode = self.settings.value("mode", 0, type=int) % len(MODES)
        self.show_mode()
        self.volume.slider.valueChanged.connect(self.set_volume)
        self.volume.slider.setValue(self.settings.value("volume", 65, type=int))
        self.set_volume(self.volume.slider.value())
        self.seek.committed.connect(self.jump)
        self.seek.sliderMoved.connect(lambda ms: self.elapsed.setText(clock_text(ms)))
        self.list.itemActivated.connect(self.activate_item)
        self.search.returnPressed.connect(self.play_first_match)
        for key, action in [
            ("Ctrl+Left", lambda: self.skip(-1)), ("Ctrl+Right", lambda: self.skip(1)),
            ("Ctrl+O", self.choose), ("F5", self.refresh_section),
            ("Ctrl+F", self.focus_search), ("Ctrl+L", self.toggle_overlay),
            (Qt.Key_MediaPlay, self.toggle_play), (Qt.Key_MediaPause, self.toggle_play),
            (Qt.Key_MediaNext, lambda: self.skip(1)), (Qt.Key_MediaPrevious, lambda: self.skip(-1))
        ]:
            QShortcut(QKeySequence(key), self, activated=action)
        self.timer = QTimer(self)
        self.timer.setInterval(90)
        self.timer.timeout.connect(self.tick)
        self.refresh()
        if self.groups.error:
            self.notice(self.groups.error, 10000)
        self.setFocus()

    def focus_search(self):
        entry = self.manager.search if self.sections.currentIndex() else self.search
        entry.setFocus()
        entry.selectAll()

    def refresh_section(self):
        self.refresh()
        if self.sections.currentIndex():
            self.manager.refresh()

    def toggle_manager(self):
        if self.sections.currentIndex():
            self.sections.setCurrentWidget(self.listening)
            set_icon(self.manager_button, "edit", ACCENT)
            self.manager_button.setText(" 曲库管理")
            self.manager_button.setToolTip("搜索 Music 曲库，同步改名歌曲和歌词")
            self.setFocus()
        else:
            self.open_manager()

    def open_manager(self, path=None):
        from rename_manager import RenameManager
        if self.manager is None:
            self.manager = RenameManager(self.folder, selected=path or self.current,
                                         parent=self.sections, groups=self.groups)
            self.manager.row_actions.starClicked.connect(self.toggle_favorite)
            self.manager.row_actions.plusClicked.connect(self.folder_menu)
            self.manager.renamed.connect(self.manager_renamed)
            self.manager.deleteRequested.connect(self.confirm_delete)
            self.sections.addWidget(self.manager)
        else:
            if path:
                self.manager.search.clear()
                self.manager.unknown.setChecked(False)
                self.manager.only_lrc.setChecked(False)
            self.manager.refresh(selected=path or self.current)
        self.sections.setCurrentWidget(self.manager)
        set_icon(self.manager_button, "back", ACCENT)
        self.manager_button.setText(" 返回播放")
        self.manager_button.setToolTip("返回播放器  Esc")
        if path:
            self.manager.edit_title()
        else:
            self.focus_search()

    def confirm_delete(self, song):
        if self.tracks.get(song.path) != song:
            QMessageBox.warning(self, "请刷新曲库", "文件已更改，请刷新后再操作。")
            return
        prompt = QMessageBox(self)
        prompt.setIcon(QMessageBox.Warning)
        prompt.setWindowTitle("删除歌曲")
        prompt.setTextFormat(Qt.PlainText)
        prompt.setText("将歌曲和同名歌词一起移到回收站？" if song.lrc else "将这首歌移到回收站？")
        names = [str(song.path.relative_to(self.folder))]
        if song.lrc:
            names.append(song.lrc.name)
        names.append("删除后将从全部歌曲、收藏夹和所有分类中同步移除。")
        prompt.setInformativeText("\n".join(names))
        remove = prompt.addButton("移到回收站", QMessageBox.DestructiveRole)
        cancel = prompt.addButton("取消", QMessageBox.RejectRole)
        prompt.setDefaultButton(cancel)
        prompt.setEscapeButton(cancel)
        prompt.exec_()
        accepted = prompt.clickedButton() is remove
        prompt.deleteLater()
        if not accepted:
            return
        try:
            trash_song(self.folder, song)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "未删除", str(exc))
            return
        self.refresh_section()
        text = "歌曲和歌词已移到回收站" if song.lrc else "歌曲已移到回收站"
        if self.sections.currentIndex():
            self.manager.message(text)
        self.notice(text)

    def manager_renamed(self, old, new):
        if self.current == old:
            self.current = new
            self.settings.setValue("last", str(new.relative_to(self.folder)))
        self.refresh()
        if self.current == new and new in self.items:
            self.list.scrollToItem(self.items[new])

    def single_timer(self, slot):
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(slot)
        return timer

    def schedule_scan(self):
        if self.player.handle and not self.importing:
            self.rescan_timer.start(400)

    def refresh(self, *, automatic=False):
        if not self.player.handle or self.importing:
            return
        self.rescan_timer.stop()
        self.folder.mkdir(exist_ok=True)
        songs, directories = scan(self.folder)
        directories.sort(key=order_key)
        if (automatic and directories == self.scan_dirs and len(songs) == len(self.tracks)
                and all(self.tracks.get(song.path) == song for song in songs)):
            return
        old_track = self.tracks.get(self.current)
        songs.sort(key=lambda song: artist_order(self.details(song.path)))
        self.tracks = {s.path: s for s in songs}
        if old_track and self.current not in self.tracks:
            renamed = follow_rename(self.folder, self.current, self.tracks, old_track.modified)
            if renamed in self.tracks:
                self.current = renamed
                self.settings.setValue("last", str(renamed.relative_to(self.folder)))
        self.scan_dirs = directories
        try:
            self.groups.reconcile(self.tracks)
        except OSError as exc:
            self.notice(f"无法保存分类记录，{exc}", 6000)
        self.reload_categories()
        desired = {str(d) for d in directories}
        desired.update(str(s.lrc) for s in songs if s.lrc)
        watched = set(self.watcher.directories() + self.watcher.files())
        if watched - desired:
            self.watcher.removePaths(list(watched - desired))
        if desired - watched:
            self.watcher.addPaths(list(desired - watched))
        self.info = {path: info for path, info in self.info.items()
                     if path in self.tracks and self.tracks[path].modified == info[0]}
        previous = self.current
        if previous not in self.tracks:
            if previous:
                self.stop()
            last = self.folder / self.settings.value("last", "", type=str)
            last = follow_rename(self.folder, last, self.tracks)
            view = self.category_paths()
            self.current = last if last in view else next(iter(view), None)
        self.count.setText(f"{len(songs)} 首")
        self.folder_button.setVisible(bool(songs))
        self.search.setEnabled(bool(songs))
        if not songs:
            self.search.clear()
        scroll = self.list.verticalScrollBar().value()
        self.list.clear()
        self.items.clear()
        for song in songs:
            path = song.path
            item = QListWidgetItem()
            item.setData(Qt.UserRole + 1, path)
            item.setToolTip(str(path.relative_to(self.folder)) + "\n右键可重命名、移动或删除歌曲")
            self.items[path] = item
            self.update_row(path)
            self.list.addItem(item)
            key = (path, song.modified)
            if path not in self.info and key not in self.pending:
                self.pending.add(key)
                self.pool.start(Task(self.read_meta, key, self.got_info), int(path == self.current))
        self.filter_list()
        self.list.verticalScrollBar().setValue(scroll)
        if previous != self.current and self.current:
            self.list.scrollToItem(self.items[self.current])
        self.show_song()

    @staticmethod
    def read_meta(path, modified):
        return probe(path)

    def got_info(self, result):
        if not self.player.handle:
            return
        (path, modified), info = result
        self.pending.discard((path, modified))
        if path not in self.tracks or self.tracks[path].modified != modified:
            return
        self.info[path] = (modified, info)
        self.update_row(path)
        if not self.pending:
            # A tag can disagree with its filename. Rebuild at most once after loading.
            ordered = sorted(self.tracks, key=lambda p: artist_order(self.details(p)))
            if ordered != list(self.tracks):
                active = self.items.get(self.current)
                in_view = bool(active and self.list.visualItemRect(active).intersects(self.list.viewport().rect()))
                self.refresh()
                if in_view and self.current in self.items:
                    self.list.scrollToItem(self.items[self.current])
                return
            if self.search.text().strip():
                self.filter_list()
        if path == self.current:
            self.show_song()

    def details(self, path):
        return self.info[path][1] if path in self.info else fallback(path)

    def update_row(self, path):
        if path in self.items and path in self.tracks:
            info = self.details(path)
            has_lyrics = bool(self.tracks[path].lrc or info.embedded)
            self.items[path].setData(Qt.UserRole, (info, has_lyrics, path == self.current, self.playing))
            self.items[path].setData(STAR_ROLE, self.groups.favorite(path))

    @staticmethod
    def category_name(category):
        if category == FAVORITES:
            return "收藏夹"
        return str(category) if category else "全部歌曲"

    def reload_categories(self):
        self.category_list = sorted(self.groups.categories, key=order_key)
        if self.last_folder not in self.groups.categories:
            self.last_folder = None
        if self.category != FAVORITES and self.category not in self.groups.categories:
            self.category = None
        self.categories.blockSignals(True)
        self.categories.clear()
        self.categories.addItem("全部歌曲", None)
        self.categories.addItem(icon("starred"), "收藏夹", FAVORITES)
        for category in self.category_list:
            self.categories.addItem(str(category), category)
            self.categories.setItemData(self.categories.count() - 1, str(category), Qt.ToolTipRole)
        self.categories.setCurrentIndex(self.category_index(self.category))
        self.categories.blockSignals(False)
        self.update_category_controls()

    def category_index(self, category):
        return next((i for i in range(self.categories.count())
                     if self.categories.itemData(i) == category), 0)

    def category_paths(self):
        return [p for p in self.tracks if self.groups.contains(p, self.category)]

    def update_category_controls(self):
        starred = self.category == FAVORITES
        custom = self.category in self.groups.categories
        self.categories.setToolTip(f"{self.category} · 右键管理分类" if custom else "选择播放器分类")
        self.favorites_button.setChecked(starred)
        self.favorites_button.setText(f" {self.groups.count}")
        tip = "返回上次分类" if starred else f"打开收藏夹 · {self.groups.count} 首"
        self.favorites_button.setToolTip(tip)
        self.favorites_button.setAccessibleName(tip)
        self.new_button.setToolTip("新建子分类，仅在播放器中显示" if custom else "新建分类，仅在播放器中显示")
        self.folder_button.setToolTip("打开 Music 文件夹")

    def toggle_favorites(self):
        target = self.last_folder if self.category == FAVORITES else FAVORITES
        self.categories.setCurrentIndex(self.category_index(target))

    def toggle_favorite(self, path):
        self.change_group(path, FAVORITES, not self.groups.favorite(path))

    def change_group(self, path, category, enabled, *, remove_from=None):
        if path not in self.tracks:
            return
        try:
            self.groups.change(self.tracks[path], category, enabled, remove_from=remove_from)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "无法更新分类", str(exc))
            return
        self.update_row(path)
        self.update_category_controls()
        if self.category in (category, remove_from) and self.category is not None:
            self.filter_list()
            self.sync_selection()
        name = self.category_name(category)
        if remove_from is not None:
            message = f"已从「{remove_from}」移入「{name}」"
        else:
            message = f"已加入「{name}」" if enabled else f"已从「{name}」移除，原文件已保留"
        if self.manager is not None:
            self.manager.update_group(path)
            if self.sections.currentIndex():
                self.manager.message(message)
        self.notice(message, 1900)

    def change_category(self):
        self.category = self.categories.currentData()
        self.settings.setValue("favoritesView", self.category == FAVORITES)
        if self.category != FAVORITES:
            self.last_folder = self.category
            chosen = str(self.category) if self.category else ""
            self.settings.setValue("category", chosen)
        self.update_category_controls()
        self.search.clear()
        self.filter_list()
        self.list.scrollToTop()
        self.sync_selection()

    def sync_selection(self):
        paths = self.category_paths()
        if not self.loaded and self.current not in paths:
            old = self.current
            self.current = next(iter(paths), None)
            self.position = 0
            self.update_row(old)
            self.update_row(self.current)
            self.show_song()

    def new_category(self, checked=False, *, song=None, link=False):
        parent = self.category if self.category in self.groups.categories else None
        label = f"在「{parent}」下新建子分类" if parent else "新建分类"
        name, ok = QInputDialog.getText(self, "新建分类", label + "（仅在播放器中显示）")
        if not ok:
            return
        try:
            folder = self.groups.create(parent, name)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "无法新建分类", str(exc))
            return
        self.reload_categories()
        if song is None:
            self.categories.setCurrentIndex(self.category_index(folder))
        elif link:
            self.change_group(song, folder, True)
        else:
            self.relocate(song, folder)

    def edit_category(self, *, delete=False):
        old = self.category
        if old not in self.groups.categories:
            return
        if delete:
            reply = QMessageBox.question(self, "删除分类", f"删除「{old}」及其子分类？\n歌曲、歌词、收藏和其他分类都会保留。",
                                         QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if reply != QMessageBox.Yes:
                return
            name = None
        else:
            name, ok = QInputDialog.getText(self, "重命名分类", "分类名称", text=old.name)
            if not ok:
                return
        try:
            self.category = self.groups.edit_category(old, name)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "无法修改分类", str(exc))
            return
        self.reload_categories()
        self.change_category()
        self.notice("已删除分类，歌曲和歌词已保留" if delete else "已更新分类名称")

    def relocate(self, path, target):
        origin = self.category if self.category in self.groups.folders(path) else None
        self.change_group(path, target, True, remove_from=origin)

    def filter_list(self):
        search = self.search.text().strip().casefold()
        count = 0
        shown = 0
        for path, item in self.items.items():
            info = self.details(path)
            member = self.groups.contains(path, self.category)
            count += member
            visible = member and search in f"{info.title} {info.artist} {path.stem}".casefold()
            item.setHidden(not visible)
            shown += visible
            if visible:
                item.setData(Qt.UserRole + 2, shown)
        self.count.setText(f"{shown} 首")
        if not count:
            starred = self.category == FAVORITES
            self.empty_heading.setText("收藏夹还是空的" if starred else "这个分类还没有歌曲" if self.category else "曲库还是空的")
            self.empty_hint.setText("点亮歌曲右侧的星星，就能在这里播放" if starred else
                                    "点歌曲右侧的 ＋ 加入这个分类" if self.category else "把整理好的歌曲放进 Music 文件夹")
            self.empty_folder.setVisible(self.category is not None)
        self.pages.setCurrentWidget(self.empty if not count else (self.list if shown else self.no_match))

    def show_song(self):
        if self.current:
            song = self.tracks[self.current]
            info = self.details(self.current)
            self.title.setFullText(info.title)
            self.artist.setFullText(info.artist or self.current.suffix[1:].upper() + "  ·  本地音乐")
            self.lyrics = Lyrics.read(song.lrc, info.embedded)
            self.update_cover(info, song.modified)
            duration = (self.player.duration if self.loaded else 0) or info.duration
        else:
            self.title.setFullText("等待播放")
            self.artist.setFullText("从本地曲库中选择歌曲")
            self.lyrics = Lyrics()
            self.current_art = None
            self.cover.display()
            duration = 0
        self.overlay.set_track_text(self.lyrics.lines)
        self.set_duration(duration)
        self.elapsed.setText(clock_text(self.position))
        self.seek.setValue(self.position)
        self.play_button.setEnabled(bool(self.current))
        self.prev_button.setEnabled(bool(self.current))
        self.next_button.setEnabled(bool(self.current))
        self.show_line()

    def set_album_first(self, enabled):
        self.cover.use_album = enabled
        self.settings.setValue("albumFirst", enabled)
        if self.current:
            self.update_cover(self.details(self.current), self.tracks[self.current].modified)

    def update_cover(self, info, modified):
        index = info.cover_index if self.cover.use_album else None
        key = (self.current, index, modified)
        if key != self.current_art:
            self.current_art = key
            self.cover.display()
            if index is not None:
                self.pool.start(Task(cover_bytes, key[:2], self.got_art), 2)

    def got_art(self, result):
        key, data = result
        if self.current_art and key == self.current_art[:2]:
            self.cover.display(data)

    def set_duration(self, duration):
        self.seek.setMaximum(duration)
        self.seek.setEnabled(bool(duration))
        self.length.setText(clock_text(duration))

    def select_song(self, item):
        path = item.data(Qt.UserRole + 1)
        if self.current == path and self.loaded:
            self.toggle_play()
        else:
            self.start(path)

    def activate_item(self, item):
        if not self.playing or self.current != item.data(Qt.UserRole + 1):
            self.select_song(item)

    def play_first_match(self):
        for path, item in self.items.items():
            if not item.isHidden():
                self.start(path)
                break

    def start(self, path, position=0):
        if path not in self.tracks:
            return
        previous, self.current = self.current, path
        self.preview_timer.stop()
        self.position = position
        self.idle_lyrics = False
        self.loaded = self.player.start(path)
        self.settings.setValue("last", str(path.relative_to(self.folder)))
        self.set_playing(self.loaded)
        self.update_row(previous)
        self.list.scrollToItem(self.items[path])
        self.show_song()
        if not self.loaded:
            self.failed()
            return
        self._pending_seek = position
        self._opening = True
        self.timer.start()

    def set_playing(self, value):
        self.playing = value
        self.timer.setInterval(90 if value else 400)
        set_icon(self.play_button, "pause" if value else "play", "#ffffff")
        self.play_button.setToolTip("暂停  空格" if value else "播放  空格")
        self.play_button.setAccessibleName("暂停" if value else "播放")
        self.update_row(self.current)

    def toggle_play(self):
        if not self.current:
            return
        if not self.loaded:
            self.start(self.current, self.position)
        else:
            self.player.pause(self.playing)
            self.set_playing(not self.playing)
            self.show_line()

    def skip(self, direction, ended=False):
        paths = self.category_paths()
        if not paths:
            if ended:
                self.stop()
            self.notice("当前分类还没有歌曲")
            return
        self.start(adjacent(paths, self.current, self.mode, direction, ended))

    def stop(self):
        self.timer.stop()
        self.player.stop()
        self.loaded = False
        self.position = 0
        self.set_playing(False)
        self.seek.setValue(0)
        self.elapsed.setText("0:00")
        self.show_line()

    def failed(self):
        self.stop()
        self.notice("无法播放此文件，请检查文件是否完整。", 6000)

    def tick(self):
        state = self.player.state
        if state == Player.ERROR:
            self.failed()
            return
        if state == Player.ENDED:
            self.skip(1, ended=True)
            return
        if state not in (Player.PLAYING, Player.PAUSED):
            return
        if self._opening:
            self._opening = False
            self.player.volume(self.volume.slider.value())
            if not self.playing:
                self.player.pause(True)
        duration = self.player.duration
        if duration and duration != self.seek.maximum():
            self.set_duration(duration)
        if self._pending_seek:
            self.player.seek(self._pending_seek)
            self._pending_seek = 0
            return
        if not self.seek.isSliderDown():
            self.position = self.player.position
            self.seek.setValue(self.position)
            self.elapsed.setText(clock_text(self.position))
            self.show_line()

    def jump(self, ms):
        if self.current:
            self.position = ms
            self.elapsed.setText(clock_text(ms))
            if self.loaded:
                if self._opening:
                    self._pending_seek = ms
                else:
                    self.player.seek(ms)
            self.show_line()

    def cycle_mode(self):
        self.mode = (self.mode + 1) % len(MODES)
        self.settings.setValue("mode", self.mode)
        self.show_mode()
        self.notice(MODES[self.mode], 1800)

    def show_mode(self):
        set_icon(self.mode_button, ("repeat", "one", "shuffle")[self.mode], ACCENT)
        self.mode_button.setToolTip(MODES[self.mode] + " · 点击切换播放模式")
        self.mode_button.setAccessibleName(MODES[self.mode])

    def set_volume(self, value):
        self.player.volume(value)
        self.settings.setValue("volume", value)
        set_icon(self.volume_button, "volume" if value else "mute", MUTED)
        self.volume_button.setToolTip(f"音量 {value}%")

    def set_lyric_color(self, name):
        self.overlay.color = name
        self.settings.setValue("lyricColor", name)
        self.overlay.update()
        if not self.overlay.isVisible():
            self.preview()

    def click_lyric(self):
        self.preview_timer.stop()
        if self.current:
            self.toggle_play()
        else:
            self.show_line()

    def toggle_overlay(self):
        visible = not self.overlay.isVisible()
        if self.lyrics_switch.isChecked() == visible:
            self.toggle_lyrics(visible)
        else:
            self.lyrics_switch.setChecked(visible)

    def toggle_lyrics(self, enabled):
        self.settings.setValue("desktopLyrics", enabled)
        self.settings.sync()
        self.preview_timer.stop()
        self.idle_lyrics = enabled and not self.loaded
        self.show_line()

    def preview(self):
        self.preview_timer.start(3000)
        self.overlay.display(self.lyrics.at(self.position) or
                             (self.details(self.current).title if self.current else "爱听  ·  Music"))

    def show_line(self):
        line = self.lyrics.at(self.position)
        if not self.preview_timer.isActive():
            desktop = line
            if self.current and not line:
                desktop = self.details(self.current).title
            if self.idle_lyrics and not desktop:
                desktop = "爱听"
            self.overlay.display(desktop if self.lyrics_switch.isChecked() and (self.loaded or self.idle_lyrics) else "")
        if self.message:
            text = self.message
        elif line:
            text = line.replace("\n", "  /  ")
        elif self.lyrics.times:
            if self.position < self.lyrics.times[0]:
                text = f"首句歌词将在 {clock_text(self.lyrics.times[0])} 显示"
            else:
                text = "已载入同步歌词" if not self.loaded else "等待下一句歌词"
        elif self.current in self.tracks and self.tracks[self.current].lrc:
            text = "未读到时间标签，请检查 .lrc 文件"
        else:
            text = "无同步歌词，桌面显示歌名" if self.current else "曲库只播放 Music 文件夹中的歌曲"
        if text != getattr(self.footer, "_full", ""):
            self.footer.setFullText(text)

    def notice(self, message, timeout=3400):
        self.message = message
        self.notice_timer.start(timeout)
        self.show_line()

    def clear_message(self):
        self.message = ""
        self.show_line()

    def choose(self):
        if self.importing:
            return
        paths, _ = QFileDialog.getOpenFileNames(self, "复制到待处理文件夹", str(Path.home()),
                                                f"音乐、视频和歌词 ({AUDIO_FILTER} *.mp4 *.mkv *.webm *.mov *.m4v *.MP4 *.MKV *.MOV)")
        if paths:
            self.add_files([Path(p) for p in paths])

    def add_files(self, files):
        if self.importing:
            return
        self.importing = True
        self.add_button.setDisabled(True)
        self.add_button.setText(" 复制中…")
        self.pool.start(Task(import_files, (files, self.inbox), self.imported), 3)

    def imported(self, result):
        _, (copied, issues) = result
        self.importing = False
        self.add_button.setText(" 添加歌曲")
        self.add_button.setEnabled(True)
        self.search.clear()
        self.refresh()
        if issues:
            QMessageBox.information(self, "添加本地文件", f"已放入待处理目录 {copied} 个文件，跳过 {len(issues)} 个。\n\n"
                                    + "\n".join(issues[:6]))
        else:
            self.notice(f"已放入待处理目录 {copied} 个文件" if copied else "文件已在待处理目录中")

    def open_folder(self):
        self.open_path(self.folder)

    def open_path(self, path):
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self.notice(f"无法打开 {path}")

    @staticmethod
    def dropped(event):
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        return [p for p in paths if p.is_file() and p.suffix.lower() in INBOX_FORMATS]

    def dragEnterEvent(self, event):
        if not self.importing and self.dropped(event):
            event.setDropAction(Qt.CopyAction)
            event.accept()

    def dropEvent(self, event):
        files = self.dropped(event)
        if files and not self.importing:
            event.setDropAction(Qt.CopyAction)
            event.accept()
            self.add_files(files)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.sections.currentIndex():
            self.toggle_manager()
        elif event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self.toggle_play()
        elif event.key() == Qt.Key_Escape and self.search.hasFocus():
            self.search.clear()
            self.search.clearFocus()
        elif event.key() in (Qt.Key_Left, Qt.Key_Right) and self.seek.isEnabled():
            self.seek.setValue(self.position + (5000 if event.key() == Qt.Key_Right else -5000))
            self.jump(self.seek.value())
        else:
            super().keyPressEvent(event)

    def bring_forward(self):
        if self.isMinimized():
            self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def toggle_visibility(self):
        if self.isMinimized() or not self.isVisible():
            self.bring_forward()
        else:
            self.showMinimized()

    def closeEvent(self, event):
        self.watcher.blockSignals(True)
        self.timer.stop()
        self.preview_timer.stop()
        self.rescan_timer.stop()
        self.notice_timer.stop()
        self.overlay.close()
        self.settings.setValue("geometry", self.saveGeometry())
        self.pool.clear()
        self.player.close()
        self.settings.sync()
        super().closeEvent(event)


def configure(app):
    register_fonts()
    app.setApplicationName("PinePlayer")
    app.setApplicationDisplayName("爱听")
    app.setDesktopFileName("pineplayer")
    app.setWindowIcon(QIcon(str(ASSETS / "icon.svg")))
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setStyleSheet(theme().style((ROOT / "style.qss").read_text(encoding="utf-8")))


def main(first_song=None, *, start_ms=0, minimized=False, geometry=None):
    app = QApplication(["PinePlayer"])
    address = QStandardPaths.writableLocation(QStandardPaths.RuntimeLocation) + "/pineplayer.sock"
    client = QLocalSocket()
    client.connectToServer(address)
    if client.waitForConnected(300):
        client.write(b"show")
        client.flush()
        if client.bytesToWrite():
            client.waitForBytesWritten(500)
        client.disconnectFromServer()
        return 0
    server = QLocalServer()
    if not server.listen(address):
        QLocalServer.removeServer(address)
        if not server.listen(address):
            raise RuntimeError(server.errorString())
    configure(app)
    window = MusicWindow()
    if window.settings.contains("geometry"):
        window.restoreGeometry(window.settings.value("geometry"))

    def activate():
        client = server.nextPendingConnection()
        if not client:
            return
        if not client.bytesAvailable():
            client.waitForReadyRead(200)
        command = bytes(client.readAll())
        client.deleteLater()
        if command == b"lyrics":
            window.toggle_overlay()
        elif command == b"show":
            window.bring_forward()

    server.newConnection.connect(activate)
    if geometry:
        window.setGeometry(*geometry)
    if minimized:
        window.showMinimized()
    else:
        window.show()
    if first_song in window.tracks:
        QTimer.singleShot(0, lambda: window.start(first_song, start_ms))
    status = app.exec_()
    server.close()
    return status


if __name__ == "__main__":
    sys.exit(main())
