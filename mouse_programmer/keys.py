"""Keyboard keys: HID usages, Linux key codes, and labels for the active keyboard layout.

A mouse stores the *position* of a key (its HID usage). Which letter that produces is decided
by the keyboard layout of the desktop, so labels are looked up in the real layout via
libxkbcommon instead of assuming a US keyboard.
"""

from __future__ import annotations

import configparser
import ctypes
import ctypes.util
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import actions

# HID usage -> Linux input key code (same table as the kernel's hid-input.c)
_EVDEV = {}
for _start, _codes in {
    0x04: (30, 48, 46, 32, 18, 33, 34, 35, 23, 36, 37, 38, 50, 49, 24, 25, 16, 19, 31, 20, 22, 47,
           17, 45, 21, 44, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 28, 1, 14, 15, 57, 12, 13, 26, 27, 43),
    0x33: (39, 40, 41, 51, 52, 53, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 87, 88, 99, 70,
           119, 110, 102, 104, 111, 107, 109, 106, 105, 108, 103, 69, 98, 55, 74, 78, 96, 79, 80,
           81, 75, 76, 77, 71, 72, 73, 82, 83, 86, 127),
    0x68: (183, 184, 185, 186, 187, 188, 189, 190, 191, 192, 193, 194),
    0xE0: (29, 42, 56, 125, 97, 54, 100, 126),
}.items():
    for _i, _code in enumerate(_codes):
        _EVDEV[_start + _i] = _code
_FROM_EVDEV = {code: usage for usage, code in _EVDEV.items()}

# Modifier keys as recorded from the keyboard. Left and right Ctrl/Shift/Super are treated alike;
# the right Alt key is AltGr on many layouts and stays separate.
MODIFIER_USAGES = {
    0xE0: actions.CTRL, 0xE1: actions.SHIFT, 0xE2: actions.ALT, 0xE3: actions.SUPER,
    0xE4: actions.CTRL, 0xE5: actions.SHIFT, 0xE6: actions.ALTGR, 0xE7: actions.SUPER,
}
USAGE_OF_MODIFIER = {
    actions.CTRL: 0xE0, actions.SHIFT: 0xE1, actions.ALT: 0xE2, actions.SUPER: 0xE3,
    actions.ALTGR: 0xE6,
}

# Keys whose name does not depend on the layout
_FIXED = {
    0x28: "Enter", 0x29: "Esc", 0x2A: "Backspace", 0x2B: "Tab", 0x2C: "Space", 0x39: "Caps Lock",
    **{0x3A + i: f"F{i + 1}" for i in range(12)},
    0x46: "Print", 0x47: "Scroll Lock", 0x48: "Pause", 0x49: "Insert", 0x4A: "Home",
    0x4B: "Page Up", 0x4C: "Delete", 0x4D: "End", 0x4E: "Page Down", 0x4F: "Right", 0x50: "Left",
    0x51: "Down", 0x52: "Up", 0x53: "Num Lock", 0x54: "Num /", 0x55: "Num *", 0x56: "Num -",
    0x57: "Num +", 0x58: "Num Enter", **{0x59 + i: f"Num {i + 1}" for i in range(9)},
    0x62: "Num 0", 0x63: "Num ,", 0x65: "Menu", **{0x68 + i: f"F{i + 13}" for i in range(12)},
}
_LETTERS = tuple(range(0x04, 0x1E))
_DIGITS = tuple(range(0x1E, 0x28))
_SYMBOLS = (0x2D, 0x2E, 0x2F, 0x30, 0x31, 0x33, 0x34, 0x35, 0x36, 0x37, 0x38, 0x64)
_US = dict(zip(_LETTERS + _DIGITS + _SYMBOLS, "abcdefghijklmnopqrstuvwxyz1234567890-=[]\\;'`,./<"))
US_POSITIONS = {char: usage for usage, char in _US.items()}

_DEAD_KEYS = {
    "dead_circumflex": "^", "dead_acute": "´", "dead_grave": "`", "dead_tilde": "~",
    "dead_diaeresis": "¨", "dead_abovering": "°", "dead_caron": "ˇ", "dead_cedilla": "¸",
}


def usage_from_scancode(native_scan_code: int) -> int | None:
    """HID usage for Qt's nativeScanCode (X11 and Wayland report the Linux key code + 8)."""
    return _FROM_EVDEV.get(native_scan_code - 8)


@dataclass(frozen=True)
class Layout:
    layout: str = "us"
    variant: str = ""


class _RuleNames(ctypes.Structure):
    _fields_ = [(n, ctypes.c_char_p) for n in ("rules", "model", "layout", "variant", "options")]


def _symbols(layout: Layout) -> dict[int, tuple[str, str]]:
    """{usage: (keysym name, unshifted character)} for the layout-dependent keys."""
    name = ctypes.util.find_library("xkbcommon") or "libxkbcommon.so.0"
    try:
        lib = ctypes.CDLL(name)
    except OSError:
        return {}
    for fn, res, args in (
        ("xkb_context_new", ctypes.c_void_p, [ctypes.c_int]),
        ("xkb_context_unref", None, [ctypes.c_void_p]),
        ("xkb_keymap_new_from_names", ctypes.c_void_p,
         [ctypes.c_void_p, ctypes.POINTER(_RuleNames), ctypes.c_int]),
        ("xkb_keymap_unref", None, [ctypes.c_void_p]),
        ("xkb_state_new", ctypes.c_void_p, [ctypes.c_void_p]),
        ("xkb_state_unref", None, [ctypes.c_void_p]),
        ("xkb_state_key_get_one_sym", ctypes.c_uint32, [ctypes.c_void_p, ctypes.c_uint32]),
        ("xkb_keysym_get_name", ctypes.c_int, [ctypes.c_uint32, ctypes.c_char_p, ctypes.c_size_t]),
        ("xkb_keysym_to_utf32", ctypes.c_uint32, [ctypes.c_uint32]),
    ):
        getattr(lib, fn).restype, getattr(lib, fn).argtypes = res, args

    context = lib.xkb_context_new(0)
    if not context:
        return {}
    names = _RuleNames(None, None, layout.layout.encode(), layout.variant.encode(), None)
    keymap = lib.xkb_keymap_new_from_names(context, ctypes.byref(names), 0)
    result = {}
    if keymap:
        state = lib.xkb_state_new(keymap)
        buffer = ctypes.create_string_buffer(64)
        for usage in _LETTERS + _DIGITS + _SYMBOLS + (0x39, 0xE6):
            sym = lib.xkb_state_key_get_one_sym(state, _EVDEV[usage] + 8)
            lib.xkb_keysym_get_name(sym, buffer, len(buffer))
            char = lib.xkb_keysym_to_utf32(sym)
            result[usage] = (buffer.value.decode(), chr(char) if char > 0x20 else "")
        lib.xkb_state_unref(state)
        lib.xkb_keymap_unref(keymap)
    lib.xkb_context_unref(context)
    return result


class Keymap:
    """Names keys the way they are labelled on the user's keyboard."""

    def __init__(self, layout: Layout = Layout()):
        self.layout = layout
        self._symbols = _symbols(layout)
        # Neo and its relatives call their extra shift keys Mod3 and Mod4.
        neo = re.match(r"neo|bone|adnw|koy|noted|mine", layout.variant) is not None
        self._level_names = {
            "ISO_Level3_Shift": "Mod3" if neo else "AltGr",
            "ISO_Level5_Shift": "Mod4" if neo else "Level 5",
        }
        self._by_char = {}
        for usage in _LETTERS + _DIGITS + _SYMBOLS:
            char = self._char(usage)
            if char:
                self._by_char.setdefault(char.lower(), usage)

    def _char(self, usage: int) -> str:
        if usage in self._symbols:
            name, char = self._symbols[usage]
            return char or _DEAD_KEYS.get(name, "")
        return "" if self._symbols else _US.get(usage, "")

    def is_layout_shift(self, usage: int) -> bool:
        """True for keys the layout uses as extra shift levels (Neo's Mod3 on Caps Lock, ...)."""
        return self._symbols.get(usage, ("",))[0] in self._level_names

    def label(self, usage: int) -> str:
        if usage in MODIFIER_USAGES:
            return self.modifier_label(MODIFIER_USAGES[usage])
        name = self._symbols.get(usage, ("", ""))[0]
        if name in self._level_names:
            return self._level_names[name]
        if usage in _FIXED:
            return _FIXED[usage]
        char = self._char(usage)
        if char:
            # "ß".upper() is "SS"; keep such characters as they are
            return char.upper() if len(char.upper()) == 1 else char
        return f"Key {usage:#04x}"

    def modifier_label(self, bit: int) -> str:
        if bit == actions.ALTGR:
            return self._level_names.get(self._symbols.get(0xE6, ("",))[0], "AltGr")
        return {actions.CTRL: "Ctrl", actions.SHIFT: "Shift", actions.ALT: "Alt",
                actions.SUPER: "Super"}[bit]

    def usage_for(self, char: str) -> int | None:
        """The key that types `char` without modifiers, or None if there is no such key."""
        return self._by_char.get(char)

    def caps(self, action: actions.Action) -> list[str]:
        """Key-cap labels of a shortcut, e.g. ["Ctrl", "Shift", "T"]."""
        if action.kind != "keys":
            return []
        caps = [self.modifier_label(b) for b in actions.MODIFIERS if action.mods & b]
        caps += [f"Right {self.modifier_label(left)}" for right, left in actions.RIGHT_HAND.items()
                 if action.mods & right]
        return caps + ([self.label(action.key)] if action.key else [])

    def choices(self) -> list[tuple[int, str]]:
        """All keys offered in the key picker, letters sorted by what they type."""
        letters = sorted((u for u in _LETTERS + _SYMBOLS if self._char(u)),
                         key=lambda u: (not self._char(u).isalpha(), self._char(u)))
        fixed = [u for u in _FIXED if not self.is_layout_shift(u)]
        return [(u, self.label(u)) for u in [*letters, *_DIGITS, *fixed]]


def configured_layouts() -> list[Layout]:
    """The desktop's keyboard layouts, first one first. Falls back to US."""
    env = os.environ
    if env.get("XKB_DEFAULT_LAYOUT"):
        return _pair(env["XKB_DEFAULT_LAYOUT"], env.get("XKB_DEFAULT_VARIANT", ""))
    desktop = env.get("XDG_CURRENT_DESKTOP", "").upper()
    if "KDE" in desktop:
        found = _kde_layouts(Path(env.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "kxkbrc")
        if found:
            return found
    if "GNOME" in desktop and shutil.which("gsettings"):
        found = _gnome_layouts()
        if found:
            return found
    return _system_layouts(Path("/etc/X11/xorg.conf.d/00-keyboard.conf")) or [Layout()]


def _pair(layouts: str, variants: str) -> list[Layout]:
    names, extra = layouts.split(","), variants.split(",")
    return [Layout(n.strip(), extra[i].strip() if i < len(extra) else "")
            for i, n in enumerate(names) if n.strip()]


def _kde_layouts(path: Path) -> list[Layout]:
    config = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        config.read(path, encoding="utf-8")
    except (OSError, configparser.Error):
        return []
    section = config["Layout"] if config.has_section("Layout") else {}
    if section.get("use", "false").lower() != "true":
        return []
    return _pair(section.get("layoutlist", ""), section.get("variantlist", ""))


def _gnome_sources(key: str) -> list[Layout | None]:
    """Input sources in a GNOME setting; None stands for one that is not a keyboard layout."""
    try:
        out = subprocess.run(["gsettings", "get", "org.gnome.desktop.input-sources", key],
                             capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [Layout(*name.split("+", 1)) if kind == "xkb" else None
            for kind, name in re.findall(r"\('([^']+)',\s*'([^']+)'\)", out)]


def _gnome_layouts() -> list[Layout]:
    return [source for source in _gnome_sources("sources") if source]


def gnome_active_index(layouts: list[Layout]) -> int | None:
    """Which of `layouts` GNOME uses now: the most recently used source. None if unknown."""
    if "GNOME" not in os.environ.get("XDG_CURRENT_DESKTOP", "").upper() \
            or not shutil.which("gsettings"):
        return None
    recent = _gnome_sources("mru-sources")
    return layouts.index(recent[0]) if recent and recent[0] in layouts else None


def _system_layouts(path: Path) -> list[Layout]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    options = dict(re.findall(r'Option\s+"(XkbLayout|XkbVariant)"\s+"([^"]*)"', text))
    return _pair(options.get("XkbLayout", ""), options.get("XkbVariant", ""))
