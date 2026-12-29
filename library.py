"""All media access is confined to local files. No catalog or online lookup."""
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Iterable
import json
import math
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / ".deps"))
from mutagen import MutagenError
from mutagen.mp3 import MP3

FORMATS = {".mp3", ".flac", ".wav", ".m4a", ".ogg", ".opus", ".aac", ".wma", ".aif", ".aiff", ".ape", ".alac"}
INBOX_FORMATS = FORMATS | {".lrc", ".mp4", ".m4v", ".mkv", ".mov", ".webm"}
AUDIO_FILTER = " ".join("*" + ext for suffix in sorted(FORMATS | {".lrc"}) for ext in (suffix, suffix.upper()))


@dataclass(frozen=True)
class Song:
    path: Path
    lrc: Path | None
    modified: int
    lrc_modified: int = 0
    inode: int = 0


@dataclass(frozen=True)
class Info:
    title: str
    artist: str = ""
    duration: int = 0
    embedded: str = ""
    cover_index: int | None = None


def fallback(path: Path) -> Info:
    # Many local downloads have a long video caption instead of ID3 tags.
    # This only changes the label. The original path stays searchable.
    stem = re.sub(r"【[^】]*(?:hi[- ]?res|无损|环绕)[^】]*】", "", path.stem, flags=re.I).strip()
    quoted = re.search(r"《([^《》]+?)(?:（《|》)", stem)
    if quoted:
        before, after = stem[:quoted.start()].strip(), stem[quoted.end():].strip()
        artist = ""
        if re.fullmatch(r"[一-龥A-Za-z0-9·]{1,4}", before):
            artist = before
        elif match := re.match(r"^[-—]\s*([^#「，]+)", after):
            artist = match[1].strip()
        elif match := re.match(r"^([一-龥a-zA-Z0-9]{1,7})「", after):
            artist = match[1]
        return Info(quoted[1].strip(), artist)
    if match := re.match(r"^([^- ]+)-([^- ]+) ", stem):
        return Info(match[1], match[2])
    title, sep, artist = stem.rpartition(" - ")
    if sep and title.strip() and artist.strip():
        return Info(title.strip(), artist.strip())
    return Info(stem or path.stem)


def order_key(path: Path):
    return [int(part) if part.isascii() and part.isdigit() else part.casefold()
            for part in re.split(r"([0-9]+)", str(path))]


def scan(folder: Path) -> tuple[list[Song], list[Path]]:
    """Return songs plus directories for QFileSystemWatcher."""
    songs, dirs = [], []
    for base, children, names in os.walk(folder):
        directory = Path(base)
        dirs.append(directory)
        children[:] = [name for name in children if not name.startswith(".")]
        paths = [directory / name for name in names if not name.startswith(".")]
        sidecars = {p.stem.casefold(): p for p in paths if p.suffix.lower() == ".lrc" and p.is_file()}
        for path in paths:
            if path.suffix.lower() not in FORMATS or not path.is_file():
                continue
            lrc = sidecars.get(path.stem.casefold())
            try:
                stat = path.stat()
                songs.append(Song(path, lrc, stat.st_mtime_ns, lrc.stat().st_mtime_ns if lrc else 0, stat.st_ino))
            except OSError:
                continue  # A file was moved while scanning.
    songs.sort(key=lambda song: order_key(song.path))
    return songs, dirs


def import_files(files: Iterable[Path], folder: Path) -> tuple[int, list[str]]:
    """Copy the user's selection. Exclusive creation protects existing music."""
    sources = dict.fromkeys(p for p in files if p.suffix.lower() in INBOX_FORMATS)
    sidecars = {}
    issues = []
    for path in list(sources):
        if path.suffix.lower() == ".lrc":
            continue
        if path.parent not in sidecars:
            try:
                sidecars[path.parent] = {p.stem.casefold(): p for p in path.parent.iterdir()
                                         if p.suffix.lower() == ".lrc" and p.is_file()}
            except OSError:
                sidecars[path.parent] = {}
        match = sidecars[path.parent].get(path.stem.casefold())
        if match:
            sources[match] = None

    copied = 0
    for src in sources:
        dest = folder / src.name
        try:
            if src.resolve().is_relative_to(folder.resolve()):
                continue
            with src.open("rb") as inp, dest.open("xb") as out:
                try:
                    shutil.copyfileobj(inp, out, length=1024 * 1024)
                    out.flush()
                except OSError:
                    dest.unlink(missing_ok=True)
                    raise
            copied += 1
        except FileExistsError:
            issues.append(f"{src.name} 已存在，已跳过")
        except OSError as err:
            issues.append(f"{src.name} 无法添加（{err.strerror}）")
    return copied, issues


def probe(path: Path) -> Info:
    """Read optional local tags and embedded synced lyrics in a background worker."""
    base = fallback(path)
    if path.suffix.lower() == ".mp3":
        try:
            audio = MP3(path)
            tags = audio.tags or {}
            title = str(tags.get("TIT2", "")).strip()
            artist = str(tags.get("TPE1", "") or tags.get("TPE2", "")).strip()
            lyrics = next((str(v) for k, v in tags.items()
                           if (k.startswith("USLT") or "lyrics" in k.lower()) and "[" in str(v)), "")
            cover = 1 if any(k.startswith("APIC:") for k in tags) else None
            return Info(title or base.title, artist or ("" if title else base.artist),
                        round(audio.info.length * 1000), lyrics, cover)
        except (OSError, ValueError, MutagenError):
            pass
    try:
        output = subprocess.check_output([
            "ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
            "-show_entries", "format=duration:format_tags=title,artist,album_artist,lyrics,lyrics-eng,lyrics-chi,unsyncedlyrics:stream=index:stream_disposition=attached_pic",
            "-of", "json", "-i", str(path)
        ], stderr=subprocess.DEVNULL, timeout=10)
        data = json.loads(output)
        fmt = data.get("format", {})
        tags = {k.lower(): v.strip() for k, v in fmt.get("tags", {}).items()}
        seconds = float(fmt.get("duration", 0))
        duration = int(seconds * 1000) if math.isfinite(seconds) and 0 < seconds < 2_147_483 else 0
        cover = next((s["index"] for s in data.get("streams", [])
                      if s.get("disposition", {}).get("attached_pic")), None)
        lyrics = next((v for k, v in tags.items() if "lyrics" in k and "[" in v), "")
        return Info(tags.get("title") or base.title, tags.get("artist") or tags.get("album_artist")
                    or base.artist, duration, lyrics, cover)
    except (OSError, ValueError, subprocess.SubprocessError):
        return base


def cover_bytes(path: Path, index: int) -> bytes:
    try:
        return subprocess.check_output([
            "ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe",
            "-i", str(path), "-map", f"0:{index}", "-frames:v", "1", "-vf",
            "scale=720:720:force_original_aspect_ratio=decrease", "-f", "image2pipe",
            "-vcodec", "png", "-"
        ], stderr=subprocess.DEVNULL, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return b""
