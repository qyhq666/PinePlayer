# 爱听 PinePlayer · Linux 本地音乐播放器与桌面歌词

**收起播放器，桌面只留一行同步歌词。** 把自己的音乐和同名 LRC 放进 `~/Music`，就能离线播放。歌词可以拖到屏幕任意位置，单击就能暂停或继续。

PinePlayer is an offline music player for Linux with floating desktop lyrics, synced LRC files and a local music library. [English guide](docs/english.md)

[快速开始](#快速开始) · [桌面歌词](#桌面歌词) · [曲库管理](#曲库管理) · [常见问题](#常见问题)

![爱听桌面歌词预览，琥珀金行书横排显示一句示例文字](docs/desktop-lyrics.png)

![爱听播放界面，左侧是封面和播放控制，右侧是按歌手排序的曲库、收藏和分类](docs/preview.png)

*两张图使用同一句演示文字。深色背景用于展示透明歌词，曲目均为虚构。仓库不含歌曲或歌词文件。*

## 快速开始

已在 **Ubuntu 24.04、GNOME X11、Python 3.12、PyQt5 和 libVLC 3** 上验证，界面为中文。Wayland 和其他桌面环境对歌词定位、窗口置顶及全局快捷键的支持可能不同。

在自己有写入权限的目录中打开终端，安装依赖并启动播放器。

```bash
sudo apt update
sudo apt install git python3 python3-pyqt5 python3-pyqt5.qtsvg python3-mutagen \
  libvlc5 vlc-plugin-base ffmpeg libglib2.0-bin fonts-noto-cjk desktop-file-utils
git clone https://github.com/qyhq666/PinePlayer-Linux.git
cd PinePlayer-Linux
sh run.sh
```

也可以[下载 ZIP](https://github.com/qyhq666/PinePlayer-Linux/archive/refs/heads/main.zip)。装好上述依赖后，解压并进入项目目录，运行 `sh run.sh`。

### 播放第一首歌

1. 把音频和同名的 `.lrc` 放在 `~/Music` 下的同一目录。已有子文件夹也会被扫描。
2. 按 **F5** 刷新，单击歌名播放。支持 MP3、FLAC、WAV、M4A、OGG 等格式，实际解码能力取决于本机 VLC 插件。
3. 打开顶部「桌面歌词」，点击最小化按钮。歌词会按时间标签切换，纯音乐或没有可用歌词时显示歌名。

```text
~/Music/
├── 像素花园 - 白桃邮差.mp3
├── 像素花园 - 白桃邮差.lrc
└── 云朵停靠站 - 风铃小队.flac
```

**拖进窗口的文件会复制到项目的 `待处理/`。** 播放器不会自动下载、转码或将它们加入曲库。整理好后再放进 `~/Music`，详见[本地歌曲整理说明](docs/import.md)。

## 桌面歌词

- **单击暂停，按住拖动。** 右键桌面歌词或顶部标题栏，可隐藏歌词、调整颜色和字距、切换横排与竖排，或让歌词移回主屏底部。位置与样式会自动保存。
- **按屏幕调整大小。** 字号可选自动或 32、42、54、68、84 像素，字距可选紧凑、标准、舒展、宽松。竖排长句从右向左换列。
- **简繁中文与英文。** 播放器会为整首歌选择能覆盖歌词汉字的手写字体。英文使用 Kaushan Script，常见的中英对照歌词只显示英文原文，原文件保持不变。
- **歌词来源。** 优先读取同目录下的同名 LRC，找不到可用内容时再尝试音频标签里带时间戳的歌词。

### 配色与封面

顶部调色板提供樱花粉、晴空蓝、薰衣草、蜜桃杏和雾霭蓝灰，旁边的双圆按钮可单独调节玻璃透明度。没有专辑封面时默认显示黑胶唱片。

<details>
<summary>使用自己的透明 PNG 插图</summary>

把主图放在项目内的 `.artwork/jukebox.png`，可选的唱片图放在 `.artwork/disc.png`。也可按配色分别放入 `disc-pink.png`、`disc-blue.png`、`disc-lavender.png`、`disc-peach.png` 和 `disc-dusk.png`，播放器会优先使用对应的唱片图。

添加后重启，在调色板中取消「优先显示专辑封面」即可固定显示插图。

</details>

## 曲库管理

| 想做什么 | 操作与文件变化 |
| --- | --- |
| 找歌和播放 | 默认按歌手、歌名排序，可搜索歌名、歌手或文件名。支持列表循环、单曲循环和随机播放。 |
| 收藏歌曲 | 点击歌曲旁的星星，顶部金色星星可打开收藏夹或返回上次的分类。 |
| 把一首歌加入多个分类 | 点击「＋」勾选分类。分类只记录歌曲位置，音乐文件只保留一份。 |
| 整理分类 | 在「全部歌曲」旁新建分类。右键已选分类可以新建子分类、改名或删除。在分类内右键歌曲选择「移动到分类」，只替换当前归属。 |
| 移出分类 | 取消勾选即可。移出分类、取消收藏或删除分类都保留文件。 |
| 歌曲和歌词一起改名 | 右键歌曲选择「重命名」，或进入「曲库管理」搜索并预览。保存后会更新支持的音频标签、文件名和配对歌词。 |
| 从曲库删除 | **右键删除歌曲并确认，音频和配对 LRC 会一起进入系统回收站，同时从收藏和全部分类移除。** |

## 快捷键与应用菜单

| 操作 | 快捷键 |
| --- | --- |
| 在播放页暂停或继续 | 空格 |
| 快退或快进 5 秒 | ← / → |
| 上一首或下一首 | Ctrl + ← / Ctrl + → |
| 搜索、刷新 | Ctrl + F、F5 |
| 在窗口内切换桌面歌词 | Ctrl + L |
| 导入到待处理目录 | Ctrl + O |
| 在曲库管理中编辑歌名、保存、返回播放页 | F2、Ctrl + S、Esc |

右键顶部标题栏可以置顶或彻底退出。要把爱听添加到当前用户的应用菜单，在项目目录运行以下命令。

```bash
chmod +x run.sh toggle-lyrics
/usr/bin/python3 -B install-desktop.py
realpath toggle-lyrics
```

要在其他窗口里切换歌词，可在 GNOME 的「设置 → 键盘 → 自定义快捷键」中把最后一条命令输出的完整路径绑定到 **Ctrl + Alt + M**。路径含空格时请加双引号。该快捷键只在爱听运行时生效。

## 常见问题

- **列表为空**　检查文件是否在 `~/Music`，切回「全部歌曲」，清空搜索栏并按 F5。
- **桌面只显示歌名**　确认 LRC 与音频同名，且包含 `[00:05.00]` 这样的时间标签。前奏期间会先显示歌名。
- **找不到歌词窗口**　右键标题栏选择「显示桌面歌词」或「歌词移回主屏底部」。
- **启动提示缺少模块**　核对上面的 Ubuntu 依赖。启动脚本使用系统的 `/usr/bin/python3`。

## 本地数据与隐私

播放器离线读取本地文件，不会自动上传歌曲、歌词或播放记录。分享项目目录前请排除下表中的个人数据。

| 位置 | 内容 |
| --- | --- |
| `~/Music/` | 音频、同名歌词和隐藏的 `.爱听改名记录.json` |
| 项目中的 `.爱听分类.json` | 收藏、虚拟分类和相对曲库的歌曲地址 |
| 项目中的 `.preferences.ini` | 音量、窗口、歌词位置、上次播放的歌曲等 |
| 项目中的 `.artwork/` | 仅供本机使用的可选插图 |
| 项目中的 `待处理/` | 尚未入库的本地文件及个人整理说明 |

**更新**　退出播放器，先备份上述数据。Git 用户在项目目录运行 `git pull --ff-only` 即可更新。用 ZIP 更新时，把本地配置、插图和待处理内容恢复到新目录。移动项目后请重新生成启动项。

**卸载**　移除自定义快捷键和应用菜单入口（默认位于 `~/.local/share/applications/pineplayer.desktop`），确认备份后再移除项目目录。无需删除 `~/Music`。

## 开发与测试

`main.py` 连接窗口和播放逻辑，`playback.py` 封装 libVLC，`library.py` 和 `lyrics.py` 负责曲库扫描和歌词解析，`song_groups.py` 与 `rename_ops.py` 管理分类和文件操作。

```bash
QT_QPA_PLATFORM=offscreen /usr/bin/python3 -B -m unittest discover -s tests -v
```

测试使用临时曲库、生成的静音音频和模拟回收站，覆盖播放、歌词排版、配色、封面、收藏、分类、重命名及删除回滚。桌面合成效果和系统快捷键需要在真实桌面会话中体验。

## 字体与许可

[钟齐志莽行书](assets/fonts/zhimangxing-OFL.txt)、[莫大毛笔](assets/fonts/bakudai-OFL.txt)、[霞鹜文楷](assets/fonts/lxgwwenkai-OFL.txt) 和 [Kaushan Script](assets/fonts/kaushanscript-OFL.txt) 均随附 SIL Open Font License 1.1。字体只在应用内加载，后备字体按需启用。PyQt5、libVLC、Mutagen 和 FFmpeg 等依赖由系统安装。项目源码暂未指定许可证。
