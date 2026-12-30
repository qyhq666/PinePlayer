"""Shared glass, control and typography colors for the active window."""
from dataclasses import dataclass
import re

from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QApplication


@dataclass(frozen=True)
class Theme:
    name: str
    ink: str
    muted: str
    accent: str
    deep: str
    bright: str
    tint: str
    glow: str
    sky: str

    def style(self, template):
        return re.sub(r"@([a-z]+)", lambda m: getattr(self, m[1]), template)

    def alpha(self, role, opacity):
        color = QColor(getattr(self, role))
        color.setAlpha(opacity)
        return color


THEMES = {
    "pink": Theme("樱花粉", "#482739", "#795366", "#ac396c", "#862450", "#e76c9d",
                  "#ffe3ef", "#ffb2d2", "#e4d6ff"),
    "blue": Theme("晴空蓝", "#203954", "#506783", "#2369a5", "#144e89", "#519fe2",
                  "#dbf0ff", "#94d6ff", "#cbd6ff"),
    "lavender": Theme("薰衣草", "#342b50", "#675982", "#7550b5", "#57348f", "#a581e2",
                      "#ede4ff", "#c6a9ff", "#f9cfe8"),
    "peach": Theme("蜜桃杏", "#502e29", "#815e52", "#a34c31", "#883a26", "#e88e66",
                   "#ffeadc", "#ffc39d", "#ffcbd6"),
    "dusk": Theme("雾霭蓝灰", "#263648", "#52647a", "#455e85", "#304467", "#7795b8",
                  "#e2e9f3", "#acbed8", "#e8d9f8"),
}
DEFAULT_THEME = "pink"


def theme_key():
    key = QApplication.instance().property("playerTheme")
    return key if key in THEMES else DEFAULT_THEME


def theme():
    return THEMES[theme_key()]
