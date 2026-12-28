"""The interface every mouse driver offers to the rest of the program."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace

from ..actions import Action

SIDE_BUTTONS = 12

# The buttons a mouse can have besides the side buttons, with their names
OTHER_BUTTONS = {
    "left": "left button",
    "right": "right button",
    "wheel": "wheel press",
    "wheel-up": "wheel up",
    "wheel-down": "wheel down",
    "front": "front button",
    "dpi-up": "DPI + button",
    "dpi-down": "DPI \N{MINUS SIGN} button",
    "profile": "profile button",
}

# (profile, button), both counted from 0. Buttons 0 to 11 are the side buttons, followed by those
# in Capabilities.other_buttons.
ButtonKey = tuple[int, int]

NO_LEFT_CLICK = ("One button has to stay the left click in every profile, otherwise you could not "
                 "click anything any more. Nothing was changed.")


@dataclass(frozen=True)
class DpiStage:
    enabled: bool
    dpi: int


@dataclass(frozen=True)
class DpiSettings:
    stages: tuple[DpiStage, ...]
    active: int | None  # None, only in Changes: whichever stage the mouse is using

    def on_mouse_using(self, stage: int) -> DpiSettings:
        """These settings with the stage in use filled in. That one always stays switched on."""
        if self.active is not None or stage >= len(self.stages):
            return self
        stages = [replace(s, enabled=True) if i == stage else s for i, s in enumerate(self.stages)]
        return DpiSettings(tuple(stages), stage)


# effect -> (label, has a colour, has a speed)
EFFECTS = {
    "off": ("Off", False, False),
    "solid": ("Solid", True, False),
    "breathing": ("Breathing", True, True),
    "blinking": ("Blinking", True, True),
    "rainbow": ("Rainbow", False, True),
}


@dataclass(frozen=True)
class Light:
    """Lighting of one profile. Brightness and speed count from 1 (dim, slow) upwards."""

    effect: str  # a key of EFFECTS, or "" for one this program does not know
    color: tuple[int, int, int]
    brightness: int
    speed: int


@dataclass(frozen=True)
class LightOptions:
    effects: tuple[str, ...]
    brightness_levels: int
    speed_levels: int


@dataclass(frozen=True)
class MouseState:
    """What is stored on the mouse right now."""

    buttons: tuple[tuple[Action, ...], ...]  # [profile][button]
    active_profile: int = 0
    dpi: tuple[DpiSettings, ...] = ()        # [profile]; empty if DPI is not supported
    light: tuple[Light, ...] = ()            # [profile]; empty if lighting is not supported


@dataclass
class Changes:
    """What the user wants to be different."""

    buttons: dict[ButtonKey, Action] = field(default_factory=dict)
    dpi: dict[int, DpiSettings] = field(default_factory=dict)
    light: dict[int, Light] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.buttons) + len(self.dpi) + len(self.light)


@dataclass(frozen=True)
class Capabilities:
    modifiers: int                     # modifier bits the mouse can send
    functions: tuple[str, ...]         # codes from actions.FUNCTIONS
    lone_modifier: bool = False        # can a button act as just Ctrl, Shift, ...?
    other_buttons: tuple[str, ...] = ()       # keys of OTHER_BUTTONS
    defaults: tuple[Action | None, ...] = ()  # factory setting of every button, if known
    dpi_range: tuple[int, int, int] | None = None  # minimum, maximum, step
    light: LightOptions | None = None


# A snapshot is plain JSON data: {"region name": "hex bytes"}
Snapshot = dict[str, str]


class Driver:
    capabilities: Capabilities

    def close(self) -> None:
        raise NotImplementedError

    def load(self) -> MouseState:
        """Read the settings from the mouse."""
        raise NotImplementedError

    def poll(self) -> MouseState | None:
        """The new state if buttons on the mouse switched the profile or DPI stage, else None.

        Raises MouseGone if the connection is dead.
        """
        raise NotImplementedError

    def apply(self, changes: Changes, backup: Callable[[Snapshot], None]) -> MouseState:
        """Store `changes` on the mouse, check them by reading back and return the new state.

        `backup` receives the previous settings before anything is written.
        """
        raise NotImplementedError

    def restore(self, snapshot: Snapshot, backup: Callable[[Snapshot], None]) -> MouseState:
        """Bring everything this program can change back to `snapshot`."""
        raise NotImplementedError
