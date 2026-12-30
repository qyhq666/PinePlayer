"""Album covers and optional private artwork. No network requests or media copies."""
from pathlib import Path

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (QColor, QConicalGradient, QLinearGradient, QPainter, QPainterPath,
                         QPen, QPixmap, QRadialGradient)
from PyQt5.QtWidgets import QWidget

from theme import theme, theme_key

ARTWORK = Path(__file__).resolve().parent / ".artwork"


def _shadow(p, x, y, width, height):
    p.save()
    p.translate(x, y)
    p.scale(width, height)
    gradient = QRadialGradient(QPointF(0, 0), 1)
    gradient.setColorAt(0, theme().alpha("ink", 78))
    gradient.setColorAt(1, Qt.transparent)
    p.setBrush(gradient)
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(0, 0), 1, 1)
    p.restore()


def _vinyl(p):
    """A neutral record for installations without a local illustration."""
    p.save()
    p.translate(160, 155)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#171522"))
    p.drawEllipse(QPointF(0, 4), 135, 135)
    surface = QConicalGradient(QPointF(0, 0), 25)
    for stop, color in [(0, "#242333"), (.13, "#0f0f17"), (.28, "#3c394c"),
                        (.34, "#636176"), (.42, "#222131"), (.58, "#0c0d15"),
                        (.76, "#302f40"), (.84, "#56586e"), (1, "#242333")]:
        surface.setColorAt(stop, QColor(color))
    p.setBrush(surface)
    p.drawEllipse(QPointF(), 135, 135)
    p.setBrush(Qt.NoBrush)
    for i in range(53, 134, 2):
        p.setPen(QPen(QColor(255, 255, 255, 42 if i in (61, 87, 113, 131) else 18), .65))
        p.drawEllipse(QPointF(), i, i)
    label = QLinearGradient(-30, -48, 30, 46)
    label.setColorAt(0, QColor(theme().tint))
    label.setColorAt(1, QColor(theme().bright))
    p.setPen(QPen(QColor("#131422"), 4))
    p.setBrush(label)
    p.drawEllipse(QPointF(), 49, 49)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(theme().alpha("deep", 105), .8))
    p.drawEllipse(QPointF(), 38, 38)
    p.setPen(QPen(QColor(255, 255, 255, 200), 2))
    p.setBrush(QColor("#181922"))
    p.drawEllipse(QPointF(), 6, 6)
    p.restore()


class Cover(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(188, 188)
        self.album = QPixmap()
        self.box = QPixmap(str(ARTWORK / "jukebox.png"))
        self.disc = QPixmap()
        self.use_album = True
        self.refresh_artwork()

    def refresh_artwork(self):
        self.disc = QPixmap(str(ARTWORK / f"disc-{theme_key()}.png"))
        if self.disc.isNull():
            self.disc = QPixmap(str(ARTWORK / "disc.png"))
        self.update()

    def display(self, data=b""):
        self.album = QPixmap()
        if data:
            self.album.loadFromData(data)
        self.update()

    def paintEvent(self, event):
        dim = min(self.width(), self.height())
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.translate((self.width() - dim) / 2, (self.height() - dim) / 2)
        p.scale(dim / 320, dim / 320)
        if self.use_album and not self.album.isNull():
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(0, 0, 320, 320), 16, 16)
            p.setClipPath(clip)
            w, h = self.album.width(), self.album.height()
            side = min(w, h)
            p.drawPixmap(QRectF(0, 0, 320, 320), self.album,
                         QRectF((w - side) / 2, (h - side) / 2, side, side))
            return
        _shadow(p, 160, 294, 133, 18)
        if self.box.isNull():
            _vinyl(p)
            return
        rect = QRectF(3, 9, 278, 278) if not self.disc.isNull() else QRectF(10, 6, 300, 300)
        p.drawPixmap(rect, self.box, QRectF(self.box.rect()))
        if not self.disc.isNull():
            _shadow(p, 237, 284, 76, 11)
            p.drawPixmap(QRectF(150, 131, 168, 168), self.disc, QRectF(self.disc.rect()))
