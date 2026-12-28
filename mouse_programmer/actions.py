"""What a mouse button can do, independent of how a particular mouse stores it."""

from __future__ import annotations

from dataclasses import dataclass

# Modifier bits as used by USB HID keyboards.
CTRL, SHIFT, ALT, SUPER, ALTGR = 0x01, 0x02, 0x04, 0x08, 0x40
MODIFIERS = (CTRL, SHIFT, ALT, ALTGR, SUPER)  # display order
# The keys on the right are only met in shortcuts stored by other software. The right Alt key is
# AltGr, a modifier of its own.
RIGHT_HAND = {0x10: CTRL, 0x20: SHIFT, 0x80: SUPER}


def without_sides(mods: int) -> int:
    """`mods` with the left-hand modifiers in place of the right-hand ones."""
    for right, left in RIGHT_HAND.items():
        if mods & right:
            mods = mods & ~right | left
    return mods


@dataclass(frozen=True)
class Action:
    """One button assignment.

    kind "keys":     `mods` + `key` (a HID keyboard usage, i.e. a key *position*);
                     key 0 with a single modifier means "hold that modifier".
    kind "function": `code` names an entry of FUNCTIONS.
    kind "off":      the button does nothing.
    kind "unknown":  something this program does not edit (e.g. a long macro). `raw` keeps
                     the bytes, `code` holds a short description. It is never rewritten.
    """

    kind: str
    mods: int = 0
    key: int = 0
    code: str = ""
    raw: bytes = b""


OFF = Action("off")


def shortcut(mods: int, key: int) -> Action:
    return Action("keys", mods=mods, key=key)


def function(code: str) -> Action:
    if code not in FUNCTIONS:
        raise KeyError(code)
    return Action("function", code=code)


def unknown(raw: bytes, description: str) -> Action:
    return Action("unknown", code=description, raw=bytes(raw))


# code -> label, in the order the editor shows them
FUNCTIONS = {
    "back": "Back",
    "forward": "Forward",
    "left": "Left click",
    "middle": "Middle click",
    "right": "Right click",
    "fire": "Triple click",
    "scroll-up": "Scroll up",
    "scroll-down": "Scroll down",
    "play-pause": "Play / pause",
    "previous-track": "Previous track",
    "next-track": "Next track",
    "volume-down": "Volume down",
    "volume-up": "Volume up",
    "mute": "Mute",
    "dpi-up": "DPI up",
    "dpi-down": "DPI down",
    "dpi-cycle": "Next DPI stage",
    "profile-next": "Next profile",
}

# USB consumer-page usages behind the media functions
MEDIA_USAGES = {
    "play-pause": 0xCD,
    "next-track": 0xB5,
    "previous-track": 0xB6,
    "volume-up": 0xE9,
    "volume-down": 0xEA,
    "mute": 0xE2,
}

# (icon, label, modifiers, character or HID usage). Characters are looked up in the active
# keyboard layout, so "Copy" is Ctrl+C on QWERTZ, Neo, Dvorak, ...
PRESETS = (
    ("copy", "Copy", CTRL, "c"),
    ("cut", "Cut", CTRL, "x"),
    ("paste", "Paste", CTRL, "v"),
    ("undo", "Undo", CTRL, "z"),
    ("redo", "Redo", CTRL | SHIFT, "z"),
    ("select-all", "Select all", CTRL, "a"),
    ("save", "Save", CTRL, "s"),
    ("find", "Find", CTRL, "f"),
    ("screenshot", "Screenshot", 0, 0x46),
    ("new-tab", "New tab", CTRL, "t"),
    ("close-tab", "Close tab", CTRL, "w"),
    ("reopen-tab", "Reopen tab", CTRL | SHIFT, "t"),
    ("next-tab", "Next tab", CTRL, 0x2B),
    ("switch-window", "Switch window", ALT, 0x2B),
    ("close-window", "Close window", ALT, 0x3D),
)
