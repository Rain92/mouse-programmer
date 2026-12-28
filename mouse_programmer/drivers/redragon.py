"""Mice with the "0xFFA0" firmware: E-YOOSO X-39, Redragon M908 Impact and their many clones.

The configuration is a small memory that is read and written through feature report 2:

    02 f5 00                               open a session
    02 f2 <addr lo> <addr hi> <n>          read n <= 8 bytes; GET_FEATURE returns
                                           02 08 <addr lo> <addr hi> <n> 00 fa fa <data>
    02 f3 <addr lo> <addr hi> <n> 0 0 0 .. write n <= 8 bytes
    02 f1 02 <mask>                        make written settings take effect
    02 f5 01                               close the session and store what was written

After a write the mouse ignores reads until a new session is opened. When its own buttons change
the profile or DPI stage, it sends the input report 08 01 <profile> or 08 02 <stage>.

Shortcuts with modifiers can be stored in the button (code 8f) or as a macro. On the X-39 Pro
(measured), 8f holds the keys for a fixed 0.3 s however long the button is pressed, so a macro
that lets go sooner is the better choice while there are free slots.

Protocol knowledge: github.com/dokutan/mouse_m908 (GPL-3.0), HallowDance/x39tool (GPL-3.0),
DeoMatiz/x39ctl (MIT), meketreve/x39-linux and Es00bac/UtechSmart-Venus-Pro-Linux (MIT).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from .. import actions
from ..actions import MEDIA_USAGES, OFF, Action
from ..hid import MouseError
from .base import (NO_LEFT_CLICK, SIDE_BUTTONS, Capabilities, Changes, Driver, DpiSettings, DpiStage,
                   Light, LightOptions, MouseState, Snapshot)

PROFILES = (0x40, 0x100, 0x1B0, 0x260, 0x310)
ACTIVE_PROFILE = 0x2C
SETTINGS_SIZE = 0x478

# inside a profile block
STAGE_COUNT, ACTIVE_STAGE, STAGES, STAGE_SIZE = 0x00, 0x02, 0x04, 6
BUTTONS, BUTTON_SIZE, BUTTON_SLOTS, FIRST_SIDE_BUTTON = 0x42, 4, 24, 6

# lighting per profile: 80 <R> <G> <B> <mode> <speed> <mode 2> <brightness>
LIGHT, LIGHT_SIZE = 0x448, 8
LIGHT_SPEEDS, LIGHT_LEVELS = 8, 3  # on the mouse, speed 1 is the fastest

MACROS, MACRO_SIZE = 0x478, 0xC8

KEY, COMBO, MACRO, MEDIA = 0x90, 0x8F, 0x91, 0x8E
_SIMPLE = {
    "left": 0x81, "right": 0x82, "middle": 0x83, "back": 0x84, "forward": 0x85,
    "dpi-cycle": 0x88, "dpi-down": 0x89, "dpi-up": 0x8A, "scroll-up": 0x8B, "scroll-down": 0x8C,
    "profile-next": 0x8D,
}
LEFT_CLICK = bytes([0x81, 0, 0, 0])
_KNOWN_CODES = {0x00, *range(0x81, 0x9F)}

# macro events are 3 bytes: what, argument, 0
KEY_DOWN, KEY_UP, DELAY = 0x84, 0x04, 0x06
COMBO_HOLD = 3  # x 10 ms between pressing and releasing the key


@dataclass(frozen=True)
class Variant:
    """What differs between the mice of this family."""

    macro_slots: int
    native_combos: bool          # understands COMBO
    macro_combos: bool           # store shortcuts as macros, at least while there are free slots
    default_keys: tuple[int, ...]
    other_slots: tuple[tuple[str, int], ...]  # where the other buttons are stored
    fire: bytes = b""            # the front button's triple click, if known
    dpi_step: int = 0            # 0: DPI encoding unknown, so DPI is not offered
    effects: tuple[tuple[str, tuple[int, int]], ...] = ()  # name, (mode, mode 2)
    commits: tuple[int, ...] = (0x10, 0x04, 0x01, 0x02, 0x08)


_X39_EFFECTS = (("off", (0, 3)), ("solid", (1, 1)), ("breathing", (2, 1)), ("blinking", (4, 1)),
                ("rainbow", (3, 1)))
_M908_EFFECTS = (("off", (0, 0)), ("solid", (1, 2)), ("breathing", (1, 4)),
                 ("blinking", (1, 16)), ("rainbow", (1, 8)))
_MAIN = (("left", 0), ("right", 1), ("wheel", 2), ("front", 3), ("dpi-up", 4), ("dpi-down", 5))
_DEFAULT_FUNCTIONS = {
    "left": "left", "right": "right", "wheel": "middle", "front": "fire", "dpi-up": "dpi-up",
    "dpi-down": "dpi-down", "profile": "profile-next", "wheel-up": "scroll-up",
    "wheel-down": "scroll-down",
}
_NUMBER_ROW = (*range(0x1E, 0x28), 0x57, 0x56)
PUYA_X39 = Variant(macro_slots=20, native_combos=True, macro_combos=True, default_keys=_NUMBER_ROW,
                   other_slots=(*_MAIN, ("profile", 18), ("wheel-up", 22), ("wheel-down", 23)),
                   fire=bytes([0x99, 0x81, 3, 10]), dpi_step=50, effects=_X39_EFFECTS,
                   commits=(0x02, 0x10))
HOLTEK_X39 = Variant(macro_slots=20, native_combos=True, macro_combos=False,
                     default_keys=(*range(0x59, 0x63), 0x56, 0x57),
                     other_slots=(*_MAIN, ("profile", 19), ("wheel-up", 22), ("wheel-down", 23)),
                     effects=_X39_EFFECTS)
REDRAGON_M908 = Variant(macro_slots=15, native_combos=True, macro_combos=False,
                        default_keys=_NUMBER_ROW,
                        other_slots=(*_MAIN, ("wheel-up", 18), ("wheel-down", 19)),
                        fire=bytes([0x99, 0x81, 3, 0]), effects=_M908_EFFECTS)
UNKNOWN_CLONE = Variant(macro_slots=15, native_combos=False, macro_combos=True,
                        default_keys=_NUMBER_ROW, other_slots=_MAIN)


def combo_macro(mods: int, key: int) -> bytes:
    """Macro that presses a shortcut once."""
    held = [usage for bit, usage in _MODIFIER_USAGES if mods & bit]
    events = [(KEY_DOWN, u) for u in held] + [(KEY_DOWN, key), (DELAY, COMBO_HOLD), (KEY_UP, key)]
    events += [(KEY_UP, u) for u in reversed(held)]
    return b"".join(bytes([op, arg, 0]) for op, arg in events).ljust(MACRO_SIZE, b"\0")


_MODIFIER_USAGES = tuple((1 << i, 0xE0 + i) for i in range(8))


def parse_combo(macro: bytes) -> tuple[int, int] | None:
    """(mods, key) if the macro just presses and releases one shortcut, else None."""
    down, up = [], []
    for i in range(0, len(macro) - 2, 3):
        op, arg, extra = macro[i:i + 3]
        if op == 0x00:
            break
        if extra or op not in (KEY_DOWN, KEY_UP, DELAY):
            return None
        if op == KEY_DOWN:
            if up:
                return None
            down.append(arg)
        elif op == KEY_UP:
            up.append(arg)
    keys = [u for u in down if u < 0xE0]
    if len(keys) != 1 or down[-1] != keys[0] or sorted(down) != sorted(up):
        return None
    return sum({1 << (u - 0xE0) for u in down if u >= 0xE0}), keys[0]


def encode_dpi(dpi: int, step: int) -> int:
    code = round(dpi / step)
    return code if code <= 320 else 0x8000 | (320 + round((dpi - 320 * step) / (2 * step)) - 0xA0)


def decode_dpi(value: int, step: int) -> int:
    code = (value & 0x7FFF) + 0xA0 if value & 0x8000 else value
    return code * step if code <= 320 else 320 * step + (code - 320) * 2 * step


class RedragonDriver(Driver):
    def __init__(self, transport, variant: Variant, sleep: Callable[[float], None] = time.sleep):
        self._io = transport
        self._variant = variant
        self._sleep = sleep
        self._settings = b""
        self._macros: dict[int, bytes] = {}
        self._slots = (*range(FIRST_SIDE_BUTTON, FIRST_SIDE_BUTTON + SIDE_BUTTONS),
                       *(slot for _name, slot in variant.other_slots))
        others = [name for name, _slot in variant.other_slots]
        self.capabilities = Capabilities(
            modifiers=actions.CTRL | actions.SHIFT | actions.ALT | actions.SUPER | actions.ALTGR,
            functions=tuple(c for c in actions.FUNCTIONS if c in _SIMPLE or c in MEDIA_USAGES
                            or c == "fire" and variant.fire),
            lone_modifier=True,
            other_buttons=tuple(others),
            defaults=(*(actions.shortcut(0, key) for key in variant.default_keys),
                      *(None if name == "front" and not variant.fire
                        else actions.function(_DEFAULT_FUNCTIONS[name]) for name in others)),
            dpi_range=(variant.dpi_step * 2, 16000, variant.dpi_step) if variant.dpi_step else None,
            light=LightOptions(tuple(name for name, _modes in variant.effects), LIGHT_LEVELS,
                               LIGHT_SPEEDS) if variant.effects else None,
        )

    def close(self) -> None:
        self._io.close()

    # --- memory access ---------------------------------------------------------------------

    def _command(self, *data: int) -> None:
        self._io.set_feature(bytes([2, *data]).ljust(16, b"\0"))

    def _open_session(self) -> None:
        self._command(0xF5, 0x00)

    def _read(self, address: int, length: int) -> bytes:
        """Read memory; needs an open session."""
        data = bytearray()
        while len(data) < length:
            data += self._read_chunk(address + len(data), min(8, length - len(data)))
        return bytes(data)

    def _read_chunk(self, address: int, length: int) -> bytes:
        for attempt in range(4):
            if attempt:  # another program may have interrupted the session
                self._sleep(0.01 * attempt)
                self._open_session()
            self._command(0xF2, address & 0xFF, address >> 8, length)
            reply = self._io.get_feature(2, 16)
            # some models set extra bits in the high address byte of the reply
            if (len(reply) == 16 and reply[1] == 0x08 and reply[2] == address & 0xFF
                    and reply[3] & 0x1F == address >> 8 and reply[4] == length):
                return reply[8:8 + length]
        raise MouseError("The mouse gave no usable answer. Is another mouse program running?")

    def _write(self, writes: Iterable[tuple[int, bytes]]) -> None:
        """Write memory in one session and wait until it is stored."""
        self._open_session()
        try:
            for address, data in writes:
                for i in range(0, len(data), 8):
                    chunk, at = data[i:i + 8], address + i
                    self._command(0xF3, at & 0xFF, at >> 8, len(chunk), 0, 0, 0, *chunk)
            for mask in self._variant.commits:
                self._command(0xF1, 0x02, mask)
        finally:
            self._command(0xF5, 0x01)
        self._sleep(0.05)

    def _read_all(self) -> None:
        self._open_session()
        try:
            settings = self._read(0, SETTINGS_SIZE)
            macros = {n: self._read_macro(n) for n in range(self._variant.macro_slots)}
        finally:
            self._command(0xF5, 0x01)
        if not plausible(settings):
            raise MouseError("The mouse answered, but its settings are stored in a way this "
                             "program does not understand. Nothing was changed.")
        self._settings, self._macros = settings, macros

    def _read_macro(self, slot: int) -> bytes:
        """Read a macro up to its end; most slots are empty or short."""
        data = b""
        while len(data) < MACRO_SIZE:
            data += self._read(MACROS + slot * MACRO_SIZE + len(data), 8)
            if any(data[i] in (0x00, 0xFF) for i in range(0, len(data), 3)):
                break
        return data

    # --- decoding --------------------------------------------------------------------------

    def load(self) -> MouseState:
        self._read_all()
        return self._state()

    def poll(self) -> MouseState | None:
        switched = False
        while report := self._io.read_input(0):
            switched |= report[0] == 0x08 and report[1] in (0x01, 0x02)
        if not switched:
            return None
        settings = bytearray(self._settings)
        self._open_session()
        try:
            for at in (ACTIVE_PROFILE, *(base + ACTIVE_STAGE for base in PROFILES)):
                settings[at:at + 1] = self._read(at, 1)
        finally:
            self._command(0xF5, 0x01)
        if not plausible(settings):
            return None
        self._settings = bytes(settings)
        return self._state()

    def _state(self) -> MouseState:
        active = self._settings[ACTIVE_PROFILE]
        return MouseState(
            buttons=tuple(tuple(self._decode_button(_entry(self._settings, p, slot))
                                for slot in self._slots) for p in range(len(PROFILES))),
            active_profile=active if active < len(PROFILES) else 0,
            dpi=tuple(self._decode_dpi(p) for p in range(len(PROFILES)))
            if self._variant.dpi_step else (),
            light=tuple(self._decode_light(p) for p in range(len(PROFILES)))
            if self._variant.effects else (),
        )

    def _decode_button(self, entry: bytes) -> Action:
        code, a, b, c = entry
        if code == 0:
            return OFF
        if code == KEY:
            if 0xE0 <= b <= 0xE7:
                return actions.shortcut(1 << (b - 0xE0), 0)
            return actions.shortcut(0, b)
        if code == COMBO:
            return actions.shortcut(a, b)
        if code == MEDIA and a == 1 and c == 0:
            for name, usage in MEDIA_USAGES.items():
                if usage == b:
                    return actions.function(name)
        if code == MACRO:
            slot = a & 0x3F
            combo = parse_combo(self._macros.get(slot, b""))
            if combo and a < 0x40 and b == 1 and c == 0:
                return actions.shortcut(*combo)
            return actions.unknown(entry, f"Macro {slot + 1}")
        if self._variant.fire and entry == self._variant.fire:
            return actions.function("fire")
        for name, value in _SIMPLE.items():
            if entry == bytes([value, 0, 0, 0]):
                return actions.function(name)
        return actions.unknown(entry, "Special function")

    def _decode_dpi(self, profile: int) -> DpiSettings:
        base = PROFILES[profile]
        stages = []
        for i in range(self._settings[base + STAGE_COUNT]):
            at = base + STAGES + i * STAGE_SIZE
            raw = int.from_bytes(self._settings[at + 1:at + 3], "little")
            stages.append(DpiStage(self._settings[at] != 0, decode_dpi(raw, self._variant.dpi_step)))
        return DpiSettings(tuple(stages), self._settings[base + ACTIVE_STAGE])

    def _decode_light(self, profile: int) -> Light:
        _, red, green, blue, mode, speed, mode2, level = _light(self._settings, profile)
        effect = next((name for name, modes in self._variant.effects
                       if modes == (mode, mode2) or mode == 0 and name == "off"), "")
        return Light(effect, (red, green, blue), min(max(level, 1), LIGHT_LEVELS),
                     LIGHT_SPEEDS + 1 - min(max(speed, 1), LIGHT_SPEEDS))

    # --- changing --------------------------------------------------------------------------

    def snapshot(self) -> Snapshot:
        return {"settings": self._settings.hex(),
                **{f"macro{n}": data.hex() for n, data in self._macros.items()}}

    def apply(self, changes: Changes, backup: Callable[[Snapshot], None]) -> MouseState:
        self._read_all()  # the mouse has buttons that change its settings, so start fresh
        macro_writes, slots = self._plan_macros(changes)
        writes = [(_entry_address(p, self._slots[n]), self._encode_button(action, slots))
                  for (p, n), action in changes.buttons.items()]
        self._keep_left_click(writes)
        for profile, dpi in changes.dpi.items():
            writes += self._encode_dpi(profile, dpi)
        for profile, light in changes.light.items():
            writes.append((LIGHT + profile * LIGHT_SIZE, self._encode_light(profile, light)))
        return self._store(macro_writes, writes, backup)

    def restore(self, snapshot: Snapshot, backup: Callable[[Snapshot], None]) -> MouseState:
        settings = bytes.fromhex(snapshot["settings"])
        if len(settings) != SETTINGS_SIZE or not plausible(settings):
            raise MouseError("This backup is damaged or belongs to a different mouse.")
        self._read_all()
        macro_writes = {}
        for n, current in self._macros.items():
            wanted = bytes.fromhex(snapshot.get(f"macro{n}", ""))
            if wanted and wanted[0] != 0xFF and wanted != current:
                macro_writes[n] = _trim_macro(wanted).ljust(MACRO_SIZE, b"\0")
        fields = [(_entry_address(p, slot), BUTTON_SIZE)
                  for p in range(len(PROFILES)) for slot in self._slots]
        writes = []
        if self._variant.dpi_step:
            for base in PROFILES:
                # The number of stages is not changed by this program, only by others. The stage
                # in use has to be one that exists and is on, or the pointer stops moving.
                count = min(settings[base + STAGE_COUNT], self._settings[base + STAGE_COUNT])
                stages = [base + STAGES + i * STAGE_SIZE for i in range(count)]
                active = settings[base + ACTIVE_STAGE]
                if active >= count:
                    active = next((i for i, at in enumerate(stages) if settings[at]), None)
                if active is not None:
                    writes.append((base + ACTIVE_STAGE, bytes([active])))
                    fields += [(at, 5) for at in stages]
        if self._variant.effects:
            fields += [(LIGHT + p * LIGHT_SIZE, LIGHT_SIZE) for p in range(len(PROFILES))]
        writes += [(at, settings[at:at + size]) for at, size in fields]
        return self._store(macro_writes, writes, backup)

    def _store(self, macro_writes: dict[int, bytes], writes: list[tuple[int, bytes]],
               backup: Callable[[Snapshot], None]) -> MouseState:
        writes = [(at, data) for at, data in writes
                  if self._settings[at:at + len(data)] != data]
        if macro_writes or writes:
            backup(self.snapshot())
            for slot, data in macro_writes.items():
                self._write([(MACROS + slot * MACRO_SIZE, data)])
            if writes:
                self._write(writes)
            self._read_all()
            stored = (all(self._settings[at:at + len(data)] == data for at, data in writes)
                      and all(_trim_macro(self._macros[n]) == _trim_macro(data)
                              for n, data in macro_writes.items()))
            if not stored:
                raise MouseError("The mouse did not store all changes. Please try again; the "
                                 "previous settings are saved as a backup.")
        return self._state()

    def _keep_left_click(self, writes: list[tuple[int, bytes]]) -> None:
        """Refuse to take away the last left click of a profile."""
        settings = bytearray(self._settings)
        for at, data in writes:
            settings[at:at + len(data)] = data
        for profile in range(len(PROFILES)):
            before, after = ({_entry(memory, profile, slot) for slot in self._slots}
                             for memory in (self._settings, bytes(settings)))
            if LEFT_CLICK in before and LEFT_CLICK not in after:
                raise MouseError(NO_LEFT_CLICK)

    def _needs_macro(self, action: Action) -> bool:
        return (action.kind == "keys" and bool(action.mods and action.key)
                and self._variant.macro_combos)

    def _plan_macros(self, changes: Changes) -> tuple[dict[int, bytes], dict[Action, int]]:
        """Choose a macro slot for every shortcut that needs one.

        Slots are shared by all profiles, so equal shortcuts share a slot, and slots that some
        other button still plays are left alone.
        """
        changed = {(p, self._slots[n]) for p, n in changes.buttons}
        in_use = {entry[1] & 0x3F
                  for p in range(len(PROFILES)) for slot in range(BUTTON_SLOTS)
                  if (p, slot) not in changed
                  and (entry := _entry(self._settings, p, slot))[0] == MACRO}
        existing = {}
        for n, data in self._macros.items():
            existing.setdefault(parse_combo(data), n)

        slots: dict[Action, int] = {}
        missing = []
        for action in dict.fromkeys(a for a in changes.buttons.values() if self._needs_macro(a)):
            if (action.mods, action.key) in existing:
                slots[action] = existing[action.mods, action.key]
            else:
                missing.append(action)
        # prefer slots that were never used over ones holding a macro nobody plays
        free = sorted((n for n in self._macros if n not in in_use and n not in slots.values()),
                      key=lambda n: (self._macros[n][0] not in (0x00, 0xFF), n))
        if len(missing) > len(free) and not self._variant.native_combos:
            raise MouseError(f"This mouse can store {self._variant.macro_slots} different "
                             "shortcuts across all profiles, and that limit is reached. "
                             "Use a shortcut you already have, or a single key.")
        writes = {}
        for action, slot in zip(missing, free):
            slots[action] = slot
            writes[slot] = combo_macro(action.mods, action.key)
        return writes, slots

    def _encode_button(self, action: Action, macro_slots: dict[Action, int]) -> bytes:
        if action.kind == "off":
            return bytes(4)
        if action.kind == "function":
            if action.code in MEDIA_USAGES:
                return bytes([MEDIA, 1, MEDIA_USAGES[action.code], 0])
            if action.code == "fire":
                return self._variant.fire
            return bytes([_SIMPLE[action.code], 0, 0, 0])
        if action.kind == "keys":
            if action in macro_slots:
                return bytes([MACRO, macro_slots[action], 1, 0])
            if action.key and action.mods:
                return bytes([COMBO, action.mods, action.key, 0])
            if action.key:
                return bytes([KEY, 0, action.key, 0])
            for bit, usage in _MODIFIER_USAGES:
                if action.mods == bit:
                    return bytes([KEY, 0, usage, 0])
        raise MouseError("This mouse cannot store that assignment.")

    def _encode_dpi(self, profile: int, dpi: DpiSettings) -> list[tuple[int, bytes]]:
        base = PROFILES[profile]
        count = self._settings[base + STAGE_COUNT]
        dpi = dpi.on_mouse_using(self._settings[base + ACTIVE_STAGE])
        # Without a usable stage these mice stop moving the pointer altogether.
        if len(dpi.stages) != count or not 0 <= dpi.active < count \
                or not dpi.stages[dpi.active].enabled:
            raise MouseError("The DPI stage in use must be switched on.")
        low, high, step = self.capabilities.dpi_range
        writes = [(base + ACTIVE_STAGE, bytes([dpi.active]))]
        for i, (stage, old) in enumerate(zip(dpi.stages, self._decode_dpi(profile).stages)):
            at = base + STAGES + i * STAGE_SIZE
            data = self._settings[at + 1:at + 5]
            if stage.dpi != old.dpi:
                value = encode_dpi(min(max(stage.dpi, low), high), step).to_bytes(2, "little")
                data = value + value  # same speed in both directions
            writes.append((at, bytes([stage.enabled]) + data))
        return writes

    def _encode_light(self, profile: int, light: Light) -> bytes:
        """Changes only what differs, so that values set by other software survive."""
        old, data = self._decode_light(profile), bytearray(_light(self._settings, profile))
        data[1:4] = bytes(light.color)
        if light.effect != old.effect:
            data[4], data[6] = dict(self._variant.effects)[light.effect]
        if light.speed != old.speed:
            data[5] = LIGHT_SPEEDS + 1 - light.speed
        if light.brightness != old.brightness or (light.effect != "off" and data[7] == 0):
            data[7] = light.brightness
        return bytes(data)


def _light(settings: bytes, profile: int) -> bytes:
    return settings[LIGHT + profile * LIGHT_SIZE:LIGHT + (profile + 1) * LIGHT_SIZE]


def _entry_address(profile: int, slot: int) -> int:
    return PROFILES[profile] + BUTTONS + slot * BUTTON_SIZE


def _entry(settings: bytes, profile: int, slot: int) -> bytes:
    at = _entry_address(profile, slot)
    return settings[at:at + BUTTON_SIZE]


def _trim_macro(data: bytes) -> bytes:
    """The macro's events without what follows its end."""
    for i in range(0, len(data), 3):
        if data[i] in (0x00, 0xFF):
            return data[:i]
    return data


def plausible(settings: bytes) -> bool:
    """Does this memory look like the layout this driver knows?"""
    for profile, base in enumerate(PROFILES):
        count = settings[base + STAGE_COUNT]
        if not 1 <= count <= 10 or settings[base + ACTIVE_STAGE] >= count:
            return False
        entries = [_entry(settings, profile, slot) for slot in range(18)]
        if any(e[0] not in _KNOWN_CODES for e in entries) or not any(e[0] for e in entries):
            return False
    return True
