"""Pretend mice for the tests and for `--demo`. They behave like the real firmware, including
its quirks, as far as those are documented."""

from __future__ import annotations

from .drivers import compx, redragon


class SimulatedX39:
    """Stands in for HidrawTransport on a mouse with the 0xFFA0 firmware."""

    def __init__(self, variant: redragon.Variant = redragon.PUYA_X39, high_address_bits: int = 0):
        self._high_bits = high_address_bits
        self.memory = bytearray(b"\xff" * 0x1418)
        self.memory[:redragon.SETTINGS_SIZE] = bytes(redragon.SETTINGS_SIZE)
        for p, color in enumerate(("ff0000", "0000ff", "00ff00", "ff00ff", "ffff00")):
            at = redragon.LIGHT + p * redragon.LIGHT_SIZE
            self.memory[at:at + 8] = bytes.fromhex(f"80{color}02040102")
        for base in redragon.PROFILES:
            self.memory[base:base + 4] = bytes([5, 0, 1, 0])
            for i, level in enumerate((10, 16, 32, 64, 128)):
                at = base + redragon.STAGES + i * redragon.STAGE_SIZE
                self.memory[at:at + 6] = bytes([1, level, 0, level, 0, 0])
            entries = {"left": [0x81], "right": [0x82], "wheel": [0x83],
                       "front": variant.fire or [0x92, 3, 1], "dpi-up": [0x8A], "dpi-down": [0x89],
                       "profile": [0x8D], "wheel-up": [0x8B], "wheel-down": [0x8C]}
            stored = {slot: entries[name] for name, slot in variant.other_slots}
            stored |= {6 + n: [0x90, 0, key] for n, key in enumerate(variant.default_keys)}
            for slot, entry in stored.items():
                at = base + redragon.BUTTONS + slot * 4
                self.memory[at:at + 4] = bytes(entry).ljust(4, b"\0")
        self._session = False
        self._can_read = False
        self._pending: list[tuple[int, bytes]] = []
        self._reply = bytes(16)
        self.writes: list[tuple[int, bytes]] = []  # everything ever stored
        self._events: list[bytes] = []
        self.closed = False

    def close(self) -> None:
        self.closed = True

    def set_feature(self, report: bytes) -> None:
        assert len(report) == 16 and report[0] == 2
        command, a, b, length = report[1:5]
        address = a | b << 8
        if command == 0xF5 and a == 0:
            self._session, self._can_read, self._pending = True, True, []
        elif command == 0xF5 and a == 1:
            for at, data in self._pending:
                self.memory[at:at + len(data)] = data
            self.writes += self._pending
            self._session, self._pending = False, []
        elif command == 0xF2 and self._session and self._can_read:
            assert length <= 8 and address + length <= len(self.memory)
            self._reply = (bytes([2, 8, a, b | self._high_bits, length, 0, 0xFA, 0xFA])
                           + self.memory[address:address + length]).ljust(16, b"\0")
        elif command == 0xF3 and self._session:
            assert length <= 8 and address + length <= len(self.memory)
            self._pending.append((address, bytes(report[8:8 + length])))
            self._can_read = False

    def get_feature(self, report_id: int, size: int) -> bytes:
        assert (report_id, size) == (2, 16)
        return self._reply

    def read_input(self, timeout: float) -> bytes:
        return self._events.pop(0) if self._events else b""

    def press_profile_button(self) -> None:
        profile = self.memory[redragon.ACTIVE_PROFILE] = (self.memory[redragon.ACTIVE_PROFILE] + 1) % 5
        self._events.append(bytes([8, 1, profile, 0, 0, 0, 0, 0]))

    def press_dpi_button(self) -> None:
        at = redragon.PROFILES[self.memory[redragon.ACTIVE_PROFILE]] + redragon.ACTIVE_STAGE
        self.memory[at] = (self.memory[at] + 1) % 5
        self._events.append(bytes([8, 2, self.memory[at], 0, 0, 0, 0, 0]))

    def play(self, profile: int, button: int) -> list[tuple[int, int]]:
        """Press a side button; returns the (modifiers, key) presses the computer would see."""
        slot = redragon.FIRST_SIDE_BUTTON + button
        code, a, b, _c = self.memory[(at := redragon.PROFILES[profile] + 0x42 + slot * 4):at + 4]
        if code == 0x90:
            return [(0, b)]
        if code == 0x8F:
            return [(a, b)]
        if code != 0x91:
            return []
        mods, presses = 0, []
        at = redragon.MACROS + a * redragon.MACRO_SIZE
        for i in range(at, at + redragon.MACRO_SIZE - 2, 3):
            op, arg = self.memory[i], self.memory[i + 1]
            if op in (0x00, 0xFF):
                break
            if op == 0x84 and arg >= 0xE0:
                mods |= 1 << (arg - 0xE0)
            elif op == 0x84:
                presses.append((mods, arg))
            elif op == 0x04 and arg >= 0xE0:
                mods &= ~(1 << (arg - 0xE0))
        assert mods == 0, "a modifier is stuck"
        return presses


class SimulatedCompx:
    """Stands in for HidrawTransport on a mouse with the Areson/Compx controller."""

    def __init__(self, asleep_for: int = 0):
        self.memory = bytearray(b"\xff" * 0x1B00)
        for i in range(compx.RECORD_COUNT):
            self._store(compx.RECORDS + i * 4, compx.with_checksum(bytes(3)))
        for i, record in ((7, (1, 1, 0)), (6, (1, 2, 0)), (10, (1, 4, 0)), (11, (4, 0x32, 3))):
            self._store(compx.RECORDS + i * 4, compx.with_checksum(bytes(record)))
        for n, i in enumerate(compx.BUTTON_INDEX[:12]):
            self._store(compx.RECORDS + i * 4, compx.with_checksum(bytes([5, 0, 0])))
            events = bytes([2, 0x81, 0x1E + n, 0, 0x41, 0x1E + n, 0])
            self._store(compx.EVENTS + i * 32, compx.with_checksum(events))
        self._store(compx.LIGHT, bytes.fromhex("ff00ff57 0154 9669 0352"))
        self._answers: list[bytes] = []
        self._ignore = asleep_for
        self.closed = False

    def _store(self, address: int, data: bytes) -> None:
        self.memory[address:address + len(data)] = data

    def close(self) -> None:
        self.closed = True

    def set_feature(self, report: bytes) -> None:
        assert len(report) == 17 and report[0] == 8 and compx.checksum_ok(report)
        if self._ignore:
            self._ignore -= 1
            return
        command, address, length = report[1], report[3] << 8 | report[4], report[5]
        data = report[6:6 + length]
        if command == compx.READY:
            data = b"\x01"
        elif command == compx.CHALLENGE:
            a, b, c, d = data
            data = bytes(x & 0xFF for x in (a + b + 5, 2 * b + c, 3 * c + d, 4 * d + a))
        elif command == compx.WRITE:
            self._store(address, data)
        elif command == compx.READ:
            data = bytes(self.memory[address:address + length])
        head = bytes([9, command, 0, report[3], report[4], len(data)])
        self._answers.append(b"\x02" + bytes(7))  # unrelated report in between
        self._answers.append(compx.with_checksum((head + data).ljust(16, b"\0")))

    def get_feature(self, report_id: int, size: int) -> bytes:
        raise AssertionError("answers of this mouse are input reports")

    def read_input(self, timeout: float) -> bytes:
        return self._answers.pop(0) if self._answers else b""
