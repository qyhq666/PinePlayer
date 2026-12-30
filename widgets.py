from pathlib import Path
import re
from functools import cmp_to_key, lru_cache

from PyQt5.QtCore import QEvent, QCollator, QLocale, Qt, QRect, QRectF, QSize, QPoint, QPointF, pyqtSignal
from PyQt5.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QIcon, QLinearGradient,
                         QPainter, QPainterPath, QPen, QPixmap, QRawFont, QTransform)
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPushButton,
                             QSlider, QStyle, QStyledItemDelegate, QToolTip, QWidget)

from theme import theme

ASSETS = Path(__file__).resolve().parent / "assets"
ACCENT = "accent"
INK = "ink"
MUTED = "muted"
PATHS = {
    "new_folder": "M2 7V5q0-2 2-2h5l2.4 3H20q2 0 2 2v10q0 2-2 2H4q-2 0-2-2ZM12 10v7m-3.5-3.5h7",
    "edit": "M3 5h10M3 10h7M3 15h4M10 20l1-4L20 7l3 3-9 9-4 1Zm8-11 3 3",
    "back": "m11 5-7 7 7 7M4 12h16",
    "palette": "M12 2a10 10 0 1 0 0 20c2.5 0 3-1.7 2.2-3.1-.9-1.6.1-3.2 1.9-3.2H18c3 0 4-2 4-4.5C22 6 17 2 12 2ZM7 10a.8.8 0 1 1-1.6 0A.8.8 0 0 1 7 10Zm4-4a.8.8 0 1 1-1.6 0A.8.8 0 0 1 11 6Zm5.4.8a.8.8 0 1 1-1.6 0 .8.8 0 0 1 1.6 0Zm2.8 4a.8.8 0 1 1-1.6 0 .8.8 0 0 1 1.6 0Z",
    "glass": "M17 9A7 7 0 1 1 3 9a7 7 0 1 1 14 0M21 15a7 7 0 1 1-14 0 7 7 0 1 1 14 0",
    "prev": "M3 5a1.5 1.5 0 0 1 3 0v14a1.5 1.5 0 0 1-3 0ZM7 12 19 4q2-1 2 1v14q0 2-2 1Z",
    "next": "M18 5a1.5 1.5 0 0 1 3 0v14a1.5 1.5 0 0 1-3 0ZM17 12 5 4Q3 3 3 5v14q0 2 2 1Z",
    "play": "M6 4.8Q6 2 8.5 3.5l12 7q2.5 1.5 0 3l-12 7Q6 22 6 19.2Z",
    "pause": "M5 4H10V20H5ZM14 4H19V20H14Z",
    "folder": "M2 7V5q0-2 2-2h5l2.4 3H20q2 0 2 2v10q0 2-2 2H4q-2 0-2-2ZM2 9h20",
    "star": "M12 2.3l3.05 6.23 6.88 1-4.97 4.84 1.17 6.84L12 18l-6.13 3.21 1.17-6.84-4.97-4.84 6.88-1Z",
    "plus": "M12 4v16M4 12h16",
    "reload": "M21 4v6h-6M3 20v-6h6M20.5 9A9 9 0 0 0 4 8m-.5 7A9 9 0 0 0 20 16",
    "repeat": "m15 2 4 4-4 4M19 6H6a3 3 0 0 0-3 3v3m6 10-4-4 4-4m-4 4h13a3 3 0 0 0 3-3v-3",
    "one": "m15 2 4 4-4 4M19 6H6a3 3 0 0 0-3 3v3m6 10-4-4 4-4m-4 4h13a3 3 0 0 0 3-3v-3M10.5 11l2-1.5v5",
    "shuffle": "M3 6h2c5 0 8 12 13 12h3m-3-3 3 3-3 3M3 18h2q2 0 4.5-3M14.5 9Q17 6 18 6h3m-3-3 3 3-3 3",
    "volume": "M3 9h4l5-4v14l-5-4H3ZM16 9q3 3 0 6m3-9q6 6 0 12",
    "mute": "M3 9h4l5-4v14l-5-4H3ZM17 10l5 5m0-5-5 5",
    "close": "M5 5l14 14m0-14L5 19",
    "max": "M5 5h14v14H5Z",
    "restore": "M5 8h11v11H5ZM8 5h11v11",
    "min": "M4 12h16",
    "search": "M18 10.5A7.5 7.5 0 1 1 3 10.5a7.5 7.5 0 0 1 15 0ZM16 16l5 5",
    "lyrics": "M4 4h16q2 0 2 2v12q0 2-2 2H4q-2 0-2-2V6q0-2 2-2Zm3 6h10m-10 4h6",
    "bars": "M4 10v5M9 5v14m6-12v10m5-7v4",
}


# Use the same pinyin-aware ordering for the playlist, next track and editor.
_collator = QCollator(QLocale(QLocale.Chinese, QLocale.China))
_collator.setNumericMode(True)
_compare = cmp_to_key(_collator.compare)


def artist_order(info):
    artist = info.artist.strip().casefold()
    return not artist, _compare(artist), _compare(info.title.casefold())


def icon(name, color=INK):
    return _icon(name, getattr(theme(), color, color))


@lru_cache(maxsize=160)
def _icon(name, color):
    fill = color if name in ("play", "pause", "prev", "next") else "none"
    stroke = "0" if fill != "none" else "1.75"
    if name == "starred":
        name, fill, color, stroke = "star", "#ffbf31", "#bd720b", "1.5"
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path d="{PATHS[name]}" fill="{fill}" stroke="{color}" stroke-width="{stroke}" '
           'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    pix = QPixmap(80, 80)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    return QIcon(pix)


def font(px, weight=QFont.Normal):
    face = QFont("Noto Sans CJK SC")
    face.setPixelSize(px)
    face.setWeight(weight)
    return face


def set_icon(btn, name, color=INK):
    btn.theme_icon = (name, color)
    btn.setIcon(icon(name, color))


def button(name, tip, slot, *, size=36, glyph=20, color=INK, style="tool", text=""):
    btn = QPushButton(text)
    btn.setObjectName(style)
    if name:
        set_icon(btn, name, color)
        btn.setIconSize(QSize(glyph, glyph))
    if text:
        btn.setFixedHeight(size)
    else:
        btn.setFixedSize(size, size)
    btn.setToolTip(tip)
    btn.setAccessibleName(tip)
    btn.setCursor(Qt.PointingHandCursor)
    btn.setFocusPolicy(Qt.NoFocus)
    btn.clicked.connect(slot)
    return btn


def clock_text(ms):
    seconds = max(0, ms // 1000)
    minutes, seconds = divmod(seconds, 60)
    return f"{minutes}:{seconds:02d}"


class Switch(QPushButton):
    def __init__(self):
        super().__init__("桌面歌词")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(116, 34)
        self.setToolTip("在主屏幕底部显示同步歌词")
        self.setFocusPolicy(Qt.NoFocus)
        self.setObjectName("lyricsSwitch")

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme().accent if self.isChecked() else "#a5a3ae"))
        p.drawRoundedRect(74, 8, 34, 18, 9, 9)
        p.setBrush(Qt.white)
        p.drawEllipse(92 if self.isChecked() else 76, 10, 14, 14)


class Elided(QLabel):
    def __init__(self, style):
        super().__init__()
        self.setObjectName(style)
        self.setMinimumWidth(0)
        self.setTextFormat(Qt.PlainText)
        self.setAlignment(Qt.AlignCenter)

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())

    def setFullText(self, text):
        self._full = text
        self.setToolTip(text)
        self.setText(self.fontMetrics().elidedText(text, Qt.ElideRight, self.width()))

    def resizeEvent(self, event):
        self.setFullText(getattr(self, "_full", ""))


class Slider(QSlider):
    """Paint the whole groove as a seek target. Commit a drag on release."""
    committed = pyqtSignal(int)

    def __init__(self, tooltip, maximum):
        super().__init__(Qt.Horizontal)
        self.setRange(0, maximum)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(18)
        self.setAccessibleName(tooltip)
        self.setToolTip(tooltip)
        self.setFocusPolicy(Qt.NoFocus)

    def _set_at(self, x):
        self.setValue(round((x - 6) * self.maximum() / max(1, self.width() - 12)))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setSliderDown(True)
            self._set_at(event.x())

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self._set_at(event.x())

    def mouseReleaseEvent(self, event):
        if self.isSliderDown():
            self._set_at(event.x())
            self.setSliderDown(False)
            self.committed.emit(self.value())

    def wheelEvent(self, event):
        self.setValue(self.value() + self.singleStep() * (1 if event.angleDelta().y() > 0 else -1))
        self.committed.emit(self.value())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        end = 6 + int((self.width() - 12) * self.value() / max(1, self.maximum()))
        p.setPen(QPen(theme().alpha("muted", 80), 4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(6, 9, self.width() - 6, 9)
        if self.isEnabled():
            p.setPen(QPen(QColor(theme().accent), 4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(6, 9, end, 9)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme().accent))
            r = 6 if self.isSliderDown() or self.underMouse() else 5
            p.drawEllipse(QPoint(end, 9), r, r)


class Volume(QWidget):
    def __init__(self, parent):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self.setObjectName("volumeBox")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 14, 8)
        self.sound = button("volume", "静音 / 恢复", self.mute, size=30, glyph=18)
        layout.addWidget(self.sound)
        self.slider = Slider("音量", 100)
        self.slider.setSingleStep(5)
        self.slider.setFixedWidth(128)
        layout.addWidget(self.slider)
        self.value = QLabel()
        self.value.setFixedWidth(34)
        self.value.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.value)
        self.previous = 70
        self.slider.valueChanged.connect(self.changed)
        self.changed(0)
        self.adjustSize()

    def changed(self, value):
        self.value.setText(str(value))
        set_icon(self.sound, "volume" if value else "mute")

    def mute(self):
        if self.slider.value():
            self.previous = self.slider.value()
            self.slider.setValue(0)
        else:
            self.slider.setValue(self.previous)

    def popup(self, anchor):
        self.move(anchor.mapToGlobal(QPoint(anchor.width() - self.width(), -self.height() - 8)))
        self.show()


PATH_ROLE = Qt.UserRole + 1
STAR_ROLE = Qt.UserRole + 3


class RowActions(QStyledItemDelegate):
    """Paint and hit-test the same two controls in the playlist and manager."""
    starClicked = pyqtSignal(object)
    plusClicked = pyqtSignal(object, QPoint)

    def __init__(self, parent):
        super().__init__(parent)
        self.view = parent
        self.gold = icon("starred")
        self.pressed = self.hover = None
        parent.setMouseTracking(True)
        parent.viewport().installEventFilter(self)

    @staticmethod
    def buttons(rect):
        y = rect.center().y() - 16
        return (QRect(rect.right() - 71, y, 34, 34), QRect(rect.right() - 37, y, 34, 34))

    def paint_buttons(self, painter, rect, index):
        path = index.data(PATH_ROLE)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        for i, area in enumerate(self.buttons(rect)):
            if (path, i) == self.hover:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#ffedc1" if i == 0 else theme().tint))
                painter.drawRoundedRect(area.adjusted(2, 2, -2, -2), 8, 8)
            if i == 0:
                glyph = self.gold if index.data(STAR_ROLE) else icon("star", MUTED)
                glyph.paint(painter, area.adjusted(6, 6, -6, -6))
            else:
                icon("plus", ACCENT).paint(painter, area.adjusted(7, 7, -7, -7))
        painter.restore()

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        self.paint_buttons(painter, option.rect, index)

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.Leave:
            self.hover = None
            obj.update()
        if kind not in (QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.MouseButtonRelease,
                        QEvent.MouseButtonDblClick, QEvent.ToolTip):
            return False
        index = self.view.indexAt(event.pos())
        path = index.data(PATH_ROLE)
        hit = None
        if path:
            for i, rect in enumerate(self.buttons(self.view.visualRect(index))):
                if rect.contains(event.pos()):
                    hit = (path, i)
                    break
        if kind == QEvent.MouseMove:
            if hit != self.hover:
                self.hover = hit
                obj.update()
            return False
        if kind == QEvent.ToolTip:
            if hit:
                tip = "加入或移出文件夹" if i else ("取消收藏" if index.data(STAR_ROLE) else "加入收藏夹")
                QToolTip.showText(event.globalPos(), tip, obj, rect)
                return True
            return False
        if event.button() != Qt.LeftButton:
            return False
        if kind in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            self.pressed = hit
            return bool(hit)
        pressed, self.pressed = self.pressed, None
        if hit and pressed == hit:
            if i == 0:
                self.starClicked.emit(path)
            else:
                self.plusClicked.emit(path, obj.mapToGlobal(rect.bottomLeft()))
        return bool(pressed or hit)


class SongDelegate(RowActions):
    def __init__(self, parent):
        super().__init__(parent)
        self.disc = QIcon(str(ASSETS / "icon.svg"))

    def sizeHint(self, option, index):
        return QSize(200, 74)

    def paint(self, painter, option, index):
        info, has_lyrics, active, playing = index.data(Qt.UserRole)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = option.rect.adjusted(0, 2, -2, -2)
        hover = option.state & QStyle.State_MouseOver
        if active or hover or option.state & QStyle.State_Selected:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#afffffff" if active else "#65ffffff"))
            painter.drawRoundedRect(rect, 10, 10)
        painter.setPen(QColor(theme().muted))
        painter.setFont(font(14))
        number = QRect(rect.left() + 5, rect.top(), 38, rect.height())
        if active and playing:
            self.disc.paint(painter, number.adjusted(6, 22, -6, -22))
        elif active or hover:
            icon("play", ACCENT).paint(painter, number.adjusted(9, 21, -9, -21))
        else:
            painter.drawText(number, Qt.AlignCenter, str(index.data(Qt.UserRole + 2) or index.row() + 1).zfill(2))
        self.paint_buttons(painter, option.rect, index)
        right = rect.right() - 81
        painter.drawText(QRect(right - 58, rect.top(), 58, rect.height()),
                         Qt.AlignVCenter | Qt.AlignRight, clock_text(info.duration) if info.duration else "–:––")
        if has_lyrics:
            badge = QRect(right - 94, rect.center().y() - 9, 34, 19)
            painter.setPen(theme().alpha("accent", 158))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(badge, 4, 4)
            painter.setPen(QColor(theme().accent))
            painter.setFont(font(10, QFont.Medium))
            painter.drawText(badge, Qt.AlignCenter, "LRC")
        x = rect.left() + 49
        width = right - x - (106 if has_lyrics else 65)
        painter.setFont(font(19, QFont.Medium))
        painter.setPen(QColor(theme().accent if active else theme().ink))
        title = painter.fontMetrics().elidedText(info.title, Qt.ElideRight, width)
        painter.drawText(QRect(x, rect.top() + (5 if info.artist else 19), width, 32), Qt.AlignVCenter, title)
        if info.artist:
            painter.setFont(font(15))
            painter.setPen(QColor(theme().muted))
            artist = painter.fontMetrics().elidedText(info.artist, Qt.ElideRight, width)
            painter.drawText(QRect(x, rect.top() + 37, width, 26), Qt.AlignVCenter, artist)
        painter.restore()


LYRIC_COLORS = {
    "琥珀金": ("#ffdb77", "#ff9c46"),
    "蜜桃橙": ("#ffbc79", "#ff7656"),
    "珊瑚粉": ("#ffb4a1", "#ff7182"),
}


LYRIC_SIZES = {"自动": 0, "小号 · 32": 32, "标准 · 42": 42, "大号 · 54": 54, "特大 · 68": 68, "超大 · 84": 84}
LYRIC_SPACING = {"紧凑": -.055, "标准": 0, "舒展": .10, "宽松": .22}
BRUSH_FONTS = ("Zhi Mang Xing", "Bakudai", "LXGW WenKai")
FONT_FILES = dict(zip(BRUSH_FONTS, ("ZhiMangXing-Regular.ttf", "Bakudai-Regular.ttf",
                                    "LXGWWenKai-Regular.ttf")))
FONT_FILES["Kaushan Script"] = "KaushanScript-Regular.ttf"
HAN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\U00020000-\U000323af]")


@lru_cache(maxsize=4)
def _load_face(name):
    # Large typefaces are opened only when a recording needs them.
    font_id = QFontDatabase.addApplicationFont(str(ASSETS / "fonts" / FONT_FILES[name]))
    if font_id < 0:
        return QRawFont()
    face = QFont(name)
    face.setPixelSize(48)
    return QRawFont.fromFont(face)


def register_fonts():
    _load_face(BRUSH_FONTS[0])
    _load_face("Kaushan Script")


def brush_for(text, preferred=None):
    """Use one face for every Han character, including across vertical columns."""
    chars = set(HAN.findall(text))
    if not chars:
        return preferred or BRUSH_FONTS[0]
    for name in dict.fromkeys((preferred, *BRUSH_FONTS)):
        if name is None:
            continue
        raw = _load_face(name)
        if raw.isValid() and all(raw.supportsCharacter(ord(c)) for c in chars):
            return name
    return BRUSH_FONTS[-1]


def lyric_path(text, size, spacing=0, family=None):
    """Shape Latin words as runs and keep CJK spacing proportional to the size."""
    family = family or brush_for(text)
    path = QPainterPath()
    x = 0
    for run in re.findall(r"[\x20-\x7e\u00a0-\u024f\u2018-\u201d]+|[^\x20-\x7e\u00a0-\u024f\u2018-\u201d]+", text):
        latin = ord(run[0]) < 0x250 or 0x2018 <= ord(run[0]) <= 0x201d
        face = QFont("Kaushan Script" if latin else family)
        face.setPixelSize(round(size * .86) if latin else size)
        if spacing:
            face.setLetterSpacing(QFont.AbsoluteSpacing, size * spacing * (.5 if latin else 1))
        metrics = QFontMetricsF(face)
        path.addText(x, -metrics.descent() * .15, face, run)
        x += metrics.horizontalAdvance(run)
    return path


def vertical_path(text, size, max_height, max_width, spacing=0, family=None):
    """Keep the selected size and wrap upright characters into columns from right to left."""
    family = family or brush_for(text)
    pitch = 1.14 + spacing
    units = re.findall(r"[a-zA-ZÀ-ɏ0-9]+(?:[’'‐-][a-zA-ZÀ-ɏ0-9]+)*|[^\s]", text)
    if not units:
        return QPainterPath()
    if len(units) > 512:
        units = units[:511] + ["…"]
    per_column = max(1, int(max_height / (size * pitch)))
    result = QPainterPath()
    right = 0
    for start in range(0, len(units), per_column):
        rows = [lyric_path(unit, size, spacing, family) for unit in units[start:start + per_column]]
        width = max(row.boundingRect().width() for row in rows)
        for j, row in enumerate(rows):
            center = row.boundingRect().center()
            result.addPath(row.translated(right - width / 2 - center.x(),
                                           j * size * pitch - center.y()))
        right -= width + size * .35
    bounds = result.boundingRect()
    scale = min(1., max_width / max(1, bounds.width()), max_height / max(1, bounds.height()))
    if scale < 1:
        return QTransform.fromScale(scale, scale).map(result)
    return result


class LyricsBar(QWidget):
    """Clickable lyrics without moving keyboard focus away from the active app."""
    clicked = pyqtSignal()

    def __init__(self, settings=None):
        flags = (Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                 Qt.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.setWindowTitle("爱听 · 桌面歌词")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_QuitOnClose, False)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("单击暂停或继续，按住拖动歌词")
        self.settings = settings
        self.track_family = None
        self.family = BRUSH_FONTS[0]
        self.size_name = self._choice("lyricSize", LYRIC_SIZES, "自动")
        self.spacing_name = self._choice("lyricSpacing", LYRIC_SPACING, "标准")
        self.vertical = settings.value("verticalLyrics", False, type=bool) if settings else False
        self.screen_name = settings.value("lyricScreen", "", type=str) if settings else ""
        self.anchor = settings.value("lyricAnchor") if settings else None
        if not isinstance(self.anchor, QPointF):
            self.anchor = None
        self.press_at = None
        self.dragging = False
        self.line = ""
        self.color = "琥珀金"
        self.glyphs = QPainterPath()
        self.screen_ref = None
        app = QApplication.instance()
        app.primaryScreenChanged.connect(self._select_screen)
        app.screenAdded.connect(self._select_screen)
        app.screenRemoved.connect(self._select_screen)
        self._select_screen()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.press_at = event.globalPos()
            self.center_before_drag = self.geometry().center()
            self.dragging = False
            event.accept()

    def mouseMoveEvent(self, event):
        if self.press_at is not None:
            self._drag_to(event.globalPos())

    def _drag_to(self, pos):
        delta = pos - self.press_at
        if not self.dragging and delta.manhattanLength() < QApplication.startDragDistance():
            return
        self.dragging = True
        self.setCursor(Qt.ClosedHandCursor)
        screen = QApplication.screenAt(pos) or self.screen_ref
        if not screen:
            return
        area = screen.availableGeometry()
        center = self.center_before_drag + delta
        self.screen_name = screen.name()
        # A relative center remains stable across lyric lengths and resolution changes.
        self.anchor = QPointF(
            max(0., min(1., (center.x() - area.x()) / max(1, area.width() - 1))),
            max(0., min(1., (center.y() - area.y()) / max(1, area.height() - 1))))
        if self.screen_ref != screen:
            self._select_screen()
        else:
            self._position(area, self.width(), self.height())

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or self.press_at is None:
            return
        self._drag_to(event.globalPos())
        self.press_at = None
        self.setCursor(Qt.PointingHandCursor)
        if self.dragging:
            self.dragging = False
            if self.settings:
                self.settings.setValue("lyricScreen", self.screen_name)
                self.settings.setValue("lyricAnchor", self.anchor)
                self.settings.sync()
        elif self.rect().contains(event.pos()):
            self.clicked.emit()

    def _choice(self, key, options, default):
        value = self.settings.value(key, default, type=str) if self.settings else default
        return value if value in options else default

    def set_size(self, name):
        self.size_name = name
        if self.settings:
            self.settings.setValue("lyricSize", name)
        self.place()

    def set_spacing(self, name):
        self.spacing_name = name
        if self.settings:
            self.settings.setValue("lyricSpacing", name)
        self.place()

    def set_track_text(self, lines):
        family = brush_for("".join(lines)) if lines else None
        if self.track_family != family:
            self.track_family = family
            self.place()

    def set_vertical(self, value):
        self.vertical = bool(value)
        if self.settings:
            self.settings.setValue("verticalLyrics", self.vertical)
        self.place()

    def reset_position(self):
        self.anchor = None
        self.screen_name = ""
        if self.settings:
            self.settings.remove("lyricScreen")
            self.settings.remove("lyricAnchor")
        self._select_screen()

    def _select_screen(self, *_):
        screen = next((s for s in QApplication.screens() if s.name() == self.screen_name),
                      QApplication.primaryScreen())
        if self.screen_ref is not screen:
            if self.screen_ref is not None:
                try:
                    self.screen_ref.availableGeometryChanged.disconnect(self.place)
                except (RuntimeError, TypeError):
                    pass
            self.screen_ref = screen
            if screen:
                screen.availableGeometryChanged.connect(self.place)
        self.place()

    def _position(self, area, width, height):
        if self.anchor is not None and self.screen_name == self.screen_ref.name():
            x = area.left() + round(self.anchor.x() * (area.width() - 1)) - (width - 1) // 2
            y = area.top() + round(self.anchor.y() * (area.height() - 1)) - (height - 1) // 2
        else:
            x = area.left() + (area.width() - width) // 2
            y = area.bottom() + 1 - height - 64
        x = max(area.left(), min(x, area.right() + 1 - width))
        y = max(area.top(), min(y, area.bottom() + 1 - height))
        self.setGeometry(x, y, width, height)

    def display(self, text):
        if not text:
            self.line = ""
            self.press_at = None
            self.dragging = False
            self.setCursor(Qt.PointingHandCursor)
            self.hide()
            return
        if self.line != text or not self.isVisible():
            self.line = text
            self.place()
            self.show()
            self.update()

    def place(self):
        if not self.line or not self.screen_ref:
            return
        area = self.screen_ref.availableGeometry()
        max_width = max(200, int(area.width() * 0.91) - 28)
        px = LYRIC_SIZES[self.size_name] or min(54, max(38, round(area.height() / 32)))
        spacing = LYRIC_SPACING[self.spacing_name]
        self.family = brush_for(self.line, self.track_family)
        lines = self.line.splitlines()
        self.text = "   /   ".join(lines)
        if self.vertical:
            outline = vertical_path(self.text, px, int(area.height() * .86), max_width, spacing, self.family)
        else:
            outline = lyric_path(self.text, px, spacing, self.family)
        if not self.vertical and len(lines) > 1 and outline.boundingRect().width() > max_width:
            self.text = lines[0]
            outline = lyric_path(self.text, px, spacing, self.family)
        if not self.vertical and outline.boundingRect().width() > max_width:
            px = max(25, int(px * max_width / outline.boundingRect().width()))
            outline = lyric_path(self.text, px, spacing, self.family)
            if outline.boundingRect().width() > max_width:
                lo, hi = 0, len(self.text)
                while lo + 1 < hi:
                    mid = (lo + hi) // 2
                    if lyric_path(self.text[:mid] + "…", px, spacing, self.family).boundingRect().width() <= max_width:
                        lo = mid
                    else:
                        hi = mid
                self.text = self.text[:lo] + "…"
                outline = lyric_path(self.text, px, spacing, self.family)
        bounds = outline.boundingRect()
        height = max(px + 14, int(bounds.height()) + 16)
        self.glyphs = outline.translated(10 - bounds.left(), height / 2 - bounds.center().y())
        width = int(bounds.width()) + 21
        self._position(area, width, height)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        top, bottom = LYRIC_COLORS[self.color]
        bounds = self.glyphs.boundingRect()
        brush = QLinearGradient(bounds.topLeft(), bounds.bottomLeft())
        brush.setColorAt(0, QColor(top))
        brush.setColorAt(1, QColor(bottom))
        p.fillPath(self.glyphs, brush)
