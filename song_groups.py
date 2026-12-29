"""Virtual folders are labels. Only recording paths refer to files in Music."""
from dataclasses import dataclass, replace
import json
import os
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile

from rename_ops import follow_rename

FAVORITES = "favorites"
INDEX = ".爱听分类.json"


@dataclass(frozen=True)
class Membership:
    favorite: bool
    folders: frozenset[PurePosixPath]
    identity: tuple[int, int]


def _relative(name):
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError("无效的相对地址")
    return path


class SongGroups:
    def __init__(self, root, workspace=None):
        self.root = root
        self.file = (workspace or root.parent) / INDEX
        self.entries = {}
        self.categories = set()
        self.error = ""
        self.dirty = False
        source = self.file if self.file.exists() else root / INDEX
        try:
            data = json.loads(source.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("version") not in (1, 2):
                raise ValueError
            legacy = data["version"] == 1
            if not legacy:
                if not isinstance(data["categories"], list):
                    raise ValueError
                self.categories = {_relative(d) for d in data["categories"]}
            for name, entry in data["songs"].items():
                raw = entry["folders"]
                inode, modified = entry["identity"]
                if (not isinstance(raw, list) or not isinstance(entry["favorite"], bool)
                        or not isinstance(inode, int) or not isinstance(modified, int)):
                    raise ValueError
                # The old "." membership meant the disk root, not a playlist.
                folders = frozenset(_relative(d) for d in raw if not (legacy and d == "."))
                if legacy:
                    for folder in folders:
                        self.categories.add(folder)
                        self.categories.update(d for d in folder.parents if d.parts)
                elif not folders <= self.categories:
                    raise ValueError
                if folders or entry["favorite"]:
                    self.entries[root / _relative(name)] = Membership(
                        entry["favorite"], folders, (inode, modified))
            self.dirty = legacy or source != self.file
        except FileNotFoundError:
            pass
        except (OSError, ValueError, AttributeError, KeyError, TypeError):
            self.entries.clear()
            self.categories.clear()
            self.error = f"无法读取 {source.name}，已保留原记录。请检查文件后重启播放器。"

    def _save(self, entries, categories=None):
        if self.error:
            raise ValueError(self.error)
        if categories is None:
            categories = self.categories
        if entries == self.entries and categories == self.categories and not self.dirty:
            return
        songs = {
            str(p.relative_to(self.root)): {
                "favorite": item.favorite,
                "folders": sorted(map(str, item.folders)),
                "identity": item.identity,
            } for p, item in entries.items()
        }
        data = {"version": 2, "categories": sorted(map(str, categories)), "songs": songs}
        tmp = NamedTemporaryFile("w", dir=self.file.parent, prefix=".groups-", encoding="utf-8", delete=False)
        try:
            with tmp:
                json.dump(data, tmp, ensure_ascii=False, indent=1)
            os.replace(tmp.name, self.file)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
        self.entries = entries
        self.categories = categories
        self.dirty = False

    def _named(self, parent, name, old=None):
        name = name.strip()
        if not name or name.startswith(".") or "/" in name or "\\" in name or not name.isprintable():
            raise ValueError("请输入分类名称，不要包含斜杠、反斜杠或以点开头。")
        if parent is not None and parent not in self.categories:
            raise ValueError("上级分类不存在。")
        if parent is None and name in ("收藏夹", "全部歌曲"):
            raise ValueError("这是播放器的内置分类，请换个名字。")
        new = parent / name if parent else PurePosixPath(name)
        if any(d != old and str(d).casefold() == str(new).casefold() for d in self.categories):
            raise ValueError("同一层已有这个分类，请换个名字。")
        return new

    def create(self, parent, name):
        folder = self._named(parent, name)
        self._save(self.entries, self.categories | {folder})
        return folder

    def edit_category(self, old, name=None):
        """Rename a whole branch, or unlink it when name is None. Never touch media."""
        if old not in self.categories:
            raise ValueError("分类不存在。")
        parent = old.parent if old.parent.parts else None
        new = self._named(parent, name, old) if name is not None else None
        def remap(folders):
            for folder in folders:
                if not folder.is_relative_to(old):
                    yield folder
                elif new is not None:
                    yield new / folder.relative_to(old)
        categories = set(remap(self.categories))
        entries = {}
        for path, item in self.entries.items():
            folders = frozenset(remap(item.folders))
            if item.favorite or folders:
                entries[path] = replace(item, folders=folders)
        self._save(entries, categories)
        return new

    def favorite(self, path):
        return path in self.entries and self.entries[path].favorite

    def folders(self, path):
        return self.entries[path].folders if path in self.entries else frozenset()

    def contains(self, path, category):
        if category is None:
            return True
        if category == FAVORITES:
            return self.favorite(path)
        return category in self.folders(path)

    @property
    def count(self):
        return sum(e.favorite for e in self.entries.values())

    def change(self, song, category, enabled, *, remove_from=None):
        path = song.path
        info = path.stat()
        if info.st_ino != song.inode or info.st_mtime_ns != song.modified:
            raise ValueError("文件已变化，请刷新后重试。")
        favorite, folders = self.favorite(path), set(self.folders(path))
        if remove_from is not None:
            folders.discard(remove_from)
        if category == FAVORITES:
            favorite = enabled
        elif category not in self.categories:
            raise ValueError("请选择已有分类。")
        elif enabled:
            folders.add(category)
        else:
            folders.discard(category)
        entries = self.entries.copy()
        if favorite or folders:
            entries[path] = Membership(favorite, frozenset(folders), (song.inode, song.modified))
        else:
            entries.pop(path, None)
        self._save(entries)

    def reconcile(self, tracks):
        """Update recording addresses without ever inferring categories from directories."""
        if not self.entries and not self.dirty:
            return
        identities = {}
        for song in tracks.values():
            key = song.inode, song.modified
            identities[key] = None if key in identities else song.path
        entries = {}
        for old, item in self.entries.items():
            path = old
            if old not in tracks:
                path = identities.get(item.identity) or follow_rename(self.root, old, tracks, item.identity[1])
                if path not in tracks:
                    continue
            song = tracks[path]
            entries[path] = replace(item, identity=(song.inode, song.modified))
        try:
            self._save(entries)
        except OSError:
            self.entries = entries
            self.dirty = True
            raise
