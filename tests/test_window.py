"""Drives the real window (off-screen) and the logic behind it against a simulated mouse."""

import os
import subprocess
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
pytest.importorskip("PySide6")

import PySide6.QtQuick  # noqa: E402,F401
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication, QKeyEvent  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

import mouse_programmer  # noqa: E402
from mouse_programmer import access  # noqa: E402
from mouse_programmer import actions as a  # noqa: E402
from mouse_programmer.backend import Backend  # noqa: E402
from mouse_programmer.drivers import MODELS, FoundMouse  # noqa: E402
from mouse_programmer.hid import HidNode, MouseError, MouseGone  # noqa: E402
from mouse_programmer.keys import Layout  # noqa: E402
from mouse_programmer.simulator import SimulatedCompx, SimulatedX39  # noqa: E402

CTRL, SHIFT, C, X = 29 + 8, 42 + 8, 46 + 8, 45 + 8  # scan codes
ALTGR, CAPS_LOCK, LESS_THAN = 100 + 8, 58 + 8, 86 + 8


class Node(HidNode):
    accessible = True


class Desk:
    """A computer with a (simulated) mouse that can be plugged in and out."""

    def __init__(self, tmp_path, usb_id=(0x36B7, 0xFD13), transport=None, threaded=False):
        self.transport = transport or SimulatedX39()
        desk = self

        class Mouse(FoundMouse):
            def open(self):
                return self.model.open(desk.transport)

        self.mouse = Mouse(Node("/dev/null", *usb_id, "", b""), MODELS[usb_id])
        self.plugged = [self.mouse]
        self.layout = 1
        self.messages = []
        self.backend = Backend(
            find=lambda: list(self.plugged),
            layouts=lambda: ([Layout("de", "neo"), Layout("us")], self.layout),
            threaded=threaded, backup_root=tmp_path)
        self.backend.message.connect(lambda text, bad: self.messages.append((text, bad)))
        self.backend.search()


@pytest.fixture(scope="module")
def app():
    return QGuiApplication.instance() or QGuiApplication([])


@pytest.fixture
def desk(app, tmp_path):
    return Desk(tmp_path)


@pytest.fixture
def window(app, desk):
    engine = QQmlApplicationEngine()
    warnings = []
    engine.warnings.connect(lambda found: warnings.extend(w.toString() for w in found))
    engine.setInitialProperties({"backend": desk.backend})
    engine.load(QUrl.fromLocalFile(str(Path(mouse_programmer.__file__).parent / "qml/Main.qml")))
    root = engine.rootObjects()[0]
    QTest.qWait(50)
    yield root
    assert warnings == []
    desk.backend.discard()  # or it would ask before closing
    root.close()
    engine.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def items(window):
    pending = [window.contentItem()]
    while pending:
        item = pending.pop()
        yield item
        pending += item.childItems()


def click_item(window, item):
    center = item.mapToScene(item.boundingRect().center()).toPoint()
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=center)
    QTest.qWait(20)


def click(window, text):
    for item in items(window):
        if item.isVisible() and item.property("text") == text \
                and item.metaObject().indexOfSignal("clicked()") >= 0:
            return click_item(window, item)
    raise AssertionError(f"no button {text!r}")


def key(window, scan_code, press=True):
    kind = QEvent.Type.KeyPress if press else QEvent.Type.KeyRelease
    event = QKeyEvent(kind, Qt.Key.Key_unknown, Qt.KeyboardModifier.NoModifier, scan_code, 0, 0)
    QCoreApplication.sendEvent(window, event)


def wait_for(condition):
    for _ in range(500):
        if condition():
            return True
        QTest.qWait(10)
    return False


# --- through the window -------------------------------------------------------------------------

def test_record_and_save(desk, window):
    window.requestActivate()
    QTest.qWait(50)
    click_item(window, next(i for i in items(window) if i.objectName() == "key2"))
    assert desk.backend.button == 1
    click(window, "Record shortcut")
    assert desk.backend.recording
    key(window, CTRL)
    key(window, SHIFT)
    assert desk.backend.heldCaps == ["Ctrl", "Shift"]
    key(window, C)
    assert not desk.backend.recording
    assert desk.backend.buttons[1]["caps"] == ["Ctrl", "Shift", "C"]
    assert desk.transport.writes == []
    QTest.qWait(200)  # the save bar slides in
    click(window, "Save to mouse")
    assert desk.transport.play(0, 1) == [(a.CTRL | a.SHIFT, 0x06)]
    assert desk.backend.changeCount == 0
    assert desk.messages == [("Saved to the mouse.", False)]


def test_click_a_common_shortcut_and_discard(desk, window):
    click(window, "Paste")
    assert desk.backend.buttons[0]["caps"] == ["Ctrl", "V"]
    QTest.qWait(200)  # the save bar slides in
    click(window, "Discard")
    assert desk.backend.buttons[0]["caps"] == ["1"] and desk.backend.changeCount == 0


def test_both_drawings_of_a_button_select_it(desk, window):
    for name, button in (("key12", 11), ("small1", 0), ("small6", 5), ("key3", 2), ("small11", 10)):
        click_item(window, next(i for i in items(window) if i.objectName() == name))
        assert desk.backend.button == button


def test_every_button_of_the_mouse_can_be_clicked(desk, window):
    names = desk.backend._driver.capabilities.other_buttons
    assert len(names) == 9
    for n, name in enumerate(names, 12):
        click_item(window, next(i for i in items(window) if i.objectName() == name))
        assert desk.backend.button == n
        assert desk.backend.buttons[n]["part"] == name


def test_reassign_the_front_button(desk, window):
    click_item(window, next(i for i in items(window) if i.objectName() == "front"))
    click(window, "Copy")
    QTest.qWait(200)
    click(window, "Save to mouse")
    assert desk.transport.memory[0x40 + 0x42 + 3 * 4] == 0x91
    assert desk.backend.buttons[15]["caps"] == ["Ctrl", "C"]
    desk.backend.resetButton()
    assert desk.backend.buttons[15]["label"] == "Triple click"


def test_change_the_light(desk, window):
    click(window, "Light")
    click(window, "Solid")
    click(window, "High")
    desk.backend.setColor("#00FF80")
    QTest.qWait(200)
    click(window, "Save to mouse")
    assert desk.transport.memory[0x448:0x450] == bytes.fromhex("80 00ff80 01 04 01 03")


def test_restore_through_the_menu(desk, window):
    desk.backend.chooseFunction("back")
    desk.backend.save()
    assert desk.transport.memory[0x9A] == 0x84
    QTest.mouseClick(window, Qt.MouseButton.LeftButton, pos=QPoint(window.width() - 39, 41))
    QTest.qWait(300)
    click(window, "Restore a backup…")
    QTest.qWait(300)
    click(window, desk.backend.backups[0])
    assert desk.messages[-1] == ("Backup restored.", False)
    assert desk.transport.memory[0x9A] == 0x90
    QTest.qWait(300)


def test_closing_asks_about_unsaved_changes(desk, window):
    desk.backend.chooseFunction("back")
    window.close()
    QTest.qWait(300)
    assert window.isVisible() and desk.transport.writes == []
    click(window, "Cancel")
    QTest.qWait(300)
    assert window.isVisible() and desk.backend.changeCount == 1
    window.close()
    QTest.qWait(300)
    click(window, "Save")
    assert not window.isVisible() and desk.transport.memory[0x9A] == 0x84


def test_closing_and_discarding(desk, window):
    desk.backend.chooseFunction("back")
    window.close()
    QTest.qWait(300)
    click(window, "Discard")  # the one in the dialog, which lies above the other
    assert not window.isVisible() and desk.transport.writes == []


def test_window_stays_open_if_saving_fails(desk, window):
    desk.backend.selectButton(12)  # the left click, which cannot be given away
    desk.backend.chooseFunction("mute")
    window.close()
    QTest.qWait(300)
    click(window, "Save")
    assert window.isVisible() and desk.backend.changeCount == 1
    desk.backend.discard()
    desk.backend.selectButton(0)
    desk.backend.chooseFunction("back")
    desk.backend.save()
    assert window.isVisible()  # an ordinary save later on does not close it


def test_closing_without_changes(desk, window):
    window.close()
    assert not window.isVisible()


@pytest.mark.parametrize("typed", ["1250", "1.250", "1,250", "1 250"])
def test_typing_a_dpi_value(desk, window, typed):
    window.setProperty("page", "dpi")
    QTest.qWait(50)
    field = next(i for i in items(window) if i.isVisible() and i.property("text") == "500"
                 and i.metaObject().indexOfProperty("validator") >= 0)
    click_item(window, field)
    field.selectAll()
    for char in typed:
        QTest.keyClick(window, char)
    QTest.keyClick(window, Qt.Key.Key_Return)
    assert desk.backend.dpiStages[0]["dpi"] == 1250


def test_every_page_and_state_shows_without_warnings(desk, window):
    for page in ("light", "dpi", "keys"):
        window.setProperty("page", page)
        for effect in ("off", "solid", "breathing", "blinking", "rainbow"):
            desk.backend.setEffect(effect)
            QTest.qWait(20)
    desk.backend.discard()
    desk.plugged.clear()
    desk.backend.search()
    QTest.qWait(20)
    assert desk.backend.status == "none"
    desk.plugged.append(desk.mouse)
    desk.backend.search()
    QTest.qWait(20)
    assert desk.backend.status == "ready"


# --- logic --------------------------------------------------------------------------------------

def test_presets_follow_the_keyboard_layout(desk):
    copy = [p["label"] for p in desk.backend.presets].index("Copy")
    desk.layout = 0  # switch the desktop to Neo
    desk.backend.refreshLayout()
    desk.backend.choosePreset(copy)
    desk.backend.save()
    assert desk.transport.play(0, 0) == [(a.CTRL, 0x15)]
    assert desk.backend.buttons[0]["caps"] == ["Ctrl", "C"]


def test_layout_switched_while_the_window_is_open(desk):
    copy = [p["label"] for p in desk.backend.presets].index("Copy")
    desk.layout = 0
    desk.backend.watchLayout()  # what the window does every second
    assert desk.backend.layoutNote.endswith("active keyboard layout (de neo).")
    desk.layout = 1
    desk.backend.choosePreset(copy)  # before the next look
    assert desk.backend.buttons[0]["caps"] == ["Ctrl", "C"]
    desk.backend.save()
    assert desk.transport.play(0, 0) == [(a.CTRL, 0x06)]


def test_window_watches_the_layout(desk, window):
    window.requestActivate()
    QTest.qWait(50)
    desk.layout = 0
    assert wait_for(lambda: "de neo" in desk.backend.layoutNote)


def test_desktop_that_does_not_tell_the_active_layout(desk):
    desk.layout = None
    desk.backend.refreshLayout()
    assert desk.backend.layoutNote == "Key names follow your first keyboard layout (de neo)."


@pytest.mark.parametrize("others, copy", [((), 0x06), ((Layout("de", "neo"),), 0x15)])
@pytest.mark.parametrize("name", ["ru", "ua", "gr"])
def test_common_shortcuts_without_latin_letters(desk, name, others, copy):
    count = len(desk.backend.presets)
    desk.backend._layouts = lambda: ([Layout(name), *others], 0)
    desk.backend.refreshLayout()
    labels = [p["label"] for p in desk.backend.presets]
    assert len(labels) == count
    desk.backend.choosePreset(labels.index("Copy"))
    desk.backend.save()
    assert desk.transport.play(0, 0) == [(a.CTRL, copy)]


def test_right_hand_modifiers_are_shown(desk):
    desk.transport.memory[0x9A:0xA2] = bytes([0x90, 0, 0xE4, 0, 0x8F, 0x10, 0x06, 0])
    desk.backend.reload()
    assert [b["caps"] for b in desk.backend.buttons[:2]] == [["Right Ctrl"], ["Right Ctrl", "C"]]
    desk.backend.selectButton(1)
    assert desk.backend.draftModifiers == a.CTRL
    desk.backend.chooseKey(0x1B)
    assert desk.backend.buttons[1]["caps"] == ["Ctrl", "X"]


def test_shortcut_is_also_named_in_the_other_layout(desk):
    desk.layout = 0
    desk.backend.refreshLayout()
    desk.backend.toggleModifier(a.CTRL)
    desk.backend.chooseKey(0x06)
    assert desk.backend.buttons[0]["caps"] == ["Ctrl", "Ä"]
    assert desk.backend.otherLayouts == "Ctrl + C with the us layout"
    desk.backend.chooseKey(0x3A)  # F1 is F1 everywhere
    assert desk.backend.otherLayouts == ""


def test_tapping_a_modifier_binds_it(desk):
    desk.backend.startRecording()
    desk.backend.keyPressed(SHIFT)
    desk.backend.keyReleased(SHIFT)
    assert not desk.backend.recording and desk.backend.buttons[0]["caps"] == ["Shift"]


def test_modifier_the_mouse_cannot_send(app, tmp_path):
    desk = Desk(tmp_path, (0x25A7, 0xFA08), SimulatedCompx())
    desk.backend.startRecording()
    desk.backend.keyPressed(ALTGR)
    assert "cannot send AltGr" in desk.messages[-1][0]
    desk.backend.keyPressed(C)
    assert desk.backend.recording and desk.backend.changeCount == 0
    desk.backend.keyReleased(C)
    desk.backend.keyReleased(ALTGR)
    desk.backend.keyPressed(C)
    assert desk.backend.buttons[0]["caps"] == ["C"]


def test_extra_shift_keys_of_neo(desk):
    desk.layout = 0
    desk.backend.refreshLayout()
    desk.backend.startRecording()
    desk.backend.keyPressed(CAPS_LOCK)  # Mod3
    assert "cannot send Mod3" in desk.messages[-1][0]
    desk.backend.keyPressed(C)
    assert desk.backend.recording and desk.backend.changeCount == 0
    desk.backend.keyReleased(CAPS_LOCK)
    desk.backend.keyPressed(LESS_THAN)  # the left Mod4
    assert desk.backend.heldCaps == ["Mod4"]
    desk.backend.keyPressed(C)
    assert desk.backend._action(0) == a.shortcut(a.ALTGR, 0x06)


def test_letting_go_of_one_of_two_modifiers_keeps_recording(desk):
    desk.backend.startRecording()
    for code in (CTRL, SHIFT):
        desk.backend.keyPressed(code)
    desk.backend.keyReleased(SHIFT)
    assert desk.backend.recording and desk.backend.heldCaps == ["Ctrl"]
    desk.backend.keyPressed(X)
    assert desk.backend.buttons[0]["caps"] == ["Ctrl", "X"]


def test_building_a_shortcut_from_parts(desk):
    desk.backend.chooseFunction("mute")
    desk.backend.toggleModifier(a.CTRL)
    desk.backend.toggleModifier(a.ALT)
    assert desk.backend.draftModifiers == a.CTRL | a.ALT
    desk.backend.chooseKey(0x4C)
    assert desk.backend.buttons[0]["caps"] == ["Ctrl", "Alt", "Delete"]


def test_going_back_to_the_stored_value_is_no_change(desk):
    desk.backend.chooseFunction("off")
    assert desk.backend.changeCount == 1 and desk.backend.canReset
    desk.backend.resetButton()
    assert desk.backend.changeCount == 0 and not desk.backend.canReset


def test_profiles_are_edited_separately(desk):
    desk.backend.chooseFunction("back")
    desk.backend.selectProfile(2)
    assert desk.backend.buttons[0]["caps"] == ["1"]
    desk.backend.chooseFunction("forward")
    desk.backend.save()
    desk.backend.selectProfile(0)
    assert desk.backend.buttons[0]["icon"] == "back"


def test_window_follows_the_profile_button(desk):
    desk.transport.press_profile_button()
    desk.backend.search()
    assert (desk.backend.activeProfile, desk.backend.profile) == (1, 1)
    desk.backend.chooseFunction("back")  # with unsaved changes it stays where it is
    desk.transport.press_profile_button()
    desk.backend.search()
    assert (desk.backend.activeProfile, desk.backend.profile) == (2, 1)
    assert desk.backend.changeCount == 1


def test_restoring_a_backup(desk):
    desk.backend.chooseFunction("back")
    desk.backend.save()
    assert len(desk.backend.backups) == 1
    desk.backend.restoreBackup(0)
    assert desk.backend.buttons[0]["caps"] == ["1"]
    assert len(desk.backend.backups) == 2  # restoring can be undone, too


def test_light_belongs_to_a_profile(desk):
    desk.backend.selectProfile(1)
    desk.backend.setColor("not a colour")
    assert desk.backend.changeCount == 0
    desk.backend.setColor("#123456")
    assert desk.backend.profileColors == ["#ff0000", "#123456", "#00ff00", "#ff00ff", "#ffff00"]
    desk.backend.setColor("0000ff")  # what it was
    assert desk.backend.changeCount == 0
    desk.backend.setEffect("rainbow")
    assert desk.backend.profileColors[1] == "" and not desk.backend.light["hasColor"]
    desk.backend.save()
    desk.backend.selectProfile(0)
    assert desk.backend.light["effect"] == "breathing"


def test_every_option_has_an_icon(desk):
    drawn = (Path(mouse_programmer.__file__).parent / "qml/Icon.qml").read_text()
    needed = [o["icon"] for o in desk.backend.presets + desk.backend.functions]
    needed += [e["code"] for e in desk.backend.lightOptions["effects"]]
    assert [name for name in needed if f'"{name}":' not in drawn] == []


def test_dpi_stage_in_use_stays_on(desk):
    active = desk.backend.dpiStages.index(next(s for s in desk.backend.dpiStages if s["active"]))
    desk.backend.enableDpi(active, False)
    assert desk.backend.changeCount == 0
    desk.backend.setDpi(active, 1250)
    desk.backend.save()
    assert desk.backend.dpiStages[active]["dpi"] == 1250


def test_unplugging_while_saving(desk):
    def gone(_report):
        raise MouseGone("The mouse stopped answering.")

    desk.backend.chooseFunction("back")
    desk.transport.set_feature = gone
    desk.backend.save()
    assert desk.messages[-1][1] and desk.backend.status == "none"


def test_dpi_button_is_not_overruled_by_an_edit(desk):
    desk.backend.setDpi(2, 3000)
    desk.transport.press_dpi_button()
    desk.backend.search()
    assert desk.backend.dpiStages[2]["active"]
    desk.transport.press_dpi_button()  # not noticed before saving
    desk.backend.save()
    assert desk.transport.memory[0x42] == 3
    assert desk.backend.dpiStages[2]["dpi"] == 3000 and desk.backend.dpiStages[3]["active"]
    desk.backend.setDpi(2, 2000)
    desk.backend.activateDpi(0)  # chosen here, so this is what counts
    desk.transport.press_dpi_button()
    desk.backend.save()
    assert desk.transport.memory[0x42] == 0


def test_switching_to_a_dpi_stage_that_is_being_turned_off(desk):
    desk.backend.enableDpi(2, False)
    desk.transport.press_dpi_button()
    desk.backend.search()
    assert desk.backend.dpiStages[2] == {"dpi": 1600, "enabled": True, "active": True}
    desk.backend.save()
    assert not desk.messages[-1][1]
    assert desk.transport.memory[0x42] == 2 and desk.transport.memory[0x44 + 12] == 1


def test_changes_survive_a_sleeping_mouse(app, tmp_path):
    desk = Desk(tmp_path, (0x25A7, 0xFA07), SimulatedCompx())
    desk.backend.chooseFunction("back")
    desk.transport._ignore = 6
    desk.backend.save()
    assert "does not answer" in desk.messages[-1][0]
    desk.backend.search()  # still asleep
    assert desk.backend.status == "failed"
    desk.backend.reload()  # "Try again"
    assert desk.backend.status == "ready" and desk.backend.changeCount == 1
    desk.backend.save()
    assert desk.backend.changeCount == 0 and desk.backend.buttons[0]["icon"] == "back"


def test_changes_are_only_for_the_mouse_they_were_made_for(desk):
    desk.backend.selectProfile(2)
    desk.backend.chooseFunction("back")
    desk.plugged.clear()
    desk.backend.search()
    desk.plugged.append(desk.mouse)
    desk.backend.search()
    assert (desk.backend.changeCount, desk.backend.profile) == (1, 2)
    node = Node("/dev/null", 0x25A7, 0xFA08, "", b"")
    desk.transport, desk.plugged[0] = SimulatedCompx(), type(desk.mouse)(node, MODELS[0x25A7, 0xFA08])
    desk.backend.search()
    assert desk.backend.status == "ready" and desk.backend.changeCount == 0


@pytest.mark.parametrize("usb_id, make", [((0x36B7, 0xFD13), SimulatedX39),
                                          ((0x25A7, 0xFA08), SimulatedCompx)])
def test_quick_replug_under_the_same_name(app, tmp_path, usb_id, make):
    def gone(*_args):
        raise MouseGone("The mouse was disconnected.")

    desk = Desk(tmp_path, usb_id, make())
    desk.backend.chooseFunction("back")
    old, desk.transport = desk.transport, make()
    old.read_input = old.set_feature = old.get_feature = gone
    desk.backend.search()
    assert old.closed and desk.backend.status == "ready" and desk.backend.changeCount == 1
    desk.backend.save()
    assert desk.messages == [("Saved to the mouse.", False)]


def test_partly_failed_save_shows_what_is_stored(desk):
    original, stored = desk.transport.set_feature, []

    def only_the_first(report):
        if report[1] != 0xF3 or not stored:
            original(report)
        stored.extend([report] if report[1] == 0xF3 else [])

    desk.transport.set_feature = only_the_first
    desk.backend.chooseFunction("back")
    desk.backend.selectButton(1)
    desk.backend.chooseFunction("forward")
    desk.backend.save()
    assert desk.messages[-1][1] and desk.backend.changeCount == 1
    desk.backend.discard()
    assert desk.backend.buttons[0]["icon"] == "back"
    assert desk.backend.buttons[1]["caps"] == ["2"]


def test_backups_of_cable_and_receiver_are_shared(app, tmp_path):
    cable = Desk(tmp_path, (0x25A7, 0xFA08), SimulatedCompx())
    cable.backend.chooseFunction("back")
    cable.backend.save()
    wireless = Desk(tmp_path, (0x25A7, 0xFA07), cable.transport)
    wireless.backend.restoreBackup(0)
    assert wireless.backend.buttons[0]["caps"] == ["1"]
    assert len(wireless.backend.backups) == 2


def test_left_click_cannot_be_lost(desk):
    desk.backend.selectButton(12)
    desk.backend.chooseFunction("mute")
    desk.backend.save()
    text, bad = desk.messages[-1]
    assert bad and "left click" in text
    assert desk.transport.writes == [] and desk.backend.changeCount == 1


def test_failed_save_keeps_the_changes(desk):
    original = desk.transport.set_feature
    desk.transport.set_feature = lambda r: original(r) if r[1] != 0xF3 else None
    desk.backend.chooseFunction("back")
    desk.backend.save()
    assert desk.messages[-1][1] and desk.backend.changeCount == 1
    assert desk.backend.status == "ready"


def test_mouse_without_profiles_and_dpi(app, tmp_path):
    desk = Desk(tmp_path, (0x25A7, 0xFA08), SimulatedCompx())
    assert desk.backend.profileCount == 1 and not desk.backend.hasDpi
    assert "Mod4" not in [m["label"] for m in desk.backend.modifiers]
    desk.backend.chooseFunction("off")
    desk.backend.toggleModifier(a.SHIFT)  # cannot stand alone on this mouse
    assert desk.backend.buttons[0]["kind"] == "off"
    desk.backend.chooseKey(0x68)
    assert desk.backend.buttons[0]["caps"] == ["Shift", "F13"]


def test_works_in_the_background(app, tmp_path):
    desk = Desk(tmp_path, threaded=True)
    assert desk.backend.status == "loading"
    assert wait_for(lambda: desk.backend.status == "ready")
    desk.backend.chooseFunction("back")
    desk.backend.save()
    assert desk.backend.status == "saving"
    assert wait_for(lambda: desk.backend.status == "ready")
    assert desk.transport.memory[0x9A] == 0x84
    desk.backend.shutdown()
    assert desk.transport.closed


@pytest.mark.parametrize("code, stderr, message", [
    (0, "", None), (126, "", None),
    (127, "Error: No authentication agent found.\n", "No authentication agent found. The README"),
    (1, "", "unknown error"),
])
def test_setting_up_access(monkeypatch, code, stderr, message):
    monkeypatch.setattr(access.shutil, "which", lambda name: name)
    monkeypatch.setattr(access.subprocess, "run", lambda *args, **options:
                        subprocess.CompletedProcess(args, code, "", stderr))
    if message:
        with pytest.raises(MouseError, match=message):
            access.install()
    else:
        assert access.install() == (code == 0)


def test_access_rule():
    text = access.rules([(0x1234, 0xABCD)])
    assert 'ATTRS{idVendor}=="36b7", ATTRS{idProduct}=="fd13"' in text
    assert 'ATTRS{idVendor}=="1234", ATTRS{idProduct}=="abcd"' in text
    assert all(line.startswith(("#", "KERNEL==")) for line in text.splitlines())


