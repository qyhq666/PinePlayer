"""Small libVLC 3 audio interface. All player calls happen on the GUI thread."""
from ctypes import CDLL, POINTER, c_char_p, c_int, c_int64, c_void_p
from pathlib import Path
from time import monotonic
import os
import random


def _bind(name, result, *args):
    fn = getattr(_lib, "libvlc_" + name)
    fn.restype, fn.argtypes = result, args
    return fn


_lib = CDLL("libvlc.so.5")
_new = _bind("new", c_void_p, c_int, POINTER(c_char_p))
_release = _bind("release", None, c_void_p)
_open = _bind("media_new_path", c_void_p, c_void_p, c_char_p)
_drop = _bind("media_release", None, c_void_p)
_create = _bind("media_player_new", c_void_p, c_void_p)
_destroy = _bind("media_player_release", None, c_void_p)
_load = _bind("media_player_set_media", None, c_void_p, c_void_p)
_play = _bind("media_player_play", c_int, c_void_p)
_pause = _bind("media_player_set_pause", None, c_void_p, c_int)
_stop = _bind("media_player_stop", None, c_void_p)
_state = _bind("media_player_get_state", c_int, c_void_p)
_get_time = _bind("media_player_get_time", c_int64, c_void_p)
_seek = _bind("media_player_set_time", None, c_void_p, c_int64)
_duration = _bind("media_player_get_length", c_int64, c_void_p)
_volume = _bind("audio_set_volume", c_int, c_void_p, c_int)


class Player:
    IDLE, OPENING, BUFFERING, PLAYING, PAUSED, STOPPED, ENDED, ERROR = range(8)

    def __init__(self, *, silent=False):
        options = [b"--no-video", b"--no-spu", b"--no-osd", b"--no-metadata-network-access",
                   b"--no-media-library", b"--quiet"]
        if silent:
            options.append(b"--aout=dummy")
        self.instance = _new(len(options), (c_char_p * len(options))(*options))
        if not self.instance:
            raise RuntimeError("无法初始化 VLC")
        self.handle = _create(self.instance)
        if not self.handle:
            _release(self.instance)
            raise RuntimeError("无法创建 VLC 播放器")
        self._last_time = -1
        self._updated = 0.0

    def start(self, path: Path):
        self.stop()
        if not path.is_file():
            return False
        media = _open(self.instance, os.fsencode(path))
        if not media:
            return False
        _load(self.handle, media)
        _drop(media)
        return _play(self.handle) == 0

    @property
    def state(self):
        return _state(self.handle)

    @property
    def duration(self):
        return max(0, _duration(self.handle))

    @property
    def position(self):
        # libVLC 3 refreshes its clock in coarse steps. Interpolate briefly between samples.
        ms = max(0, _get_time(self.handle))
        now = monotonic()
        if ms != self._last_time:
            self._last_time, self._updated = ms, now
        if self.state == self.PLAYING and ms:
            ms += min(300, int((now - self._updated) * 1000))
        return ms

    def seek(self, ms):
        self._last_time = -1
        _seek(self.handle, ms)

    def pause(self, paused):
        self._last_time = -1
        _pause(self.handle, int(paused))

    def volume(self, value):
        _volume(self.handle, max(0, min(100, value)))

    def stop(self):
        _stop(self.handle)
        self._last_time = -1

    def close(self):
        if self.handle:
            self.stop()
            _destroy(self.handle)
            _release(self.instance)
            self.handle = None


MODES = ("列表循环", "单曲循环", "随机播放")


def adjacent(paths, current, mode, direction=1, ended=False):
    if current not in paths:
        return paths[0] if paths else None
    if mode == 1 and ended:
        return current
    if mode == 2 and len(paths) > 1:
        return random.choice([path for path in paths if path != current])
    return paths[(paths.index(current) + direction) % len(paths)]
