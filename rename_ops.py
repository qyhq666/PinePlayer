"""Rename local tracks, tags and lyric sidecars without touching open audio streams."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import re
import shutil

from library import FORMATS, Song
import mutagen
from mutagen.id3 import TIT2, TPE1
from mutagen.mp4 import MP4

LOG = ".爱听改名记录.json"


def new_stem(artist, title):
    artist, title = artist.strip(), title.strip()
    if not title:
        raise ValueError("请填写歌名。")
    credits = [s.strip() for s in artist.split("&") if s.strip()]
    if len(credits) > 3:
        artist = "、".join(credits[:2]) + "等"
    name = f"{title} - {artist}" if artist else title
    if name.startswith(".") or re.search(r"[/\\\x00-\x1f]", name):
        raise ValueError("名称不能以点开头，也不能包含斜杠、反斜杠或换行。")
    if len(name.encode()) > 245:
        raise ValueError("文件名太长，请缩短歌名或歌手名称。")
    return name


def _history(root):
    try:
        records = json.loads((root / LOG).read_text(encoding="utf-8"))
        return records if isinstance(records, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def follow_rename(root, old, tracks, modified=None):
    """Follow completed renames while the decoder keeps its existing file descriptor."""
    if not old or old in tracks:
        return old
    try:
        records = _history(root)
        name = str(old.relative_to(root))
        for _ in range(len(records)):
            if name not in records:
                return old
            before, name, after = records[name]
            if modified is not None and before != modified:
                return old
            dest = root / name
            if dest in tracks:
                return dest if tracks[dest].modified == after else old
            modified = after
    except (ValueError, TypeError, OSError, KeyError):
        pass
    return old


def _set_tags(path, title, artist):
    audio = mutagen.File(path)
    if audio is None:
        raise ValueError("无法读取音频标签，原文件未改动。")
    if audio.tags is None:
        audio.add_tags()
    tags = audio.tags
    if hasattr(tags, "delall"):
        tags.add(TIT2(encoding=1, text=title))
        tags.delall("TPE1")
        if artist:
            tags.add(TPE1(encoding=1, text=artist))
        audio.save(v2_version=3 if tags.version[1] == 3 else 4)
    else:
        keys = ("\xa9nam", "\xa9ART") if isinstance(audio, MP4) else ("title", "artist")
        tags[keys[0]] = [title]
        if artist:
            tags[keys[1]] = [artist]
        elif keys[1] in tags:
            del tags[keys[1]]
        audio.save()


def _lrc(data, title, artist):
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = data.decode("utf-16")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeError:
            text = data.decode("gb18030")
    text = re.sub(r"(?im)^[ \t]*\[(?:ti|ar):[^\r\n]*\][ \t]*(?:\r?\n|$)", "", text)
    ti, ar = (s.replace("]", "］") for s in (title, artist))
    return (f"[ti:{ti}]\n[ar:{ar}]\n" + text).encode("utf-8")


def rename_song(root: Path, song: Song, artist: str, title: str) -> Path:
    """Stage all edits, reserve new names exclusively and roll back on any error."""
    root = root.resolve()
    src = song.path
    artist, title = artist.strip(), title.strip()
    name = new_stem(artist, title)
    if src.is_symlink() or not src.resolve().is_relative_to(root):
        raise ValueError("只能修改曲库内的本地歌曲。")
    dest = src.with_name(name + src.suffix)
    old_paths = [src]
    new_paths = [dest]
    if song.lrc:
        if song.lrc.is_symlink() or song.lrc.parent != src.parent:
            raise ValueError("歌词路径不在同一文件夹中。")
        old_paths.append(song.lrc)
        new_paths.append(src.with_name(name + song.lrc.suffix))
    for p in src.parent.iterdir():
        if p in old_paths or p.suffix.lower() not in FORMATS | {".lrc"}:
            continue
        if p.stem.casefold() == name.casefold():
            raise FileExistsError("已有同名歌曲或歌词，请换一个名字。")
        if p.stem.casefold() == src.stem.casefold() and (song.lrc or p.suffix.lower() == ".lrc"):
            raise ValueError("同名歌曲或歌词有变化，请刷新后检查配对。")
    stamps = [song.modified] + ([song.lrc_modified] if song.lrc else [])
    def check():
        if any(p.stat().st_mtime_ns != stamp for p, stamp in zip(old_paths, stamps)):
            raise ValueError("文件已被其他程序修改，请刷新后再试。")
    check()
    with TemporaryDirectory(dir=src.parent, prefix=".rename-") as temp:
        tmp = Path(temp)
        staged = [tmp / ("new" + p.suffix) for p in old_paths]
        backup = [tmp / ("old" + p.suffix) for p in old_paths]
        shutil.copyfile(src, staged[0])
        _set_tags(staged[0], title, artist)
        if song.lrc:
            staged[1].write_bytes(_lrc(song.lrc.read_bytes(), title, artist))
        check()
        for old, copy, bak in zip(old_paths, staged, backup):
            shutil.copymode(old, copy)
            os.link(old, bak)
        reserved = []
        try:
            for old, new, copy in zip(old_paths, new_paths, staged):
                if new != old:
                    os.link(copy, new)
                    reserved.append(new)
            if dest != src:
                log = _history(root)
                log[str(src.relative_to(root))] = [song.modified, str(dest.relative_to(root)), dest.stat().st_mtime_ns]
                log_file = tmp / "log.json"
                log_file.write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
                os.replace(log_file, root / LOG)
            for old,new,copy in zip(old_paths, new_paths, staged):
                if old == new:
                    os.replace(copy, old)
                else:
                    old.unlink()
        except BaseException:
            for bak,old in zip(backup,old_paths):
                if not old.exists() or not bak.samefile(old):
                    os.replace(bak, old)
            for p in reserved:
                p.unlink(missing_ok=True)
            raise
    return dest


def trash_song(root: Path, song: Song):
    """Keep local rollback links until the desktop trash accepts both files."""
    import subprocess
    root = root.resolve()
    src = song.path
    files = {src: song.modified}
    if song.lrc:
        files[song.lrc] = song.lrc_modified
    if (src.suffix.lower() not in FORMATS or not src.parent.resolve().is_relative_to(root)
            or any(p.parent != src.parent or p.is_symlink() or not p.is_file()
                   or p.stat().st_mtime_ns != stamp for p, stamp in files.items())):
        raise ValueError("歌曲已移动或被修改，请刷新后重试。")
    matches = {p for p in src.parent.iterdir() if p.stem.casefold() == src.stem.casefold()
               and p.suffix.lower() in FORMATS | {".lrc"}}
    if matches != set(files):
        raise ValueError("同名文件有变化，无法确认歌词归属，请先检查所在文件夹。")
    with TemporaryDirectory(dir=src.parent, prefix=".trash-") as tmp:
        saved = {}
        for path in files:
            saved[path] = Path(tmp) / path.name
            os.link(path, saved[path])
        try:
            result = subprocess.run(["gio", "trash", "--", *map(str, files)],
                                    capture_output=True, timeout=15)
            if result.returncode or any(p.exists() for p in files):
                raise OSError("系统回收站不可用，歌曲和歌词已保留。")
        except (OSError, subprocess.SubprocessError) as exc:
            for path, copy in saved.items():
                if not path.exists():
                    os.link(copy, path)
            raise OSError("移入回收站失败，曲库中的文件已保留。") from exc
