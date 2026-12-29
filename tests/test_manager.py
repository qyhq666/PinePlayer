import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import subprocess
import shutil

from PyQt5.QtCore import Qt, QTimer, QSettings
from PyQt5.QtWidgets import QApplication, QMessageBox
from PyQt5.QtTest import QTest
from main import MusicWindow, configure
from widgets import LyricsBar
from playback import Player
from rename_ops import rename_song, follow_rename, _set_tags, trash_song
from library import scan, probe
from lyrics import Lyrics


class ManagerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["RenameTest"])
        cls.app.setQuitOnLastWindowClosed(False)
        configure(cls.app)

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "Music"
        self.folder = self.root / "收藏"
        self.folder.mkdir(parents=True)
        self.path = self.folder / "Artist - Track.mp3"
        subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i","anullsrc=r=44100:cl=stereo",
                        "-t","12","-metadata","title=Track","-metadata","artist=Artist",str(self.path)],check=True)
        self.path.with_suffix(".lrc").write_text("[ti:Track]\n[ar:Artist]\n[00:00.00]中文测试\n[00:10]Example\n")
        self.track = scan(self.root)[0][0]

    def test_playing_rename_via_manager(self):
        w=MusicWindow(self.root,silent=True)
        try:
            w.show()
            w.start(self.path)
            QTest.qWait(720)
            self.assertEqual(w.player.state,Player.PLAYING)
            old=w.position
            w.manager_button.click()
            m=w.manager
            self.assertIs(w.sections.currentWidget(),m)
            m.search.setText("收藏 Track")
            self.assertEqual(m.current.path,self.path)
            m.artist.setText("新歌手")
            m.title.setText("新名字")
            m.save_button.click()
            dest=self.folder / "新名字 - 新歌手.mp3"
            self.assertTrue(dest.is_file(),m.status.text())
            self.assertFalse(self.path.exists())
            self.assertFalse(self.path.with_suffix(".lrc").exists())
            self.assertEqual(probe(dest).title,"新名字")
            self.assertEqual(probe(dest).artist,"新歌手")
            self.assertEqual(Lyrics.read(dest.with_suffix(".lrc")).at(820),"中文测试")
            self.assertTrue(dest.with_suffix(".lrc").read_text().startswith("[ti:新名字]\n[ar:新歌手]"))
            QTest.qWait(800)
            self.assertEqual(w.current,dest)
            w.manager_button.click()
            self.assertIs(w.sections.currentWidget(),w.listening)
            self.assertEqual(w.title.text(),"新名字")
            self.assertEqual(w.player.state,Player.PLAYING)
            self.assertGreater(w.position,old+300)
            self.assertEqual(w.overlay.line,"中文测试")
            self.assertTrue(w.lyrics.times)
            self.assertEqual(follow_rename(self.root,self.path,w.tracks),dest)
            w.toggle_overlay()
            self.assertFalse(w.overlay.isVisible())
            self.assertEqual(w.player.state,Player.PLAYING)
            w.toggle_overlay()
            self.assertTrue(w.overlay.isVisible())
            self.assertEqual(w.player.state,Player.PLAYING)
        finally:
            w.close()
            w.pool.waitForDone()

    def test_rename_protects_other_files(self):
        collision=self.folder / "B - A.lrc"
        collision.write_bytes(b"other")
        with self.assertRaises(FileExistsError):
            rename_song(self.root,self.track,"A","B")
        self.assertEqual(collision.read_bytes(),b"other")
        self.assertTrue(self.path.is_file())
        with self.assertRaises(ValueError):
            rename_song(self.root,self.track,"A","../bad")
        with patch("rename_ops.os.replace",side_effect=OSError("write failed")):
            with self.assertRaises(OSError):
                rename_song(self.root,self.track,"A","C")
        self.assertTrue(self.path.is_file())
        self.assertTrue(self.track.lrc.is_file())
        self.assertFalse((self.folder / "C - A.mp3").exists())
        self.assertFalse((self.folder / "C - A.lrc").exists())

    def test_artist_first_across_folders(self):
        for title, artist in [("最初", "陈一"), ("后来", "周二"), ("阿花", "陈一"), ("不详", "")]:
            dest=self.root / (title + ".mp3")
            shutil.copyfile(self.path, dest)
            _set_tags(dest,title,artist)
        w=MusicWindow(self.root,silent=True)
        try:
            w.show()
            w.pool.waitForDone()
            QTest.qWait(100)
            w.open_manager()
            entries=[(w.details(path).artist,w.details(path).title) for path in w.tracks]
            self.assertEqual(entries[:3],[("陈一","阿花"),("陈一","最初"),("周二","后来")])
            self.assertEqual(entries[-1],("","不详"))
            self.assertEqual([s.path for s in w.manager.visible],w.category_paths())
            self.assertEqual(list(w.items),w.category_paths())
        finally:
            w.close()
            w.pool.waitForDone()

    def test_context_actions_from_search_results(self):
        w=MusicWindow(self.root,silent=True)
        try:
            w.show()
            w.search.setText("Track")
            QTest.qWait(100)
            def choose(name):
                menu=self.app.activePopupWidget()
                self.assertEqual([a.text() for a in menu.actions()[:2]],["重命名","删除"])
                action=next(a for a in menu.actions() if a.text()==name)
                QTest.mouseClick(menu,Qt.LeftButton,pos=menu.actionGeometry(action).center())
            pos=w.list.visualItemRect(w.items[self.path]).center()
            QTimer.singleShot(60,lambda:choose("重命名"))
            w.song_menu(pos)
            self.assertIs(w.sections.currentWidget(),w.manager)
            self.assertEqual(w.manager.current.path,self.path)
            self.assertTrue(w.manager.title.hasSelectedText())
            w.manager.search.setText("Track")
            def cancel():
                box=self.app.activeModalWidget()
                self.assertIn("Artist - Track.lrc",box.informativeText())
                self.assertEqual(box.defaultButton().text(),"取消")
                box.reject()
            QTimer.singleShot(60,lambda:choose("删除"))
            QTimer.singleShot(140,cancel)
            w.manager.song_menu(w.manager.table.visualItemRect(w.manager.table.item(0,0)).center())
            self.assertTrue(self.path.exists() and self.track.lrc.exists())
        finally:
            w.close()
            w.pool.waitForDone()

    def test_paired_trash_and_cancel(self):
        w=MusicWindow(self.root,silent=True)
        try:
            w.show()
            w.start(self.path)
            QTest.qWait(400)
            w.open_manager()
            w.manager.search.setText("Track")
            def answer(caption):
                box=self.app.activeModalWidget()
                self.assertIn(".lrc",box.informativeText())
                next(b for b in box.buttons() if b.text()==caption).click()
            QTimer.singleShot(60,lambda:answer("取消"))
            w.manager.delete_button.click()
            self.assertTrue(self.path.exists())
            self.assertTrue(self.track.lrc.exists())
            dest=self.root.parent / "trash"
            dest.mkdir()
            def send_to_trash(cmd,**kwargs):
                self.assertEqual(cmd[:3],["gio","trash","--"])
                for file in cmd[3:]:
                    Path(file).rename(dest / Path(file).name)
                return subprocess.CompletedProcess(cmd,0)
            with patch("subprocess.run",side_effect=send_to_trash):
                QTimer.singleShot(60,lambda:answer("移到回收站"))
                w.manager.delete_button.click()
            self.assertEqual(len(list(dest.iterdir())),2)
            self.assertFalse(self.path.exists())
            self.assertFalse(self.track.lrc.exists())
            self.assertFalse(w.playing)
            self.assertFalse(w.tracks)
            self.assertFalse(w.manager.visible)
        finally:
            w.close()
            w.pool.waitForDone()

    def test_trash_rollback_and_ambiguity(self):
        def partial(cmd,**kwargs):
            Path(cmd[3]).unlink()
            return subprocess.CompletedProcess(cmd,1)
        with patch("subprocess.run",side_effect=partial),self.assertRaises(OSError):
            trash_song(self.root,self.track)
        self.assertTrue(self.path.is_file() and self.track.lrc.is_file())
        self.path.with_suffix(".flac").touch()
        with self.assertRaises(ValueError):
            trash_song(self.root,self.track)
        self.assertTrue(self.path.is_file() and self.track.lrc.is_file())

    def test_lyric_menu(self):
        w=MusicWindow(self.root,silent=True)
        try:
            w.show()
            w.toggle_overlay()
            self.assertTrue(w.overlay.isVisible())
            w.overlay.display("测试纵向歌词")
            def click_menu(caption):
                menu=self.app.activePopupWidget()
                self.assertIsNotNone(menu)
                item=next(a for a in menu.actions() if a.text().startswith(caption))
                QTest.mouseClick(menu,Qt.LeftButton,pos=menu.actionGeometry(item).center())
            QTimer.singleShot(60,lambda:click_menu("纵向排列"))
            w.overlay_menu(w.overlay.rect().center())
            self.assertTrue(w.overlay.vertical)
            self.assertGreater(w.overlay.height(),w.overlay.width())
            QTimer.singleShot(60,lambda:click_menu("隐藏桌面歌词"))
            w.overlay_menu(w.overlay.rect().center())
            self.assertFalse(w.overlay.isVisible())
            w.toggle_overlay()
            self.assertTrue(w.overlay.isVisible())
            self.assertTrue(w.settings.value("verticalLyrics",False,type=bool))
        finally:
            w.close()
            w.pool.waitForDone()
