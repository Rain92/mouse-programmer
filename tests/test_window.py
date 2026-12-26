"""Drives the real window (off-screen) and the logic behind it against a simulated mouse."""

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
pytest.importorskip("PySide6")

import PySide6.QtQuick  # noqa: E402,F401
from PySide6.QtCore import QCoreApplication, QEvent, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication, QKeyEvent  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

import mouse_programmer  # noqa: E402
from mouse_programmer import access  # noqa: E402
from mouse_programmer import actions as a  # noqa: E402
from mouse_programmer.backend import Backend  # noqa: E402
from mouse_programmer.drivers import MODELS, FoundMouse  # noqa: E402
from mouse_programmer.hid import HidNode, MouseGone  # noqa: E402
from mouse_programmer.keys import Layout  # noqa: E402
from mouse_programmer.simulator import SimulatedCompx, SimulatedX39  # noqa: E402

CTRL, SHIFT, C, X = 29 + 8, 42 + 8, 46 + 8, 45 + 8  # scan codes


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


def test_access_rule():
    text = access.rules([(0x1234, 0xABCD)])
    assert 'ATTRS{idVendor}=="36b7", ATTRS{idProduct}=="fd13"' in text
    assert 'ATTRS{idVendor}=="1234", ATTRS{idProduct}=="abcd"' in text
    assert all(line.startswith(("#", "KERNEL==")) for line in text.splitlines())


