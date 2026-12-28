"""Giving the logged-in user access to the mouse's settings (a udev rule, installed once)."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterable

from .drivers import MODELS
from .hid import MouseError

RULES_PATH = "/etc/udev/rules.d/70-mouse-programmer.rules"

_INSTALL = f"""set -e
umask 022
cat > {RULES_PATH}
udevadm control --reload-rules
udevadm trigger --action=change --subsystem-match=hidraw
udevadm settle --timeout=5 || true
"""


def rules(extra: Iterable[tuple[int, int]] = ()) -> str:
    """Rules for all supported mice, plus `extra` (vendor, product) pairs."""
    lines = ["# Lets the logged-in user change the settings of programmable mice.",
             "# Installed by mouse-programmer."]
    for vendor, product in dict.fromkeys([*MODELS, *extra]):
        lines.append(f'KERNEL=="hidraw*", ATTRS{{idVendor}}=="{vendor:04x}", '
                     f'ATTRS{{idProduct}}=="{product:04x}", MODE="0660", TAG+="uaccess"')
    return "\n".join(lines) + "\n"


def install(extra: Iterable[tuple[int, int]] = ()) -> bool:
    """Install the rules through the desktop's password dialog. False if the user closed it."""
    if not shutil.which("pkexec"):
        raise MouseError("pkexec is not installed. Install the rule by hand as described in the "
                         "README.")
    done = subprocess.run(["pkexec", "/bin/sh", "-c", _INSTALL], input=rules(extra), text=True,
                          capture_output=True)
    if done.returncode == 126:
        return False
    if done.returncode:
        reason = " ".join(done.stderr.split()) or "unknown error"
        raise MouseError(f"Could not set up access: {reason.rstrip('.')}. The README describes how "
                         "to do it by hand.")
    return True
