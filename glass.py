"""A cached, translucent glass surface. No screen capture or background polling."""
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (QBrush, QColor, QLinearGradient, QPainter,
                         QPainterPath, QPen, QPixmap, QRadialGradient)
from PyQt5.QtWidgets import QFrame

from theme import theme


def gradient(rect, stops):
    source = QLinearGradient(rect.topLeft(), rect.bottomRight())
    for position, color in stops:
        source.setColorAt(position, QColor(color))
    return source


class Glass(QFrame):
    def __init__(self, inner=False):
        super().__init__()
        self.inner = inner
        self.transparency = 35
        self.texture = None
        self.setAutoFillBackground(False)

    def set_transparency(self, value):
        self.transparency = value
        self.texture = None
        self.update()

    def resizeEvent(self, event):
        self.texture = None
        super().resizeEvent(event)

    def paintEvent(self, event):
        if self.texture is None:
            self.texture = self.render_surface()
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self.texture)

    def render_surface(self):
        ratio = self.devicePixelRatioF()
        image = QPixmap(self.size() * ratio)
        image.setDevicePixelRatio(ratio)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        radius = 19 if self.inner else (0 if self.window().isMaximized() else 25)
        shape = QPainterPath()
        shape.addRoundedRect(box, radius, radius)
        palette = theme()
        if self.inner:
            alpha = int(96 - self.transparency * 0.9)
            surface = gradient(box, [(0, QColor(255, 255, 255, alpha + 40)),
                                     (.52, QColor(255, 255, 255, alpha)),
                                     (1, palette.alpha("tint", alpha + 14))])
            p.fillPath(shape, surface)
            p.setPen(QPen(QColor(255, 255, 255, 148), 1.2))
            p.drawPath(shape)
        else:
            alpha = int(255 * (1 - self.transparency / 100))
            surface = gradient(box, [(0, QColor(255, 255, 255, min(255, alpha + 16))),
                                     (.42, palette.alpha("tint", alpha)),
                                     (.73, palette.alpha("sky", alpha)),
                                     (1, palette.alpha("tint", min(255, alpha + 8)))])
            p.fillPath(shape, surface)
            for origin, reach, tint in [
                (box.topLeft() + QPointF(75, -10), .61, "#70ffffff"),
                (box.bottomLeft() + QPointF(0, -45), .52, palette.alpha("glow", 135)),
                (box.bottomRight(), .73, palette.alpha("sky", 98)),
                (box.topRight(), .49, "#55ffffff"),
            ]:
                glow = QRadialGradient(origin, box.height() * reach)
                color = QColor(tint)
                glow.setColorAt(0, color)
                color.setAlpha(0)
                glow.setColorAt(1, color)
                p.fillPath(shape, glow)
            if radius:
                # Alternate bright and dark edges to keep the rim visible on both light and dark desktops.
                p.setBrush(Qt.NoBrush)
                for inset, thickness, stops in [
                    (0, 1.8, [(0, "#ffffffff"), (.45, "#b0ffffff"), (.7, "#68ffffff"), (1, "#ffffffff")]),
                    (1.6, 1.2, [(0, "#aaffffff"), (.4, palette.alpha("muted", 32)), (.8, palette.alpha("muted", 28)), (1, "#b3ffffff")]),
                    (3.7, 2.7, [(0, "#55ffffff"), (.23, "#12ffffff"), (.7, "#09ffffff"), (1, "#70ffffff")]),
                ]:
                    p.setPen(QPen(QBrush(gradient(box, stops)), thickness))
                    p.drawRoundedRect(box.adjusted(inset, inset, -inset, -inset), radius-inset, radius-inset)
        p.end()
        return image
