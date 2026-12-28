"""Command line entry point."""

from __future__ import annotations

import argparse
import signal
import sys
import tempfile
from pathlib import Path

from . import __version__

HERE = Path(__file__).parent


def demo_mice():
    """A pretend mouse for trying the program without touching a real one."""
    from .drivers import MODELS, FoundMouse
    from .hid import HidNode
    from .simulator import SimulatedX39

    node = HidNode("/dev/null", 0x36B7, 0xFD13, "Demo", b"")
    transport = SimulatedX39()

    class DemoMouse(FoundMouse):
        def open(self):
            return self.model.open(transport)

    return [DemoMouse(node, MODELS[0x36B7, 0xFD13])]


def print_settings() -> int:
    """Read-only text output of what is on the mouse."""
    from .actions import FUNCTIONS
    from .backend import active_layout
    from .drivers import find_mice
    from .drivers.base import OTHER_BUTTONS, SIDE_BUTTONS
    from .hid import MouseError
    from .keys import Keymap

    layouts, index = active_layout()
    keymap = Keymap(layouts[index or 0])
    mice = find_mice()
    if not mice:
        print("No supported mouse found.")
        return 1
    for mouse in mice:
        print(f"{mouse.model.name} ({mouse.node.usb_id}, {mouse.node.path})")
        try:
            driver = mouse.open()
            try:
                state = driver.load()
            finally:
                driver.close()
        except MouseError as error:
            print(f"  {error}")
            return 1
        for p, buttons in enumerate(state.buttons):
            print(f"  Profile {p + 1}{' (active)' if p == state.active_profile else ''}")
            for n, action in enumerate(buttons):
                text = " + ".join(keymap.caps(action)) or FUNCTIONS.get(action.code, action.code)
                raw = f"  [{action.raw.hex(' ')}]" if action.raw else ""
                others = driver.capabilities.other_buttons
                name = str(n + 1) if n < SIDE_BUTTONS else OTHER_BUTTONS[others[n - SIDE_BUTTONS]]
                print(f"    {name:>14}  {text or 'nothing'}{raw}")
            if state.light:
                light = state.light[p]
                print(f"    Light {light.effect or 'unknown effect'}, #{bytes(light.color).hex()}, "
                      f"brightness {light.brightness}, speed {light.speed}")
            if state.dpi:
                dpi = state.dpi[p]
                print("    DPI", ", ".join(
                    f"{'*' if i == dpi.active else ''}{s.dpi}{'' if s.enabled else ' (off)'}"
                    for i, s in enumerate(dpi.stages)))
    return 0


def run_window(demo: bool) -> int:
    from PySide6.QtCore import QStandardPaths, QUrl
    from PySide6.QtGui import QGuiApplication, QIcon
    from PySide6.QtQml import QQmlApplicationEngine

    from .backend import Backend

    app = QGuiApplication(sys.argv[:1])
    app.setApplicationName("mouse-programmer")
    app.setApplicationDisplayName("Mouse Programmer")
    if QStandardPaths.locate(QStandardPaths.StandardLocation.ApplicationsLocation,
                             "mouse-programmer.desktop"):
        app.setDesktopFileName("mouse-programmer")  # Qt complains if it is not installed
    app.setWindowIcon(QIcon(str(HERE / "mouse-programmer.svg")))
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    with tempfile.TemporaryDirectory() as scratch:
        options = {"find": (lambda mice=demo_mice(): mice), "backup_root": Path(scratch)} \
            if demo else {}
        backend = Backend(**options)
        engine = QQmlApplicationEngine()
        engine.setInitialProperties({"backend": backend})
        engine.load(QUrl.fromLocalFile(str(HERE / "qml/Main.qml")))
        if not engine.rootObjects():
            return 1
        backend.start()
        code = app.exec()
        backend.shutdown()
        del engine  # before the backend it refers to
    return code


def main() -> int:
    parser = argparse.ArgumentParser(prog="mouse-programmer",
                                     description="Program the side buttons of 12-button mice.")
    parser.add_argument("--show", action="store_true",
                        help="print what is stored on the mouse and exit (changes nothing)")
    parser.add_argument("--demo", action="store_true", help="use a pretend mouse")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args()
    return print_settings() if args.show else run_window(args.demo)


if __name__ == "__main__":
    sys.exit(main())
