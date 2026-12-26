"""Finding mice and talking to them through the kernel's hidraw interface (no root, no libusb)."""

from __future__ import annotations

import errno
import fcntl
import os
import select
import time
from dataclasses import dataclass
from pathlib import Path

SYSFS = Path("/sys/class/hidraw")


class MouseError(Exception):
    """A problem worth showing to the user as is."""


class MouseGone(MouseError):
    """The mouse was unplugged or stopped answering."""


@dataclass(frozen=True)
class HidNode:
    path: str
    vendor: int
    product: int
    name: str
    descriptor: bytes

    @property
    def usb_id(self) -> str:
        return f"{self.vendor:04x}:{self.product:04x}"

    @property
    def accessible(self) -> bool:
        return os.access(self.path, os.R_OK | os.W_OK)


def list_nodes(sysfs: Path = SYSFS) -> list[HidNode]:
    """All hidraw nodes. Works without any special permission."""
    nodes = []
    for entry in sorted(sysfs.glob("hidraw*"), key=lambda p: int(p.name[6:])):
        try:
            uevent = dict(line.split("=", 1) for line in
                          (entry / "device/uevent").read_text().splitlines() if "=" in line)
            _bus, vendor, product = (int(part, 16) for part in uevent["HID_ID"].split(":"))
            descriptor = (entry / "device/report_descriptor").read_bytes()
        except (OSError, KeyError, ValueError):
            continue  # unplugged while we were looking
        nodes.append(HidNode(f"/dev/{entry.name}", vendor, product,
                             uevent.get("HID_NAME", "").strip(), descriptor))
    return nodes


class HidrawTransport:
    """Feature and input reports of one hidraw node. All buffers start with the report ID."""

    def __init__(self, path: str):
        try:
            self._fd = os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
        except PermissionError:
            raise MouseError("No permission to open the mouse.") from None
        except OSError as error:
            raise MouseGone(f"Could not open the mouse: {error.strerror}.") from error

    def close(self) -> None:
        if self._fd >= 0:
            os.close(self._fd)
            self._fd = -1

    def set_feature(self, report: bytes) -> None:
        self._ioctl(0x06, bytearray(report))

    def get_feature(self, report_id: int, size: int) -> bytes:
        buffer = bytearray(size)
        buffer[0] = report_id
        return bytes(buffer[:self._ioctl(0x07, buffer)])

    def read_input(self, timeout: float) -> bytes:
        """Next input report, or b"" if none arrives within `timeout` seconds."""
        if not select.select([self._fd], [], [], timeout)[0]:
            return b""
        try:
            return os.read(self._fd, 64)
        except BlockingIOError:
            return b""
        except OSError as error:
            raise MouseGone("The mouse was disconnected.") from error

    def _ioctl(self, number: int, buffer: bytearray) -> int:
        request = (3 << 30) | (len(buffer) << 16) | (ord("H") << 8) | number
        for attempt in range(3):
            try:
                return fcntl.ioctl(self._fd, request, buffer, True)
            except OSError as error:
                failure = error
                if error.errno in (errno.ENODEV, errno.ENOENT, errno.EBADF):
                    break
                time.sleep(0.02 * (attempt + 1))
        raise MouseGone(f"The mouse stopped answering ({failure.strerror}).") from failure
