import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QInputDialog, QMessageBox
from main import MusicWindow, configure
from song_groups import SongGroups, FAVORITES, INDEX
from widgets import RowActions, STAR_ROLE


class GroupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["GroupTest"])
        cls.app.setQuitOnLastWindowClosed(False)
        configure(cls.app)

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "Music"
        self.root.mkdir()
        self.path = self.root / "白云 - 甲.mp3"
        self.lrc = self.path.with_suffix(".lrc")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "anullsrc", "-t", "9", "-metadata", "title=白云",
                        "-metadata", "artist=甲", str(self.path)], check=True)
        self.lrc.write_text("[00:00.10]测试\n")
        self.open()
        self.a = self.w.groups.create(None, "晨光")
        self.b = self.w.groups.create(None, "学习")
        self.w.reload_categories()
        self.w.change_group(self.path, self.a, True)

    def open(self):
        self.w = MusicWindow(self.root, silent=True)
        self.w.show()
        self.w.pool.waitForDone()
        QTest.qWait(50)

    def close(self):
        self.w.close()
        self.w.pool.waitForDone()
        self.app.processEvents()

    def tearDown(self):
        self.close()

    def choose(self, title):
        def click():
            menu = self.app.activePopupWidget()
            if menu:
                for action in menu.actions():
                    if action.text() == title:
                        QTest.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(action).center())
                        return
                menu.close()
        QTimer.singleShot(35, click)

    def click(self, button, manager=False):
        if manager:
            view = self.w.manager.table
            rect = view.visualItemRect(view.item(0, 3))
        else:
            view = self.w.list
            rect = view.visualItemRect(self.w.items[self.path])
        QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=RowActions.buttons(rect)[button].center())

    def test_memberships_and_clicks(self):
        w = self.w
        self.click(0)
        self.assertTrue(w.items[self.path].data(STAR_ROLE))
        self.assertEqual(w.groups.count, 1)
        self.choose("学习")
        self.click(1)
        self.assertEqual(w.groups.folders(self.path), {self.a, self.b})
        self.assertFalse(w.loaded)
        self.assertEqual(list(self.root.rglob("*.mp3")), [self.path])
        self.assertEqual(list(self.root.rglob("*.lrc")), [self.lrc])
        w.categories.setCurrentIndex(w.category_index(self.b))
        self.assertEqual(w.category_paths(), [self.path])
        w.favorites_button.click()
        self.assertEqual(w.category, FAVORITES)
        self.assertEqual(w.category_paths(), [self.path])
        self.close()
        self.open()
        w = self.w
        self.assertEqual(w.category, FAVORITES)
        self.assertEqual(w.category_paths(), [self.path])
        self.click(0)
        self.assertEqual(w.category_paths(), [])
        self.assertEqual(w.current, None)
        self.assertIs(w.pages.currentWidget(), w.empty)
        w.favorites_button.click()
        self.assertEqual(w.category, self.b)
        self.choose("学习")
        self.click(1)
        self.assertEqual(w.category_paths(), [])
        self.assertEqual(w.groups.folders(self.path), {self.a})
        self.assertEqual(SongGroups(self.root).folders(self.path), {self.a})
        self.assertTrue(self.path.exists() and self.lrc.exists())

    def test_move_to_favorites_and_new_folder(self):
        w = self.w
        w.categories.setCurrentIndex(w.category_index(self.a))
        with patch.object(QInputDialog, "getText", return_value=("旅行", True)):
            self.choose("新建文件夹并加入…")
            self.click(1)
        self.assertEqual(w.groups.folders(self.path), {self.a, self.a / "旅行"})
        self.choose("从「晨光」移入收藏夹")
        w.song_menu(w.list.visualItemRect(w.items[self.path]).center())
        self.assertEqual(w.groups.folders(self.path), {self.a / "旅行"})
        self.assertEqual(w.category_paths(), [])
        w.favorites_button.click()
        self.assertEqual(w.category_paths(), [self.path])
        self.assertTrue(self.path.exists() and self.lrc.exists())

    def test_manager_and_playback_survive_rename_and_move(self):
        w = self.w
        w.start(self.path)
        QTest.qWait(350)
        w.open_manager()
        m = w.manager
        QTest.qWait(40)
        self.click(0, True)
        self.assertTrue(w.items[self.path].data(STAR_ROLE))
        self.assertTrue(m.table.item(0, 3).data(STAR_ROLE))
        self.choose("学习")
        self.click(1, True)
        m.search.setText("学习 收藏夹")
        self.assertEqual(len(m.visible), 1)
        m.title.setText("晴天")
        m.save_button.click()
        renamed = self.root / "晴天 - 甲.mp3"
        self.assertTrue(w.groups.favorite(renamed))
        self.assertEqual(w.groups.folders(renamed), {self.a, self.b})
        w.toggle_manager()
        w.categories.setCurrentIndex(w.category_index(self.a))
        travel = w.groups.create(None, "旅行")
        w.reload_categories()
        w.relocate(renamed, travel)
        self.assertFalse(w.category_paths())
        dest = renamed
        self.assertEqual(w.current, dest)
        self.assertTrue(w.loaded and w.playing)
        self.assertTrue(dest.with_suffix(".lrc").exists())
        saved = SongGroups(self.root)
        self.assertTrue(saved.favorite(dest))
        self.assertEqual(saved.folders(dest), {travel, self.b})
        self.assertEqual(set(self.root.iterdir()), {dest, dest.with_suffix(".lrc"), self.root / ".爱听改名记录.json"})
        self.assertEqual(len(saved.entries), 1)

    def test_trash_from_favorites_clears_all_views(self):
        w = self.w
        w.change_group(self.path, self.b, True)
        w.toggle_favorite(self.path)
        w.favorites_button.click()
        song = w.tracks[self.path]
        def discard(cmd, **kwargs):
            self.assertEqual(cmd[0:3], ["gio", "trash", "--"])
            self.assertEqual(set(map(Path, cmd[3:])), {self.path, self.lrc})
            for path in cmd[3:]:
                Path(path).unlink()
            return subprocess.CompletedProcess(cmd, 0)
        def answer():
            box = self.app.activeModalWidget()
            next(b for b in box.buttons() if box.buttonRole(b) == QMessageBox.DestructiveRole).click()
        with patch("subprocess.run", side_effect=discard):
            QTimer.singleShot(30, answer)
            w.confirm_delete(song)
        self.assertFalse(w.tracks or w.items or w.groups.entries)
        self.assertFalse(self.path.exists() or self.lrc.exists())
        self.assertFalse(SongGroups(self.root).entries)
        for directory in (self.a, self.b, None):
            w.categories.setCurrentIndex(w.category_index(directory))
            self.assertEqual(w.category_paths(), [])

    def test_failed_save_and_external_rename(self):
        w = self.w
        w.toggle_favorite(self.path)
        with patch("song_groups.os.replace", side_effect=OSError("no space")):
            with self.assertRaises(OSError):
                w.groups.change(w.tracks[self.path], self.b, True)
        self.assertEqual(w.groups.folders(self.path), {self.a})
        self.assertFalse(list(self.root.parent.glob(".groups-*")))
        new = self.root / "外部改名.mp3"
        self.path.rename(new)
        self.lrc.rename(new.with_suffix(".lrc"))
        w.refresh()
        self.assertTrue(SongGroups(self.root).favorite(new))
        new.unlink()
        w.refresh()
        self.assertFalse(SongGroups(self.root).entries)
        (self.root.parent / INDEX).write_text("broken")
        groups = SongGroups(self.root)
        self.assertTrue(groups.error)
        self.assertEqual((self.root.parent / INDEX).read_text(), "broken")

    def test_virtual_folders_survive_empty_and_nested_edits(self):
        w = self.w
        before = {p: (p.stat().st_ino, p.stat().st_mtime_ns) for p in self.root.iterdir()}
        with patch.object(QInputDialog, "getText", return_value=("周末", True)):
            w.new_button.click()
        weekend = w.category
        self.assertEqual(str(weekend), "周末")
        self.assertEqual(w.category_paths(), [])
        with patch.object(QInputDialog, "getText", return_value=("傍晚", True)):
            w.new_button.click()
        self.assertEqual(w.category, weekend / "傍晚")
        w.refresh()
        self.close()
        self.open()
        w = self.w
        self.assertEqual(w.category, weekend / "傍晚")
        w.change_group(self.path, w.category, True)
        w.toggle_favorite(self.path)
        w.categories.setCurrentIndex(w.category_index(weekend))
        with patch.object(QInputDialog, "getText", return_value=("休息", True)):
            w.edit_category()
        self.assertEqual(str(w.category), "休息")
        self.assertTrue(w.groups.contains(self.path, w.category / "傍晚"))
        with patch.object(w, "open_path") as opened:
            w.open_folder()
            opened.assert_called_once_with(self.root)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            w.edit_category(delete=True)
        self.assertEqual(str(w.category), "休息")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            w.edit_category(delete=True)
        self.assertIsNone(w.category)
        self.assertEqual(w.category_paths(), [self.path])
        groups = SongGroups(self.root)
        self.assertEqual(groups.categories, {self.a, self.b})
        self.assertEqual(groups.folders(self.path), {self.a})
        self.assertTrue(groups.favorite(self.path))
        self.assertEqual(before, {p: (p.stat().st_ino, p.stat().st_mtime_ns) for p in self.root.iterdir()})

    def test_migrate_v1_without_creating_directories(self):
        self.close()
        (self.root.parent / INDEX).unlink()
        data = {"version": 1, "songs": {self.path.name: {
            "identity": [self.path.stat().st_ino, self.path.stat().st_mtime_ns],
            "favorite": True, "folders": [".", "旅行/下雨"]}}}
        legacy = self.root / INDEX
        legacy.write_text(json.dumps(data))
        self.open()
        groups = self.w.groups
        self.assertTrue(groups.favorite(self.path))
        self.assertEqual(set(map(str, groups.categories)), {"旅行", "旅行/下雨"})
        self.assertEqual(list(map(str, groups.folders(self.path))), ["旅行/下雨"])
        self.assertEqual(json.loads(groups.file.read_text())["version"], 2)
        self.assertEqual(json.loads(legacy.read_text()), data)
        self.assertFalse(any(p.is_dir() for p in self.root.iterdir()))
