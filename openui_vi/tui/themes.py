"""Theme presets and appearance tokens (border & text styles) for openui-vi / viframe."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BorderSet:
    tl: str
    tr: str
    bl: str
    br: str
    h: str
    v: str
    lt: str
    rt: str
    tt: str
    bt: str
    x: str


BORDER_SETS: dict[str, BorderSet] = {
    "rounded": BorderSet(
        tl="╭", tr="╮", bl="╰", br="╯",
        h="─", v="│", lt="├", rt="┤", tt="┬", bt="┴", x="┼",
    ),
    "sharp": BorderSet(
        tl="┌", tr="┐", bl="└", br="┘",
        h="─", v="│", lt="├", rt="┤", tt="┬", bt="┴", x="┼",
    ),
}


@dataclass(frozen=True)
class TextStyle:
    name: str
    card_pad_x: int
    card_gap_y: int
    header_prefix: str
    section_gap: int


TEXT_STYLES: dict[str, TextStyle] = {
    "crisp": TextStyle(name="crisp", card_pad_x=1, card_gap_y=0, header_prefix="", section_gap=1),
    "compact": TextStyle(name="compact", card_pad_x=1, card_gap_y=0, header_prefix="", section_gap=0),
    "airy": TextStyle(name="airy", card_pad_x=2, card_gap_y=1, header_prefix="◆ ", section_gap=1),
}


def _fg(r: int, g: int, b: int) -> str:
    return f"\x1b[38;2;{r};{g};{b}m"


def _bg(r: int, g: int, b: int) -> str:
    return f"\x1b[48;2;{r};{g};{b}m"


THEMES: dict[str, dict[str, object]] = {
    "tokyo-night": {
        "FG_TEXT": _fg(192, 202, 245),
        "FG_MUTED": _fg(115, 122, 162),
        "FG_SUBTITLE": _fg(169, 177, 214),
        "FG_HEADER": _fg(224, 232, 255),
        "FG_ACCENT": _fg(122, 162, 247),
        "FG_CYAN": _fg(125, 207, 255),
        "FG_GREEN": _fg(158, 206, 106),
        "FG_YELLOW": _fg(224, 175, 104),
        "FG_RED": _fg(247, 118, 142),
        "FG_ORANGE": _fg(255, 158, 100),
        "FG_BORDER": _fg(65, 72, 104),
        "FG_CARD_BORDER": _fg(86, 95, 137),
        "BG_OUTER": _bg(26, 27, 38),
        "BG_DARK": _bg(26, 27, 38),
        "BG_SURFACE": _bg(36, 40, 59),
        "BG_PRIMARY": _bg(122, 162, 247) + _fg(22, 22, 30),
        "BG_FOCUS": _bg(187, 154, 247) + _fg(22, 22, 30),
        "BG_DANGER": _bg(82, 36, 48) + _fg(247, 118, 142),
        "BG_SUCCESS": _bg(34, 58, 44) + _fg(158, 206, 106),
        "BG_WARN": _bg(68, 52, 32) + _fg(224, 175, 104),
        "BG_INFO": _bg(36, 52, 84) + _fg(122, 162, 247),
        "BG_NEUTRAL": _bg(47, 51, 77) + _fg(192, 202, 245),
        "SERIES_COLORS": [
            _fg(122, 162, 247),
            _fg(158, 206, 106),
            _fg(187, 154, 247),
            _fg(125, 207, 255),
            _fg(224, 175, 104),
            _fg(247, 118, 142),
        ],
    },
    "midnight": {
        "FG_TEXT": _fg(228, 228, 234),
        "FG_MUTED": _fg(130, 136, 152),
        "FG_SUBTITLE": _fg(180, 186, 200),
        "FG_HEADER": _fg(244, 244, 248),
        "FG_ACCENT": _fg(147, 197, 253),
        "FG_CYAN": _fg(147, 197, 253),
        "FG_GREEN": _fg(134, 239, 172),
        "FG_YELLOW": _fg(253, 224, 138),
        "FG_RED": _fg(252, 165, 165),
        "FG_ORANGE": _fg(253, 186, 116),
        "FG_BORDER": _fg(82, 86, 102),
        "FG_CARD_BORDER": _fg(110, 116, 136),
        "BG_OUTER": _bg(13, 16, 23),
        "BG_DARK": _bg(13, 16, 23),
        "BG_SURFACE": _bg(20, 24, 34),
        "BG_PRIMARY": _bg(228, 228, 234) + _fg(18, 19, 24),
        "BG_FOCUS": _bg(228, 228, 234) + _fg(18, 19, 24),
        "BG_DANGER": _bg(127, 29, 29) + _fg(254, 226, 226),
        "BG_SUCCESS": _bg(24, 54, 38) + _fg(134, 239, 172),
        "BG_WARN": _bg(66, 48, 20) + _fg(253, 224, 138),
        "BG_INFO": _bg(28, 44, 68) + _fg(147, 197, 253),
        "BG_NEUTRAL": _bg(42, 45, 56) + _fg(203, 213, 225),
        "SERIES_COLORS": [
            _fg(147, 197, 253),
            _fg(134, 239, 172),
            _fg(253, 224, 138),
            _fg(196, 181, 253),
            _fg(103, 232, 249),
            _fg(252, 165, 165),
        ],
    },
    "catppuccin": {
        "FG_TEXT": _fg(205, 214, 244),
        "FG_MUTED": _fg(127, 132, 156),
        "FG_SUBTITLE": _fg(166, 173, 200),
        "FG_HEADER": _fg(245, 224, 220),
        "FG_ACCENT": _fg(137, 180, 250),
        "FG_CYAN": _fg(148, 226, 213),
        "FG_GREEN": _fg(166, 227, 161),
        "FG_YELLOW": _fg(249, 226, 175),
        "FG_RED": _fg(243, 139, 168),
        "FG_ORANGE": _fg(250, 179, 135),
        "FG_BORDER": _fg(88, 91, 112),
        "FG_CARD_BORDER": _fg(116, 120, 148),
        "BG_OUTER": _bg(30, 30, 46),
        "BG_DARK": _bg(30, 30, 46),
        "BG_SURFACE": _bg(49, 50, 68),
        "BG_PRIMARY": _bg(137, 180, 250) + _fg(30, 30, 46),
        "BG_FOCUS": _bg(203, 166, 247) + _fg(30, 30, 46),
        "BG_DANGER": _bg(94, 42, 60) + _fg(243, 139, 168),
        "BG_SUCCESS": _bg(40, 68, 52) + _fg(166, 227, 161),
        "BG_WARN": _bg(78, 66, 40) + _fg(249, 226, 175),
        "BG_INFO": _bg(42, 58, 88) + _fg(137, 180, 250),
        "BG_NEUTRAL": _bg(69, 71, 90) + _fg(205, 214, 244),
        "SERIES_COLORS": [
            _fg(137, 180, 250),
            _fg(166, 227, 161),
            _fg(203, 166, 247),
            _fg(148, 226, 213),
            _fg(249, 226, 175),
            _fg(243, 139, 168),
        ],
    },
    "gruvbox": {
        "FG_TEXT": _fg(235, 219, 178),
        "FG_MUTED": _fg(146, 131, 116),
        "FG_SUBTITLE": _fg(189, 174, 147),
        "FG_HEADER": _fg(251, 241, 199),
        "FG_ACCENT": _fg(131, 165, 152),
        "FG_CYAN": _fg(142, 192, 124),
        "FG_GREEN": _fg(184, 187, 38),
        "FG_YELLOW": _fg(250, 189, 47),
        "FG_RED": _fg(251, 73, 52),
        "FG_ORANGE": _fg(254, 128, 25),
        "FG_BORDER": _fg(102, 92, 84),
        "FG_CARD_BORDER": _fg(124, 111, 100),
        "BG_OUTER": _bg(29, 32, 33),
        "BG_DARK": _bg(29, 32, 33),
        "BG_SURFACE": _bg(40, 40, 40),
        "BG_PRIMARY": _bg(250, 189, 47) + _fg(29, 32, 33),
        "BG_FOCUS": _bg(131, 165, 152) + _fg(29, 32, 33),
        "BG_DANGER": _bg(92, 32, 28) + _fg(251, 73, 52),
        "BG_SUCCESS": _bg(52, 64, 24) + _fg(184, 187, 38),
        "BG_WARN": _bg(82, 58, 20) + _fg(250, 189, 47),
        "BG_INFO": _bg(42, 58, 56) + _fg(131, 165, 152),
        "BG_NEUTRAL": _bg(60, 56, 54) + _fg(235, 219, 178),
        "SERIES_COLORS": [
            _fg(131, 165, 152),
            _fg(184, 187, 38),
            _fg(250, 189, 47),
            _fg(211, 134, 155),
            _fg(142, 192, 124),
            _fg(254, 128, 25),
        ],
    },
    "nord": {
        "FG_TEXT": _fg(236, 239, 244),
        "FG_MUTED": _fg(129, 141, 164),
        "FG_SUBTITLE": _fg(216, 222, 233),
        "FG_HEADER": _fg(236, 239, 244),
        "FG_ACCENT": _fg(136, 192, 208),
        "FG_CYAN": _fg(143, 188, 187),
        "FG_GREEN": _fg(163, 190, 140),
        "FG_YELLOW": _fg(235, 203, 139),
        "FG_RED": _fg(191, 97, 106),
        "FG_ORANGE": _fg(208, 135, 112),
        "FG_BORDER": _fg(76, 86, 106),
        "FG_CARD_BORDER": _fg(94, 108, 134),
        "BG_OUTER": _bg(46, 52, 64),
        "BG_DARK": _bg(46, 52, 64),
        "BG_SURFACE": _bg(59, 66, 82),
        "BG_PRIMARY": _bg(136, 192, 208) + _fg(46, 52, 64),
        "BG_FOCUS": _bg(129, 161, 193) + _fg(46, 52, 64),
        "BG_DANGER": _bg(82, 44, 52) + _fg(191, 97, 106),
        "BG_SUCCESS": _bg(52, 72, 56) + _fg(163, 190, 140),
        "BG_WARN": _bg(78, 68, 46) + _fg(235, 203, 139),
        "BG_INFO": _bg(48, 66, 86) + _fg(136, 192, 208),
        "BG_NEUTRAL": _bg(67, 76, 94) + _fg(236, 239, 244),
        "SERIES_COLORS": [
            _fg(136, 192, 208),
            _fg(163, 190, 140),
            _fg(180, 142, 173),
            _fg(235, 203, 139),
            _fg(129, 161, 193),
            _fg(191, 97, 106),
        ],
    },
}

THEME_NAMES = tuple(THEMES.keys())
BORDER_STYLE_NAMES = tuple(BORDER_SETS.keys())
TEXT_STYLE_NAMES = tuple(TEXT_STYLES.keys())
