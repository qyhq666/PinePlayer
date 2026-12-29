import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave

from PyQt5.QtCore import Qt, QEvent, QSettings, QPoint, QPointF
from PyQt5.QtGui import QFontInfo, QFont, QMouseEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QInputDialog

from library import import_files, scan
from song_groups import SongGroups
from lyrics import Lyrics
from main import MusicWindow, Player, configure
from widgets import LyricsBar


def silence(path):
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(8000)
        wav.writeframes(bytes(8000 * 2 * 9))


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.dir = TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.folder = Path(self.dir.name) / "music"
        self.folder.mkdir()
        self.song = self.folder / "Song.wav"
        self.lrc = self.song.with_suffix(".lrc")
        silence(self.song)
        self.lrc.write_text("[00:00.10]Example / 示例\n[00:03]第二行", encoding="utf-8")

    def test_english_only(self):
        for data in ("Original / 译文", "Original（译文）", "译文\n[00:00]Original", "Original｜中文"):
            self.assertEqual(Lyrics.parse("[00:00]" + data).at(0), "Original")
        self.assertEqual(Lyrics.parse("[00:00]中文与 English").at(0), "中文与 English")
        self.assertFalse(Lyrics.parse("[00:01]纯音乐，请欣赏").times)
        self.assertFalse(Lyrics.parse("[00:00]Instrumental").times)
        self.assertEqual(Lyrics.parse("[offset:+50]\n[00:00.10][00:01.10]示例\n[00:02]").times, (50, 1050, 1950))

    def test_folders(self):
        groups = SongGroups(self.folder)
        for bad in ("../outside", ".", "x/y", "", "收藏夹"):
            with self.assertRaises(ValueError):
                groups.create(None, bad)
        album = groups.create(None, "分类")
        with self.assertRaises(ValueError):
            groups.create(None, "分类")
        sub = groups.create(album, "子分类")
        track = scan(self.folder)[0][0]
        groups.change(track, sub, True)
        self.assertTrue(SongGroups(self.folder).contains(self.song, sub))
        self.assertEqual(set(self.folder.iterdir()), {self.song, self.lrc})

    def test_staging_separate(self):
        inbox = self.folder.parent / "待处理"
        inbox.mkdir()
        self.assertEqual(import_files([self.song], inbox), (2, []))
        self.assertEqual(len(scan(self.folder)[0]), 1)
        self.assertEqual(import_files([self.song], inbox)[0], 0)
        self.assertTrue(self.song.is_file())

    def test_lyric_drag(self):
        app = QApplication.instance() or QApplication(["PineTest"])
        app.setQuitOnLastWindowClosed(False)
        configure(app)
        settings_path = str(self.folder.parent / "drag.ini")
        settings = QSettings(settings_path, QSettings.IniFormat)
        bar = LyricsBar(settings)
        clicks = []
        bar.clicked.connect(lambda: clicks.append(True))
        bar.display("爱听")
        app.processEvents()
        screens = app.screens()
        screen = screens[-1]
        destination = screen.availableGeometry().center() + QPoint(35, 27)
        QTest.mousePress(bar, Qt.LeftButton, pos=bar.rect().center())
        for event_type in (QEvent.MouseMove, QEvent.MouseButtonRelease):
            local = bar.mapFromGlobal(destination)
            move = event_type == QEvent.MouseMove
            event = QMouseEvent(event_type, QPointF(local), QPointF(destination),
                                Qt.NoButton if move else Qt.LeftButton,
                                Qt.LeftButton if move else Qt.NoButton, Qt.NoModifier)
            app.sendEvent(bar, event)
        app.processEvents()
        self.assertEqual(clicks, [])
        self.assertEqual(bar.screen_ref.name(), screen.name())
        self.assertEqual(bar.geometry().center(), destination)
        bar.display("另一行长度不同的文字")
        self.assertEqual(bar.geometry().center(), destination)
        QTest.mouseClick(bar, Qt.LeftButton)
        self.assertEqual(clicks, [True])
        bar.close()
        restored = LyricsBar(QSettings(settings_path, QSettings.IniFormat))
        restored.display("位置测试")
        app.processEvents()
        self.assertEqual(restored.geometry().center(), destination)
        restored.reset_position()
        self.assertEqual(restored.screen_ref.name(), app.primaryScreen().name())
        self.assertEqual(restored.geometry().bottom(), app.primaryScreen().availableGeometry().bottom() - 64)
        restored.close()

    def test_player(self):
        app = QApplication.instance() or QApplication(["PineTest"])
        app.setQuitOnLastWindowClosed(False)
        configure(app)
        for family in ["Zhi Mang Xing", "Kaushan Script"]:
            self.assertEqual(QFontInfo(QFont(family)).family(), family)
        window = MusicWindow(self.folder, silent=True)
        try:
            window.show()
            QTest.qWait(175)
            self.assertEqual(window.windowTitle(), "爱听")
            self.assertEqual(window.current, self.song)
            window.toggle_play()
            QTest.qWait(600)
            self.assertEqual(window.player.state, Player.PLAYING)
            self.assertEqual(window.overlay.line, "Example")
            window.showMinimized()
            QTest.qWait(150)
            self.assertTrue(window.overlay.isVisible())
            self.assertEqual(window.overlay.geometry().bottom(), app.primaryScreen().availableGeometry().bottom() - 64)
            QTest.mouseClick(window.overlay, Qt.LeftButton)
            QTest.qWait(150)
            self.assertEqual(window.player.state, Player.PAUSED)
            self.assertTrue(window.overlay.isVisible())
            QTest.mouseClick(window.overlay, Qt.LeftButton)
            QTest.qWait(200)
            self.assertEqual(window.player.state, Player.PLAYING)
            window.bring_forward()
            window.set_pinned(True)
            self.assertTrue(window.windowFlags() & Qt.WindowStaysOnTopHint)
            window.set_pinned(False)
            self.assertFalse(window.windowFlags() & Qt.WindowStaysOnTopHint)
            with patch.object(QInputDialog, "getText", return_value=("分类一", True)):
                window.new_category(song=self.song)
            path = self.song
            self.assertFalse((self.folder / "分类一").exists())
            self.assertEqual(set(self.folder.iterdir()), {path, self.lrc})
            self.assertEqual(window.current, path)
            self.assertEqual(window.tracks[path].lrc, path.with_suffix(".lrc"))
            self.assertTrue(window.playing)
            window.categories.setCurrentIndex(2)
            self.assertEqual(window.category_paths(), [path])
            self.assertEqual(window.count.text(), "1 首")
            path.with_suffix(".lrc").unlink()
            window.refresh()
            self.assertEqual(window.overlay.line, "Song")
            window.lyrics_switch.toggle()
            self.assertFalse(window.overlay.isVisible())
            window.lyrics_switch.toggle()
            self.assertEqual(window.overlay.line, "Song")
            window.set_lyric_color("蜜桃橙")
            self.assertEqual(window.overlay.color, "蜜桃橙")
            path.unlink()
            window.refresh()
            self.assertFalse(window.loaded)
            self.assertFalse(window.overlay.isVisible())
        finally:
            window.close()
            window.pool.waitForDone()
            app.processEvents()
        self.assertFalse(window.player.handle)


if __name__ == "__main__":
    unittest.main()
