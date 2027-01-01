# PinePlayer · Offline music player for Linux

[中文说明](../README.md)

PinePlayer (爱听) plays your own music and displays synchronized LRC lyrics on your desktop. Minimize the player, drag the current line where you want it, and click the text to pause or resume. The interface is in **Simplified Chinese**.

![PinePlayer displaying a single line of Chinese lyrics on a sample desktop background](desktop-lyrics.png)

![The player, local library, favorites and folder controls with fictional tracks](preview.png)

## Run on Ubuntu

Tested on Ubuntu 24.04 with GNOME on X11, Python 3.12, PyQt5 and libVLC 3. Window positioning, always-on-top behavior and global shortcuts may vary on Wayland and other desktops.

Run these commands from a directory you can write to.

```bash
sudo apt update
sudo apt install git python3 python3-pyqt5 python3-pyqt5.qtsvg python3-mutagen \
  libvlc5 vlc-plugin-base ffmpeg libglib2.0-bin fonts-noto-cjk desktop-file-utils
git clone https://github.com/qyhq666/PinePlayer-Linux.git
cd PinePlayer-Linux
sh run.sh
```

1. Place your audio files in `~/Music`. Subfolders are included. For timed lyrics, put `Track.lrc` next to `Track.mp3`. The player also checks for timestamped lyrics in audio tags.
2. Press **F5** to rescan, then click a track. MP3, FLAC, WAV, M4A and OGG playback depends on your VLC plugins.
3. Enable **桌面歌词** (desktop lyrics) and minimize the window. Instrumentals and tracks without timed lyrics show the title.

The repository contains no music or lyric files. Dragging files into the window copies them to the project's `待处理/` staging folder. Move any files you want to play to `~/Music` yourself.

## Controls

| Action | Control |
| --- | --- |
| Play or pause | Space on the player page, or click the floating lyrics |
| Seek five seconds | Left / Right |
| Previous or next track | Ctrl + Left / Right |
| Search the library | Ctrl + F |
| Toggle desktop lyrics | Ctrl + L in the player |
| Change lyric size, spacing, color or orientation | Right-click the lyrics or title bar |
| Change the theme and transparency | Use the palette and overlapping circles in the title bar |
| Favorite or categorize a track | Click the star or plus sign on its row |

A track can belong to multiple virtual folders without creating copies. Removing a favorite or a folder keeps the files. **Confirming a track deletion moves the audio and its matching LRC to the system trash and removes the track from every folder.** Use **曲库管理** (library manager) to preview paired renames.

## Local data

Playback works offline. Back up `~/Music`, the project files `.爱听分类.json` and `.preferences.ini`, and any custom artwork or staged files in `.artwork/` and `待处理/` before moving or replacing your installation.

The bundled fonts are distributed under the SIL Open Font License 1.1. See the [individual font licenses](../assets/fonts/). The project source has no declared license.
