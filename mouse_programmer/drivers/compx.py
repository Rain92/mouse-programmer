"""Mice with an Areson/Compx controller: UtechSmart Venus Pro, Redragon M913, E-YOOSO X-33.

Requests are 17-byte feature reports (ID 8), answers arrive as input reports (ID 9):

    <id> <command> 00 <addr hi> <addr lo> <n> <up to 10 data bytes> <checksum>

All bytes of a report add up to 0x55 (mod 256), and so do the records in the mouse's memory.
Button i has a 4-byte record at 0x60 + 4*i; keyboard shortcuts and media keys keep their
key events in a 32-byte block at 0x100 + 32*i. Lighting is at 0x54: <R> <G> <B> <checksum>
<effect> <checksum> <brightness> <checksum> <speed, 1 = fastest> <checksum>.

Protocol knowledge: Es00bac/UtechSmart-Venus-Pro-Linux-MMO-Mouse-Utility (MIT),
dokutan/mouse_m908 (GPL-3.0) and Antonio "MrPurple666"'s write-up on the E-YOOSO X-33.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable

from .. import actions
from ..actions import MEDIA_USAGES, OFF, Action
from ..hid import MouseError, MouseGone
from .base import (NO_LEFT_CLICK, SIDE_BUTTONS, Capabilities, Changes, Driver, Light, LightOptions,
                   MouseState, Snapshot)

CHALLENGE, NOTIFY, READY, WRITE, READ = 0x01, 0x02, 0x03, 0x07, 0x08

RECORDS, RECORD_SIZE, RECORD_COUNT = 0x60, 4, 16
EVENTS, EVENTS_SIZE = 0x100, 0x20
OTHER_INDEX = {"left": 7, "right": 6, "wheel": 10, "front": 11}  # the DPI buttons are fixed
BUTTON_INDEX = (0, 1, 2, 3, 4, 5, 8, 9, 12, 13, 14, 15, *OTHER_INDEX.values())

LIGHT, LIGHT_SIZE = 0x54, 10
LIGHT_EFFECTS = {"off": 0, "solid": 1, "breathing": 2, "rainbow": 3}
LIGHT_SPEEDS, LIGHT_LEVELS = 5, (30, 90, 150, 200, 255)

R_OFF, R_MOUSE, R_DPI, R_KEYS, R_MACRO = 0x00, 0x01, 0x02, 0x05, 0x06
_RECORDS = {
    "left": (R_MOUSE, 1), "right": (R_MOUSE, 2), "middle": (R_MOUSE, 4), "back": (R_MOUSE, 8),
    "forward": (R_MOUSE, 16), "dpi-cycle": (R_DPI, 1), "dpi-up": (R_DPI, 2), "dpi-down": (R_DPI, 3),
}
MOD_DOWN, MOD_UP, KEY_DOWN, KEY_UP, MEDIA_DOWN, MEDIA_UP = 0x80, 0x40, 0x81, 0x41, 0x82, 0x42


def with_checksum(data: bytes) -> bytes:
    return data + bytes([(0x55 - sum(data)) & 0xFF])


def checksum_ok(data: bytes) -> bool:
    return sum(data) & 0xFF == 0x55


def request(command: int, address: int = 0, length: int = 0, data: bytes = b"") -> bytes:
    head = bytes([8, command, 0, address >> 8, address & 0xFF, length or len(data)])
    return with_checksum((head + data).ljust(16, b"\0"))


def encode_events(action: Action) -> bytes:
    """Key-event block of a shortcut or media key."""
    if action.kind == "function":
        usage = MEDIA_USAGES[action.code]
        events = [(MEDIA_DOWN, usage), (MEDIA_UP, usage)]
    else:
        # one event per modifier; the mouse does not accept a combined mask
        held = [bit for bit in (1, 2, 4, 8) if action.mods & bit]
        events = [(MOD_DOWN, b) for b in held] + [(KEY_DOWN, action.key)]
        events += [(MOD_UP, b) for b in held] + [(KEY_UP, action.key)]
    body = b"".join(bytes([op, arg, 0]) for op, arg in events)
    return with_checksum(bytes([len(events)]) + body)


def decode_events(block: bytes) -> Action | None:
    count = block[0]
    size = 1 + 3 * count
    if not 1 <= count <= 10 or not checksum_ok(block[:size + 1]):
        return None
    events = [tuple(block[i:i + 3]) for i in range(1, size, 3)]
    if len(events) == 2 and events[0][0] == MEDIA_DOWN and events[0][2] == 0:
        for name, usage in MEDIA_USAGES.items():
            if usage == events[0][1]:
                return actions.function(name)
        return None
    if any(e[2] for e in events) or {e[0] for e in events} - {MOD_DOWN, MOD_UP, KEY_DOWN, KEY_UP}:
        return None
    keys = [e[1] for e in events if e[0] == KEY_DOWN]
    mods = sum({e[1] for e in events if e[0] == MOD_DOWN})
    return actions.shortcut(mods, keys[0]) if len(keys) == 1 else None


class CompxDriver(Driver):
    def __init__(self, transport, sleep: Callable[[float], None] = time.sleep):
        self._io = transport
        self._sleep = sleep
        self._records = b""
        self._events: dict[int, bytes] = {}
        self._light = b""
        self.capabilities = Capabilities(
            modifiers=actions.CTRL | actions.SHIFT | actions.ALT | actions.SUPER,
            functions=tuple(c for c in actions.FUNCTIONS if c in _RECORDS or c in MEDIA_USAGES),
            other_buttons=tuple(OTHER_INDEX),
            light=LightOptions(tuple(LIGHT_EFFECTS), len(LIGHT_LEVELS), LIGHT_SPEEDS),
        )

    def close(self) -> None:
        self._io.close()

    # --- memory access ---------------------------------------------------------------------

    def _exchange(self, report: bytes, attempts: int = 3) -> bytes:
        """Send a request and return the data bytes of its answer."""
        for _attempt in range(attempts):
            while self._io.read_input(0):
                pass  # drop stale reports
            self._io.set_feature(report)
            deadline = time.monotonic() + 0.4
            while (left := deadline - time.monotonic()) > 0:
                reply = self._io.read_input(left)
                if (len(reply) == 17 and reply[0] == 9 and reply[1] == report[1]
                        and checksum_ok(reply)
                        and (report[1] not in (READ, WRITE) or reply[3:5] == report[3:5])):
                    return reply[6:6 + min(reply[5], 10)]
        raise MouseGone("The mouse does not answer. If it is wireless, move it to wake it up "
                        "and try again.")

    def _start(self) -> None:
        if self._exchange(request(READY)) != b"\x01":
            raise MouseError("The mouse is busy. Please try again in a moment.")
        a, b, c, d = challenge = bytes(random.randint(1, 100) for _ in range(4))
        expected = bytes(x & 0xFF for x in (a + b + 5, 2 * b + c, 3 * c + d, 4 * d + a))
        if self._exchange(request(CHALLENGE, data=challenge)) != expected:
            raise MouseError("This mouse uses a protocol this program does not understand. "
                             "Nothing was changed.")
        self._exchange(request(NOTIFY, data=b"\x01"))

    def _read(self, address: int, length: int) -> bytes:
        data = b""
        while len(data) < length:
            size = min(10, length - len(data))
            chunk = self._exchange(request(READ, address + len(data), size))
            if len(chunk) != size:
                raise MouseError("The mouse sent an incomplete answer. Please try again.")
            data += chunk
        return data

    def _write(self, address: int, data: bytes) -> None:
        for i in range(0, len(data), 10):
            self._exchange(request(WRITE, address + i, data=data[i:i + 10]))
            self._sleep(0.05)  # faster writes are confirmed but may not take effect

    def _read_all(self) -> None:
        self._start()
        records = self._read(RECORDS, RECORD_SIZE * RECORD_COUNT)
        if any(not checksum_ok(records[i * 4:i * 4 + 4]) for i in BUTTON_INDEX):
            raise MouseError("The mouse answered, but its settings are stored in a way this "
                             "program does not understand. Nothing was changed.")
        self._records = records
        self._light = self._read(LIGHT, LIGHT_SIZE)
        self._events = {i: self._read(EVENTS + i * EVENTS_SIZE, EVENTS_SIZE)
                        for i in BUTTON_INDEX if records[i * 4] == R_KEYS}

    # --- reading and changing ----------------------------------------------------------------

    def load(self) -> MouseState:
        self._read_all()
        return self._state()

    def poll(self) -> None:
        # nothing to follow, but reading shows whether the connection is still alive
        while self._io.read_input(0):
            pass

    def _state(self) -> MouseState:
        return MouseState(buttons=(tuple(self._decode(i) for i in BUTTON_INDEX),),
                          light=(self._decode_light(),))

    def _decode_light(self) -> Light:
        red, green, blue, _, effect, _, level, _, speed, _ = self._light
        name = next((n for n, value in LIGHT_EFFECTS.items() if value == effect), "")
        nearest = min(range(len(LIGHT_LEVELS)), key=lambda i: abs(LIGHT_LEVELS[i] - level))
        return Light(name, (red, green, blue), nearest + 1,
                     LIGHT_SPEEDS + 1 - min(max(speed, 1), LIGHT_SPEEDS))

    def _encode_light(self, light: Light) -> bytes:
        old, data = self._decode_light(), self._light
        effect = data[4] if light.effect == old.effect else LIGHT_EFFECTS[light.effect]
        level = data[6] if light.brightness == old.brightness else LIGHT_LEVELS[light.brightness - 1]
        speed = data[8] if light.speed == old.speed and 1 <= data[8] <= LIGHT_SPEEDS \
            else LIGHT_SPEEDS + 1 - light.speed
        return (with_checksum(bytes(light.color)) + with_checksum(bytes([effect]))
                + with_checksum(bytes([level])) + with_checksum(bytes([speed])))

    def _decode(self, index: int) -> Action:
        record = self._records[index * 4:index * 4 + 4]
        if record[0] == R_OFF:
            return OFF
        if record[0] == R_KEYS:
            action = decode_events(self._events[index])
            return action or actions.unknown(record, "Key sequence")
        if record[0] == R_MACRO:
            return actions.unknown(record, f"Macro {record[1] + 1}")
        for name, value in _RECORDS.items():
            if (record[0], record[1], record[2]) == (*value, 0):
                return actions.function(name)
        return actions.unknown(record, "Special function")

    def snapshot(self) -> Snapshot:
        return {"records": self._records.hex(), "light": self._light.hex(),
                **{f"events{i}": data.hex() for i, data in self._events.items()}}

    def apply(self, changes: Changes, backup: Callable[[Snapshot], None]) -> MouseState:
        self._read_all()
        records, events = {}, {}
        for (_profile, button), action in changes.buttons.items():
            index = BUTTON_INDEX[button]
            if action.kind == "off":
                record = (R_OFF, 0, 0)
            elif action.kind == "function" and action.code in _RECORDS:
                record = (*_RECORDS[action.code], 0)
            elif action.key and not action.mods & ~0x0F or action.code in MEDIA_USAGES:
                record = (R_KEYS, 0, 0)
                events[index] = encode_events(action)
            else:
                raise MouseError("This mouse cannot store that assignment.")
            records[index] = with_checksum(bytes(record))
        left = with_checksum(bytes([*_RECORDS["left"], 0]))
        before = [self._records[i * 4:i * 4 + 4] for i in BUTTON_INDEX]
        if left in before and left not in [records.get(i, self._records[i * 4:i * 4 + 4])
                                           for i in BUTTON_INDEX]:
            raise MouseError(NO_LEFT_CLICK)
        light = self._encode_light(changes.light[0]) if 0 in changes.light else self._light
        return self._store(records, events, light, backup)

    def restore(self, snapshot: Snapshot, backup: Callable[[Snapshot], None]) -> MouseState:
        saved = bytes.fromhex(snapshot["records"])
        if len(saved) != RECORD_SIZE * RECORD_COUNT:
            raise MouseError("This backup is damaged or belongs to a different mouse.")
        self._read_all()
        records = {i: saved[i * 4:i * 4 + 4] for i in BUTTON_INDEX}
        events = {}
        for i, record in records.items():
            block = bytes.fromhex(snapshot.get(f"events{i}", ""))
            if record[0] == R_KEYS and block and 1 <= block[0] <= 10:
                events[i] = block[:2 + 3 * block[0]]
        light = bytes.fromhex(snapshot.get("light", "")) or self._light
        return self._store(records, events, light, backup)

    def _store(self, records: dict[int, bytes], events: dict[int, bytes], light: bytes,
               backup: Callable[[Snapshot], None]) -> MouseState:
        events = {i: d for i, d in events.items()
                  if self._events.get(i, b"")[:len(d)] != d}
        records = {i: r for i, r in records.items()
                   if self._records[i * 4:i * 4 + 4] != r or i in events}
        if records or events or light != self._light:
            backup(self.snapshot())
            for index, data in events.items():
                self._write(EVENTS + index * EVENTS_SIZE, data)
            for index, data in records.items():
                self._write(RECORDS + index * RECORD_SIZE, data)
            if light != self._light:
                # the Windows software writes the speed separately, after the rest
                self._write(LIGHT, light[:8])
                self._write(LIGHT + 8, light[8:])
            self._read_all()
            if self._light != light \
                    or any(self._records[i * 4:i * 4 + 4] != r for i, r in records.items()) \
                    or any(self._events.get(i, b"")[:len(d)] != d for i, d in events.items()):
                raise MouseError("The mouse did not store all changes. Please try again; the "
                                 "previous settings are saved as a backup.")
        return self._state()


assert len(BUTTON_INDEX) == SIDE_BUTTONS + len(OTHER_INDEX)
