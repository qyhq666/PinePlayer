#!/usr/bin/python3
"""Create an optional per-user launcher for the current checkout."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent


def escape(value):
    if any(c in value for c in "\n\r\t"):
        raise ValueError("请将项目移到不含换行或制表符的目录。")
    return value.replace("\\", "\\\\")


def executable(path):
    # Desktop entries expand field codes after unquoting the Exec argument.
    arg = "".join("\\" + c if c in '"\x60$\\' else c for c in str(path))
    return '"' + escape(arg.replace("%", "%%")) + '"'


def install():
    data = os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local/share")
    target = Path(data) / "applications" / "pineplayer.desktop"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink() or target.exists():
        if target.is_symlink() and target.resolve() == ROOT / target.name:
            print("已存在指向当前项目的应用菜单入口。")
            return
        if target.is_symlink() or not target.is_file() or "X-PinePlayer-Generated=true" not in target.read_text().splitlines():
            raise SystemExit("已有其他应用入口，已保留。请先检查 " + str(target))
    text = f"""[Desktop Entry]
Type=Application
Name=爱听
GenericName=本地音乐播放器
Comment=播放本地音乐，在桌面显示同步歌词
Exec={executable(ROOT / 'run.sh')}
Icon={escape(str(ROOT / 'assets/icon.svg'))}
Terminal=false
StartupNotify=true
StartupWMClass=PinePlayer
Categories=AudioVideo;Audio;Player;
Keywords=music;pineplayer;aiting;爱听;音乐;本地;播放器;歌词;
X-PinePlayer-Generated=true
"""
    with TemporaryDirectory(dir=target.parent) as temp:
        entry = Path(temp) / target.name
        entry.write_text(text, encoding="utf-8")
        subprocess.run(["desktop-file-validate", str(entry)], check=True)
        entry.replace(target)
    print("已安装爱听应用菜单入口，移动项目后请重新运行此脚本。")


if __name__ == "__main__":
    install()
