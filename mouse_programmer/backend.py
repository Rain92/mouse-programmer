"""The state behind the window. QML shows these properties and calls these slots."""

from __future__ import annotations

import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from . import access, actions
from .actions import FUNCTIONS, MODIFIERS, OFF, PRESETS, Action
from .backups import BackupStore
from .drivers import FoundMouse, find_mice
from .drivers.base import (EFFECTS, OTHER_BUTTONS, SIDE_BUTTONS, Changes, Driver, DpiSettings,
                           DpiStage, Light, MouseState)
from .hid import MouseError, MouseGone
from .keys import (MODIFIER_USAGES, US_POSITIONS, Keymap, Layout, configured_layouts,
                   gnome_active_index, usage_from_scancode)

SEARCH_INTERVAL_MS = 1000


class Backend(QObject):
    changed = Signal()         # mouse, profile, buttons, recording
    optionsChanged = Signal()  # what can be chosen; only depends on the mouse and the layout
    lightChanged = Signal()
    dpiChanged = Signal()
    countChanged = Signal()
    message = Signal(str, bool)  # text, is it an error?
    saved = Signal()
    _finished = Signal(object)

    def __init__(self, find: Callable[[], list[FoundMouse]] = find_mice,
                 layouts: Callable[[], tuple[list[Layout], int | None]] | None = None,
                 threaded: bool = True, backup_root=None, parent=None):
        super().__init__(parent)
        self._find = find
        self._layouts = layouts or active_layout
        self._backup_root = backup_root
        self._pool = ThreadPoolExecutor(1) if threaded else None
        self._finished.connect(lambda deliver: deliver())

        self._status = "none"       # none | locked | loading | ready | saving | failed
        self._error = ""
        self._mouse: FoundMouse | None = None
        self._driver: Driver | None = None
        self._state: MouseState | None = None
        self._changes = Changes()   # kept while the mouse is away, see _changes_for
        self._changes_for: tuple[str, ...] = ()  # USB IDs of the mouse they were made for
        self._profile = 0
        self._button = 0
        self._draft = (0, 0)        # modifiers and key shown in the shortcut builder
        self._recording = False
        self._held = 0
        self._refused: set[int] = set()  # held keys that the mouse cannot send as modifiers
        self._watching = False
        self._keymap = Keymap()
        self._other_keymaps: list[Keymap] = []
        self._layout_note = ""
        self.refreshLayout()

        self._timer = QTimer(self, interval=SEARCH_INTERVAL_MS)
        self._timer.timeout.connect(self.search)

    def start(self) -> None:
        self.search()
        self._timer.start()

    def shutdown(self) -> None:
        self._timer.stop()
        if self._pool:
            self._pool.shutdown(wait=True, cancel_futures=True)
        self._close()

    def _refresh(self) -> None:
        """Everything but the options may be different."""
        for signal in (self.changed, self.lightChanged, self.dpiChanged, self.countChanged):
            signal.emit()

    # --- background work ---------------------------------------------------------------------

    def _run(self, work: Callable, done: Callable, failed: Callable[[MouseError], None]) -> None:
        """Run `work` off the GUI thread, then `done(result)` or `failed(error)` on it."""
        def job():
            try:
                result = work()
            except MouseError as error:
                return lambda error=error: failed(error)
            except Exception as error:  # a bug or an unforeseen device: tell, don't hang
                message = MouseError(f"Unexpected problem: {error!r}")
                return lambda: failed(message)
            return lambda: done(result)

        if self._pool:
            self._pool.submit(lambda: self._finished.emit(job()))
        else:
            job()()

    # --- finding the mouse -------------------------------------------------------------------

    @Slot()
    def search(self) -> None:
        """Notice mice that were plugged in, unplugged or unlocked."""
        if self._status in ("loading", "saving"):
            return
        mice = self._find()
        if self._mouse and any(m.node == self._mouse.node for m in mice):
            if self._status == "locked" and self._mouse.node.accessible:
                self._load()
            if self._status != "ready" or self._follow_mouse():
                return
            # plugged out and in again under the same name: the old connection is of no use
        self._close()
        self._mouse = mice[0] if mice else None
        if self._mouse is None:
            self._set_status("none")
            return
        if self._mouse.node.usb_id not in self._changes_for:
            self._changes = Changes()
        self._changes_for = self._mouse.usb_ids
        if not self._mouse.node.accessible:
            self._set_status("locked")
        else:
            self._load()

    def _follow_mouse(self) -> bool:
        """Notice that the profile or DPI stage was switched with the buttons on the mouse.

        False if the connection to the mouse is lost.
        """
        try:
            state = self._driver.poll()
        except MouseGone:
            return False
        except MouseError:
            return True
        if state is None:
            return True
        following = self._profile == self._state.active_profile and not self._changes
        self._state = state
        if following and not self._recording and self._profile != state.active_profile:
            self._profile = state.active_profile
            self._select(self._button)
        self._refresh()
        return True

    def _close(self) -> None:
        if self._driver:
            self._driver.close()
        self._driver = self._state = None
        self.optionsChanged.emit()

    def _set_status(self, status: str, error: str = "") -> None:
        if (status, error) != (self._status, self._error):
            self._status, self._error = status, error
            self._refresh()

    @Slot()
    def reload(self) -> None:
        """Read the mouse again. Unsaved changes stay."""
        if self._mouse and self._status in ("ready", "failed"):
            self._load()

    def _load(self) -> None:
        self._close()
        self._set_status("loading")
        mouse = self._mouse

        def work():
            driver = mouse.open()
            try:
                return driver, driver.load()
            except BaseException:
                driver.close()
                raise

        def done(result):
            self._driver, self._state = result
            self._drop_stored_changes()
            self.optionsChanged.emit()
            if not self._changes or self._profile >= len(self._state.buttons):
                self._profile = self._state.active_profile
            self._select(min(self._button, len(self._state.buttons[self._profile]) - 1))
            self._set_status("ready")

        self._run(work, done, lambda error: self._set_status("failed", str(error)))

    def _drop_stored_changes(self) -> None:
        """After reading the mouse: forget changes that are on it already or do not fit it."""
        state, old = self._state, self._changes
        self._changes = Changes(
            {(p, n): action for (p, n), action in old.buttons.items()
             if p < len(state.buttons) and n < len(state.buttons[p])
             and action != state.buttons[p][n]},
            {p: dpi for p, dpi in old.dpi.items()
             if p < len(state.dpi) and len(dpi.stages) == len(state.dpi[p].stages)
             and dpi.on_mouse_using(state.dpi[p].active) != state.dpi[p]},
            {p: light for p, light in old.light.items()
             if p < len(state.light) and light != state.light[p]})

    @Slot()
    def unlock(self) -> None:
        """Ask for permission to install the access rule."""
        if self._status != "locked":
            return
        node = self._mouse.node

        def done(installed):
            self._status = "locked"
            if installed:
                self.search()
                if self._status == "locked":
                    self.message.emit("Access is set up. Unplug the mouse and plug it in again.",
                                      False)
            self.changed.emit()

        def failed(error):
            self._set_status("locked")
            self.message.emit(str(error), True)

        self._set_status("saving")
        self._run(lambda: access.install([(node.vendor, node.product)]), done, failed)

    @Property(str, notify=changed)
    def status(self) -> str:
        return self._status

    @Property(str, notify=changed)
    def error(self) -> str:
        return self._error

    @Property(str, notify=changed)
    def mouseName(self) -> str:
        return self._mouse.model.name if self._mouse else ""

    @Property(bool, notify=changed)
    def untested(self) -> bool:
        return bool(self._mouse) and not self._mouse.model.known

    # --- keyboard layout -----------------------------------------------------------------------

    @Slot()
    def refreshLayout(self) -> None:
        """Follow the keyboard layout that is active on the desktop."""
        self._use_layout(self._layouts())

    @Slot()
    def watchLayout(self) -> None:
        """The same, but without holding up the window; called again and again."""
        def done(found):
            self._watching = False
            self._use_layout(found)

        def failed(_error):
            self._watching = False

        if not self._watching:
            self._watching = True
            self._run(self._layouts, done, failed)

    def _use_layout(self, found: tuple[list[Layout], int | None]) -> None:
        layouts, index = found
        layout = layouts[min(index or 0, len(layouts) - 1)]
        note = ""
        if len(layouts) > 1:
            which = "first" if index is None else "active"
            note = f"Key names follow your {which} keyboard layout ({describe_layout(layout)})."
        if layout != self._keymap.layout or note != self._layout_note:
            self._keymap, self._layout_note = Keymap(layout), note
            self._other_keymaps = [Keymap(other) for other in dict.fromkeys(layouts)
                                   if other != layout]
            self.optionsChanged.emit()
            self.changed.emit()

    @Property(str, notify=changed)
    def layoutNote(self) -> str:
        return self._layout_note

    @Property(str, notify=changed)
    def otherLayouts(self) -> str:
        """What the selected button's shortcut is in the user's other keyboard layouts."""
        if not self._state:
            return ""
        action = self._action(self._button)
        caps = self._keymap.caps(action)
        return "\n".join(f"{' + '.join(other.caps(action))} with the {describe_layout(other.layout)} "
                         "layout" for other in self._other_keymaps if other.caps(action) != caps)

    # --- profiles and buttons -------------------------------------------------------------------

    @Property(int, notify=changed)
    def profileCount(self) -> int:
        return len(self._state.buttons) if self._state else 0

    @Property(int, notify=changed)
    def activeProfile(self) -> int:
        return self._state.active_profile if self._state else 0

    @Property(int, notify=changed)
    def profile(self) -> int:
        return self._profile

    @Slot(int)
    def selectProfile(self, profile: int) -> None:
        if self._state and 0 <= profile < len(self._state.buttons):
            self._profile = profile
            self._select(self._button)
            self._refresh()

    @Property(int, notify=changed)
    def button(self) -> int:
        return self._button

    @Slot(int)
    def selectButton(self, button: int) -> None:
        if self._state and 0 <= button < len(self._state.buttons[self._profile]):
            self._select(button)
            self.changed.emit()

    def _select(self, button: int) -> None:
        self._button = button
        self._recording, self._held = False, 0
        action = self._action(button) if self._state else OFF
        self._draft = (actions.without_sides(action.mods), action.key) \
            if action.kind == "keys" else (0, 0)

    def _action(self, button: int) -> Action:
        stored = self._state.buttons[self._profile][button]
        return self._changes.buttons.get((self._profile, button), stored)

    def _describe(self, action: Action) -> dict:
        label = {"off": "Does nothing", "unknown": action.code}.get(action.kind, "")
        if action.kind == "function":
            label = FUNCTIONS[action.code]
        icon = {"off": "off", "function": action.code}.get(action.kind, "")
        return {"kind": action.kind, "icon": icon, "label": label,
                "caps": self._keymap.caps(action)}

    @Property(list, notify=changed)
    def buttons(self) -> list:
        if not self._state:
            return []
        others = self._driver.capabilities.other_buttons
        found = []
        for n in range(len(self._state.buttons[self._profile])):
            part = str(n + 1) if n < SIDE_BUTTONS else others[n - SIDE_BUTTONS]
            name = f"button {part}" if n < SIDE_BUTTONS else OTHER_BUTTONS[part]
            found.append({**self._describe(self._action(n)), "part": part, "name": name,
                          "changed": (self._profile, n) in self._changes.buttons})
        return found

    # --- editing the selected button ---------------------------------------------------------------

    def _assign(self, action: Action) -> None:
        if not self._state or self._status != "ready":
            return
        key = (self._profile, self._button)
        if action == self._state.buttons[self._profile][self._button]:
            self._changes.buttons.pop(key, None)
        else:
            self._changes.buttons[key] = action
        self._select(self._button)
        self.changed.emit()
        self.countChanged.emit()

    def _assign_draft(self, mods: int, key: int) -> None:
        """Use the shortcut from the builder once it is complete enough to be one."""
        caps = self._driver.capabilities
        if key or (caps.lone_modifier and mods.bit_count() == 1):
            self._assign(actions.shortcut(mods, key))
        self._draft = (mods, key)
        self.changed.emit()

    @Property(list, notify=optionsChanged)
    def modifiers(self) -> list:
        """Modifiers the mouse can send."""
        if not self._driver:
            return []
        return [{"bit": bit, "label": self._keymap.modifier_label(bit)}
                for bit in MODIFIERS if self._driver.capabilities.modifiers & bit]

    @Property(int, notify=changed)
    def draftModifiers(self) -> int:
        """Modifier bits switched on in the builder."""
        return self._draft[0]

    @Slot(int)
    def toggleModifier(self, bit: int) -> None:
        if self._driver:
            self._assign_draft(self._draft[0] ^ bit, self._draft[1])

    @Property(str, notify=changed)
    def keyLabel(self) -> str:
        """Key of the builder; empty while none is chosen."""
        return self._keymap.label(self._draft[1]) if self._draft[1] else ""

    @Property(list, notify=optionsChanged)
    def keyChoices(self) -> list:
        return [{"usage": usage, "label": label} for usage, label in self._keymap.choices()]

    @Slot(int)
    def chooseKey(self, usage: int) -> None:
        if self._driver:
            self._assign_draft(self._draft[0], usage)

    def _presets(self) -> list[tuple[str, str, Action]]:
        return [(icon, label, actions.shortcut(mods, self._position(key) if isinstance(key, str)
                                               else key))
                for icon, label, mods, key in PRESETS]

    def _position(self, letter: str) -> int:
        """The key for a letter in a shortcut.

        Where the layout has no Latin letters, as in Russian or Greek, applications go by the
        user's other layouts or the US one.
        """
        found = (keymap.usage_for(letter) for keymap in (self._keymap, *self._other_keymaps))
        return next(filter(None, found), US_POSITIONS[letter])

    @Property(list, notify=optionsChanged)
    def presets(self) -> list:
        return [{"icon": icon, "label": label, "hint": " + ".join(self._keymap.caps(action))}
                for icon, label, action in self._presets()]

    @Property(int, notify=changed)
    def currentPreset(self) -> int:
        """Index of the preset the selected button has, or -1."""
        current = self._action(self._button) if self._state else None
        return next((i for i, preset in enumerate(self._presets()) if preset[2] == current), -1)

    @Slot(int)
    def choosePreset(self, index: int) -> None:
        self.refreshLayout()  # it may have been switched a moment ago
        self._assign(self._presets()[index][2])

    @Property(list, notify=optionsChanged)
    def functions(self) -> list:
        if not self._driver:
            return []
        return [{"icon": code, "label": FUNCTIONS[code]}
                for code in self._driver.capabilities.functions] + [
                    {"icon": "off", "label": "Do nothing"}]

    @Slot(str)
    def chooseFunction(self, code: str) -> None:
        self._assign(OFF if code == "off" else actions.function(code))

    def _default(self) -> Action | None:
        defaults = self._driver.capabilities.defaults if self._driver else ()
        return defaults[self._button] if defaults else None

    @Property(bool, notify=changed)
    def canReset(self) -> bool:
        default = self._default()
        return default is not None and self._action(self._button) != default

    @Slot()
    def resetButton(self) -> None:
        if self.canReset:
            self._assign(self._default())

    # --- recording a shortcut ------------------------------------------------------------------------

    @Property(bool, notify=changed)
    def recording(self) -> bool:
        return self._recording

    @Property(list, notify=changed)
    def heldCaps(self) -> list:
        """Modifiers held down while recording."""
        return self._keymap.caps(actions.shortcut(self._held, 0))

    @Slot()
    def startRecording(self) -> None:
        if self._status == "ready":
            self._recording, self._held, self._refused = True, 0, set()
            self.changed.emit()

    @Slot()
    def stopRecording(self) -> None:
        if self._recording:
            self._recording, self._held = False, 0
            self.changed.emit()

    def _modifier(self, usage: int | None) -> int:
        """Modifier bit of a key, 0 if it is none. Neo has a second AltGr (Mod4) on the left."""
        if usage in MODIFIER_USAGES:
            return MODIFIER_USAGES[usage]
        twin = self._keymap.is_layout_shift(usage) \
            and self._keymap.label(usage) == self._keymap.modifier_label(actions.ALTGR)
        return actions.ALTGR if twin else 0

    @Slot(int)
    def keyPressed(self, scan_code: int) -> None:
        usage = usage_from_scancode(scan_code)
        if not self._recording or usage is None:
            return
        bit = self._modifier(usage)
        if bit & self._driver.capabilities.modifiers:
            self._held |= bit
            self.changed.emit()
        elif bit or self._keymap.is_layout_shift(usage):
            self._refused.add(usage)
            self.message.emit(f"This mouse cannot send {self._keymap.label(usage)}. "
                              "Press a shortcut without it.", True)
        elif not self._refused:
            self._recording = False
            self._assign_draft(self._held, usage)

    @Slot(int)
    def keyReleased(self, scan_code: int) -> None:
        usage = usage_from_scancode(scan_code)
        self._refused.discard(usage)
        bit = self._modifier(usage)
        if not self._recording or not self._held & bit:
            return
        if self._held == bit and self._driver.capabilities.lone_modifier:
            self._recording = False  # a modifier tapped on its own
            self._assign_draft(bit, 0)
        else:
            self._held &= ~bit
            self.changed.emit()

    # --- lighting ---------------------------------------------------------------------------------------

    @Property(bool, notify=optionsChanged)
    def hasLight(self) -> bool:
        return bool(self._state and self._state.light)

    def _light(self, profile: int) -> Light:
        return self._changes.light.get(profile, self._state.light[profile])

    @Property("QVariantMap", notify=lightChanged)
    def light(self) -> dict:
        """Lighting of the profile being edited; an unlit mouse if there is nothing to show."""
        if not self.hasLight:
            return {"effect": "off", "color": "#000000", "brightness": 1, "speed": 1,
                    "hasColor": False, "hasSpeed": False}
        light = self._light(self._profile)
        _label, has_color, has_speed = EFFECTS.get(light.effect, ("", True, True))
        return {"effect": light.effect, "color": hex_color(light), "brightness": light.brightness,
                "speed": light.speed, "hasColor": has_color, "hasSpeed": has_speed}

    @Property(list, notify=lightChanged)
    def profileColors(self) -> list:
        """Light colour of every profile, "" where it has no single colour."""
        if not self.hasLight:
            return []
        lights = [self._light(p) for p in range(len(self._state.light))]
        return [hex_color(light) if light.effect not in ("off", "rainbow") else ""
                for light in lights]

    @Property("QVariantMap", notify=optionsChanged)
    def lightOptions(self) -> dict:
        options = self._driver.capabilities.light if self._driver else None
        if not options:
            return {"effects": [], "brightnessLevels": 1, "speedLevels": 1}
        return {"effects": [{"code": e, "label": EFFECTS[e][0]} for e in options.effects],
                "brightnessLevels": options.brightness_levels, "speedLevels": options.speed_levels}

    def _set_light(self, **changes) -> None:
        if not self.hasLight or self._status != "ready":
            return
        light = replace(self._light(self._profile), **changes)
        if light == self._state.light[self._profile]:
            self._changes.light.pop(self._profile, None)
        else:
            self._changes.light[self._profile] = light
        self.lightChanged.emit()
        self.countChanged.emit()

    @Slot(str)
    def setEffect(self, effect: str) -> None:
        self._set_light(effect=effect)

    @Slot(str)
    def setColor(self, color: str) -> None:
        """Takes #rrggbb, with or without the #."""
        digits = color.strip().lstrip("#")
        if re.fullmatch(r"[0-9a-fA-F]{6}", digits):
            self._set_light(color=tuple(bytes.fromhex(digits)))

    @Slot(int)
    def setBrightness(self, level: int) -> None:
        self._set_light(brightness=level)

    @Slot(int)
    def setSpeed(self, level: int) -> None:
        self._set_light(speed=level)

    # --- DPI ---------------------------------------------------------------------------------------------

    @Property(bool, notify=dpiChanged)
    def hasDpi(self) -> bool:
        return bool(self._state and self._state.dpi)

    def _dpi(self) -> DpiSettings:
        stored = self._state.dpi[self._profile]
        return self._changes.dpi.get(self._profile, stored).on_mouse_using(stored.active)

    @Property(list, notify=dpiChanged)
    def dpiStages(self) -> list:
        if not self.hasDpi:
            return []
        dpi = self._dpi()
        return [{"dpi": stage.dpi, "enabled": stage.enabled, "active": i == dpi.active}
                for i, stage in enumerate(dpi.stages)]

    @Property(list, notify=optionsChanged)
    def dpiRange(self) -> list:
        return list(self._driver.capabilities.dpi_range) if self.hasDpi else [0, 1, 1]

    def _set_dpi(self, dpi: DpiSettings) -> None:
        if self._status != "ready":
            return
        stored = self._state.dpi[self._profile]
        if dpi == stored:
            self._changes.dpi.pop(self._profile, None)
        else:
            # The DPI buttons may switch the stage until this is saved. That should not be undone
            # unless a different stage was chosen here.
            self._changes.dpi[self._profile] = \
                replace(dpi, active=None) if dpi.active == stored.active else dpi
        self.dpiChanged.emit()
        self.countChanged.emit()

    def _set_stage(self, index: int, stage: DpiStage) -> None:
        dpi = self._dpi()
        self._set_dpi(replace(dpi, stages=(*dpi.stages[:index], stage, *dpi.stages[index + 1:])))

    @Slot(int, int)
    def setDpi(self, index: int, value: int) -> None:
        self._set_stage(index, replace(self._dpi().stages[index], dpi=value))

    @Slot(int, bool)
    def enableDpi(self, index: int, enabled: bool) -> None:
        if index != self._dpi().active:  # the stage in use has to stay on
            self._set_stage(index, replace(self._dpi().stages[index], enabled=enabled))

    @Slot(int)
    def activateDpi(self, index: int) -> None:
        dpi = self._dpi()
        if dpi.stages[index].enabled:
            self._set_dpi(replace(dpi, active=index))

    # --- saving -------------------------------------------------------------------------------------------

    @Property(int, notify=countChanged)
    def changeCount(self) -> int:
        return len(self._changes)

    @Slot()
    def discard(self) -> None:
        self._changes = Changes()
        if self._state:
            self._select(self._button)
        self._refresh()

    @Slot()
    def save(self) -> None:
        if self._changes and self._status == "ready":
            driver, changes, store = self._driver, self._changes, self._backup_store()
            self._store(lambda: driver.apply(changes, store.save), "Saved to the mouse.")

    def _backup_store(self) -> BackupStore:
        return BackupStore(self._mouse.usb_ids, self._backup_root)

    def _store(self, work: Callable[[], MouseState], success: str) -> None:
        self.stopRecording()
        driver = self._driver

        def attempt():
            try:
                return work(), None
            except MouseGone:
                raise
            except MouseError as error:
                try:
                    return driver.load(), error  # some of it may have been stored
                except MouseGone:
                    raise
                except MouseError:
                    raise error from None

        def done(result):
            self._state, error = result
            if error:
                self._drop_stored_changes()
            else:
                self._changes = Changes()
            self._select(self._button)
            self._set_status("ready")
            self.message.emit(str(error) if error else success, bool(error))
            if not error:
                self.saved.emit()

        def failed(error):
            self._set_status("ready")
            self.message.emit(str(error), True)
            if isinstance(error, MouseGone):
                self._close()
                self._mouse = None  # look for it again
                self._set_status("none")

        self._set_status("saving")
        self._run(attempt, done, failed)

    @Property(list, notify=countChanged)
    def backups(self) -> list:
        if not self._mouse:
            return []
        return [f"{b.time:%d %b %Y, %H:%M:%S}" for b in self._backup_store().list()[:10]]

    @Slot(int)
    def restoreBackup(self, index: int) -> None:
        if self._status != "ready":
            return
        store, driver = self._backup_store(), self._driver
        backup = store.list()[index]
        self._store(lambda: driver.restore(backup.load(), store.save), "Backup restored.")


def hex_color(light: Light) -> str:
    return "#" + bytes(light.color).hex()


def describe_layout(layout: Layout) -> str:
    return f"{layout.layout} {layout.variant}".strip()


def active_layout() -> tuple[list[Layout], int | None]:
    """Configured layouts and the index of the one in use, None if the desktop does not tell."""
    layouts = configured_layouts()
    if len(layouts) > 1:
        from PySide6.QtDBus import QDBus, QDBusConnection, QDBusMessage

        call = QDBusMessage.createMethodCall("org.kde.keyboard", "/Layouts",
                                             "org.kde.KeyboardLayouts", "getLayout")
        reply = QDBusConnection.sessionBus().call(call, QDBus.CallMode.Block, 300)
        if reply.type() == QDBusMessage.MessageType.ReplyMessage and reply.arguments():
            return layouts, int(reply.arguments()[0])
        return layouts, gnome_active_index(layouts)
    return layouts, 0
