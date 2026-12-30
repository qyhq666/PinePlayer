import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave

from PyQt5.QtCore import QPointF, QSettings
from PyQt5.QtGui import QColor, QFont, QFontInfo, QPixmap
from PyQt5.QtWidgets import QApplication, QMenu

import artwork
from library import Info
from main import MusicWindow, configure
from theme import DEFAULT_THEME, THEMES, theme, theme_key
from widgets import (LYRIC_SIZES, LYRIC_SPACING, LyricsBar, brush_for, lyric_path,
                     vertical_path)


class AppearanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["AppearanceTest"])
        cls.app.setQuitOnLastWindowClosed(False)
        configure(cls.app)

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.music = self.root / "Music"
        self.music.mkdir()
        self.art = self.root / "art"
        self.art.mkdir()
        private = patch.object(artwork, "ARTWORK", self.art)
        private.start()
        self.addCleanup(private.stop)
        with wave.open(str(self.music / "轻舟.wav"), "wb") as wav:
            wav.setparams((1, 2, 8000, 0, "NONE", ""))
            wav.writeframes(bytes(16000))

    def window(self):
        w = MusicWindow(self.music, silent=True)
        self.addCleanup(w.pool.waitForDone)
        self.addCleanup(w.close)
        w.show()
        w.pool.waitForDone()
        self.app.processEvents()
        return w

    def test_brush_coverage_and_consistency(self):
        bar = LyricsBar()
        self.addCleanup(bar.close)
        for text, family in [("春风", "Zhi Mang Xing"), ("時難開傷癒無曉連權奪", "Bakudai"),
                             ("時光飞过大桥", "LXGW WenKai")]:
            with self.subTest(family=family):
                self.assertEqual(brush_for(text), family)
                self.assertEqual(QFontInfo(QFont(family)).family(), family)
                bar.set_track_text(["山水", text])
                bar.display("山水")
                self.assertEqual(bar.family, family)
                bar.display(text)
                self.assertEqual(bar.family, family)
                self.assertFalse(bar.glyphs.isEmpty())
        bar.set_track_text([])
        bar.display("春风")
        self.assertEqual(bar.family, "Zhi Mang Xing")

    def test_context_menu_updates_title_and_remembers_choices(self):
        w = self.window()
        w.preview()
        bar = w.overlay
        self.assertEqual(bar.line, "轻舟")
        bar.screen_name = bar.screen_ref.name()
        bar.anchor = QPointF(.5, .5)
        bar.place()
        center = bar.geometry().center()
        menu = QMenu()
        w.lyric_actions(menu)
        menus = {a.text(): a.menu() for a in menu.actions() if a.menu()}
        sizes = {a.text(): a for a in menus["歌词字号"].actions()}
        spaces = {a.text(): a for a in menus["字间距"].actions()}
        self.assertEqual(list(sizes), list(LYRIC_SIZES))
        self.assertEqual(list(spaces), list(LYRIC_SPACING))
        self.assertTrue(sizes["自动"].isChecked())
        self.assertTrue(spaces["标准"].isChecked())
        widths = []
        for key, value in LYRIC_SIZES.items():
            if value:
                sizes[key].trigger()
                widths.append(bar.width())
        self.assertEqual(sorted(set(widths)), widths)
        sizes["大号 · 54"].trigger()
        for vertical in (False, True):
            bar.set_vertical(vertical)
            lengths = []
            for action in spaces.values():
                action.trigger()
                lengths.append(bar.height() if vertical else bar.width())
                self.assertEqual(bar.geometry().center(), center)
            self.assertEqual(sorted(set(lengths)), lengths)
        w.settings.sync()
        restored = LyricsBar(QSettings(w.settings.fileName(), QSettings.IniFormat))
        self.addCleanup(restored.close)
        self.assertEqual((restored.size_name, restored.spacing_name), ("大号 · 54", "宽松"))
        self.assertTrue(restored.vertical)

    def test_long_lines_fit_and_vertical_size_wraps(self):
        line = "山水" * 8
        path = vertical_path(line, 68, 400, 750)
        self.assertLessEqual(path.boundingRect().height(), 400)
        self.assertGreater(path.boundingRect().width(), 180)
        self.assertGreater(lyric_path("Night Sky", 42, .22).boundingRect().width(),
                           lyric_path("Night Sky", 42, -.055).boundingRect().width())
        bar = LyricsBar()
        self.addCleanup(bar.close)
        bar.set_size("超大 · 84")
        bar.set_spacing("宽松")
        bar.display(line * 5)
        for vertical in (False, True):
            bar.set_vertical(vertical)
            self.assertTrue(bar.screen_ref.availableGeometry().contains(bar.geometry()))
            self.assertTrue(bar.rect().contains(bar.glyphs.boundingRect().toAlignedRect()))

    def test_themes_change_without_losing_edits_or_glass_settings(self):
        w = self.window()
        self.assertEqual(theme_key(), DEFAULT_THEME)
        self.assertTrue(w.cover.box.isNull())
        self.assertTrue(w.cover.use_album)
        self.assertFalse(w.cover.grab().isNull())
        w.set_glass(50)
        w.open_manager()
        w.manager.title.setText("待保存")
        colors = set()
        for key in THEMES:
            w.set_theme(key)
            self.assertEqual(w.manager.title.text(), "待保存")
            self.assertIn(theme().accent, w.manager.styleSheet())
            self.assertIn(theme().accent, self.app.styleSheet())
            self.assertEqual(w.shell.transparency, 50)
            colors.add(w.shell.render_surface().toImage().pixel(100, 200))
        self.assertEqual(len(colors), len(THEMES))
        w.set_theme("blue")
        w.close()
        restored = self.window()
        self.assertEqual(theme_key(), "blue")
        self.assertEqual(restored.shell.transparency, 50)

    def test_custom_art_and_album_priority(self):
        for filename, color in [("jukebox", "brown"), ("disc", "red"), ("disc-blue", "blue")]:
            pix = QPixmap(20, 20)
            pix.fill(QColor(color))
            self.assertTrue(pix.save(str(self.art / (filename + ".png"))))
        w = self.window()
        self.assertFalse(w.cover.use_album)
        self.assertEqual(w.cover.disc.toImage().pixelColor(1, 1), QColor("red"))
        w.set_theme("blue")
        self.assertEqual(w.cover.disc.toImage().pixelColor(1, 1), QColor("blue"))
        data = (self.art / "disc.png").read_bytes()
        with patch.object(w, "details", return_value=Info("轻舟", cover_index=0)), \
                patch("main.cover_bytes", return_value=data) as read:
            w.set_album_first(True)
            w.pool.waitForDone()
            self.app.processEvents()
            read.assert_called_once()
            self.assertFalse(w.cover.album.isNull())
            w.set_album_first(False)
            w.got_art(((w.current, 0), data))
            self.assertTrue(w.cover.album.isNull())
