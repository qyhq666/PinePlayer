"""Time-indexed LRC, independent of the audio backend and desktop."""
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path
import re

_TIME = re.compile(r"\[(\d{1,4}):([0-5]?\d)(?:[.:](\d{1,3}))?\]")
_OFFSET = re.compile(r"\[offset:\s*([+-]?\d{1,9})\s*\]", re.I)
_WORD = re.compile(r"<\d{1,4}:\d{1,2}(?:[.:]\d{1,3})?>")


_CJK = re.compile(r"[\u3400-\u9fff]")
_LATIN = re.compile("[A-Za-z]")
_INSTRUMENTAL = re.compile(r"^[【(（\[]?\s*(?:纯音乐|純音樂|instrumental|无人声)(?:[，,。!！\s]*(?:请欣赏|請欣賞)?)?[】)）\]]?$", re.I)


def original_line(lines: list[str]) -> str:
    """Strip parallel translations, preserving unsplit bilingual lyrics."""
    parts = []
    for line in lines:
        # English LRC files often put translation after a slash on the same line.
        split = [s.strip() for s in re.split(r"[/／|｜]", line)]
        if len(split) > 1 and any(_CJK.search(s) for s in split):
            english = [s for s in split if _LATIN.search(s) and not _CJK.search(s)]
            if english:
                line = " / ".join(english)
        else:
            pair = re.fullmatch(r"(.+?)\s*[（(【\[]([^()（）【】\[\]]+)[）)】\]]", line)
            if pair and _LATIN.search(pair[1]) and not _CJK.search(pair[1]) and _CJK.search(pair[2]):
                line = pair[1].strip()
        if line and line not in parts:
            parts.append(line)
    english = [s for s in parts if _LATIN.search(s) and not _CJK.search(s)]
    if english and any(_CJK.search(s) for s in parts):
        parts = english
    return "\n".join(parts)


@dataclass(frozen=True)
class Lyrics:
    times: tuple[int, ...] = ()
    lines: tuple[str, ...] = ()

    def at(self, position_ms: int) -> str:
        index = bisect_right(self.times, position_ms) - 1
        return self.lines[index] if index >= 0 else ""

    @classmethod
    def parse(cls, text: str):
        offsets = _OFFSET.findall(text)
        advance = int(offsets[-1]) if offsets else 0
        timeline = {}
        for raw in text.splitlines():
            stamps = _TIME.findall(raw)
            if not stamps:
                continue
            line = _WORD.sub("", _TIME.sub("", _OFFSET.sub("", raw))).strip()
            for minutes, seconds, fraction in stamps:
                ms = (int(minutes) * 60 + int(seconds)) * 1000 + int(fraction.ljust(3, "0"))
                # Positive LRC offset displays the line earlier.
                lines = timeline.setdefault(ms - advance, [])
                if line and line not in lines:
                    lines.append(line)
        times = tuple(sorted(timeline))
        lines = tuple(original_line(timeline[t]) for t in times)
        if not any(line and not _INSTRUMENTAL.fullmatch(line) for line in lines):
            return cls()
        return cls(times, lines)

    @classmethod
    def read(cls, path: Path | None, embedded: str = ""):
        if path:
            try:
                with path.open("rb") as source:
                    data = source.read(2 * 1024 * 1024)
                codecs = ("utf-16",) if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "gb18030")
                for codec in codecs:
                    try:
                        lyrics = cls.parse(data.decode(codec))
                    except UnicodeError:
                        continue
                    if any(lyrics.lines):
                        return lyrics
                    break
            except OSError:
                pass
        return cls.parse(embedded)
