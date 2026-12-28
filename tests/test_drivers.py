from dataclasses import replace

import pytest

from mouse_programmer import actions as a
from mouse_programmer.actions import OFF, function, shortcut
from mouse_programmer.drivers import MODELS, compx, identify, redragon
from mouse_programmer.drivers.base import Changes, DpiSettings, DpiStage, Light
from mouse_programmer.drivers.compx import CompxDriver
from mouse_programmer.drivers.redragon import (HOLTEK_X39, PUYA_X39, REDRAGON_M908, UNKNOWN_CLONE,
                                               RedragonDriver, combo_macro, decode_dpi, encode_dpi,
                                               parse_combo)
from mouse_programmer.hid import HidNode, MouseError, MouseGone
from mouse_programmer.simulator import SimulatedCompx, SimulatedX39

COPY = shortcut(a.CTRL, 0x06)


def no_sleep(_seconds):
    pass


def x39(variant=PUYA_X39, **options):
    mouse = SimulatedX39(variant, **options)
    return mouse, RedragonDriver(mouse, variant, no_sleep)


def venus(**options):
    mouse = SimulatedCompx(**options)
    return mouse, CompxDriver(mouse, no_sleep)


def forget(_snapshot):
    pass


# --- reading ---------------------------------------------------------------------------------

@pytest.mark.parametrize("variant, options", [
    (PUYA_X39, {}), (REDRAGON_M908, {}), (HOLTEK_X39, {"high_address_bits": 0x60}),
])
def test_factory_state_is_read(variant, options):
    _mouse, driver = x39(variant, **options)
    state = driver.load()
    assert len(state.buttons) == 5
    assert len(state.buttons[0]) == 12 + len(driver.capabilities.other_buttons)
    for action, default in zip(state.buttons[0], driver.capabilities.defaults, strict=True):
        assert action == default or default is None


def test_reading_never_writes():
    mouse, driver = x39()
    before = bytes(mouse.memory)
    driver.load()
    assert mouse.writes == [] and bytes(mouse.memory) == before


def test_unknown_layout_is_refused():
    mouse, driver = x39()
    mouse.memory[0x40 + 0x42] = 0x55
    with pytest.raises(MouseError, match="does not understand"):
        driver.load()


def test_foreign_macro_is_shown_but_not_decoded():
    mouse, driver = x39()
    mouse.memory[0x478:0x478 + 200] = bytes([0x84, 4, 0, 4, 4, 0, 0x84, 5, 0, 4, 5, 0]).ljust(200, b"\0")
    mouse.memory[0x9A:0x9E] = bytes([0x91, 0, 1, 0])
    assert driver.load().buttons[0][0] == a.unknown(bytes([0x91, 0, 1, 0]), "Macro 1")


def test_buttons_on_the_mouse_are_noticed():
    mouse, driver = x39()
    before = driver.load()
    assert driver.poll() is None
    mouse.press_profile_button()
    mouse.press_dpi_button()
    after = driver.poll()
    assert after.active_profile == 1
    assert after.dpi[1].active == before.dpi[1].active + 1
    assert after.buttons == before.buttons and driver.poll() is None


# --- writing ---------------------------------------------------------------------------------

ASSIGNMENTS = [COPY, shortcut(0, 0x68), shortcut(a.CTRL | a.SHIFT | a.ALT | a.SUPER, 0x2B),
               shortcut(a.SHIFT, 0), function("back"), function("volume-up"), OFF]


@pytest.mark.parametrize("variant", [PUYA_X39, HOLTEK_X39, REDRAGON_M908])
@pytest.mark.parametrize("action", [*ASSIGNMENTS, shortcut(a.ALTGR, 0x14)])
def test_x39_round_trip(variant, action):
    mouse, driver = x39(variant)
    before = driver.load()
    after = driver.apply(Changes({(2, 4): action}), forget)
    assert after.buttons[2][4] == action
    others = [(p, n) for p in range(5) for n in range(len(after.buttons[p])) if (p, n) != (2, 4)]
    assert all(after.buttons[p][n] == before.buttons[p][n] for p, n in others)
    if action.kind == "keys" and action.key:
        assert mouse.play(2, 4) == [(action.mods, action.key)]


@pytest.mark.parametrize("make", [x39, lambda: x39(REDRAGON_M908), lambda: x39(HOLTEK_X39), venus])
def test_every_other_button_can_be_changed(make):
    _mouse, driver = make()
    before = driver.load().buttons[0]
    for n, name in enumerate(driver.capabilities.other_buttons, 12):
        if name == "left":
            continue
        after = driver.apply(Changes({(0, n): COPY}), forget).buttons[0]
        assert after == before[:n] + (COPY,) + before[n + 1:]
        before = after


@pytest.mark.parametrize("make", [x39, venus])
def test_the_last_left_click_stays(make):
    _mouse, driver = make()
    left, right = (12 + driver.capabilities.other_buttons.index(n) for n in ("left", "right"))
    before = driver.load()
    with pytest.raises(MouseError, match="left click"):
        driver.apply(Changes({(0, left): COPY}), forget)
    assert driver.load() == before
    swapped = driver.apply(Changes({(0, left): function("right"), (0, right): function("left")}), forget)
    assert swapped.buttons[0][left] == function("right")
    with pytest.raises(MouseError, match="left click"):
        driver.apply(Changes({(0, right): OFF}), forget)


def test_other_buttons_of_a_real_x39_pro():
    driver = x39()[1]
    state = driver.load()
    named = dict(zip(driver.capabilities.other_buttons, state.buttons[0][12:], strict=True))
    assert {name: action.code for name, action in named.items()} == {
        "left": "left", "right": "right", "wheel": "middle", "front": "fire", "dpi-up": "dpi-up",
        "dpi-down": "dpi-down", "profile": "profile-next", "wheel-up": "scroll-up",
        "wheel-down": "scroll-down"}


def test_only_the_changed_button_is_written():
    mouse, driver = x39()
    driver.apply(Changes({(0, 0): shortcut(0, 0x3A)}), forget)
    assert mouse.writes == [(0x9A, bytes([0x90, 0, 0x3A, 0]))]


def test_native_combos_need_no_macro():
    mouse, driver = x39(REDRAGON_M908)
    driver.apply(Changes({(0, 0): COPY}), forget)
    assert mouse.writes == [(0x9A, bytes([0x8F, 1, 6, 0]))]


def test_equal_shortcuts_share_a_macro():
    mouse, driver = x39()
    driver.apply(Changes({(p, 0): COPY for p in range(5)}), forget)
    driver.apply(Changes({(0, 1): COPY}), forget)
    assert {mouse.memory[base + 0x42 + 6 * 4 + 1] for base in redragon.PROFILES} == {0}
    assert mouse.memory[0x478 + 200] == 0xFF  # second slot is untouched


def test_macros_of_other_buttons_survive():
    mouse, driver = x39()
    foreign = bytes([0x84, 4, 0, 4, 4, 0, 0x84, 5, 0, 4, 5, 0]).ljust(200, b"\0")
    mouse.memory[0x478:0x478 + 200] = foreign
    mouse.memory[0x40 + 0x42 + 12:0x40 + 0x42 + 16] = bytes([0x91, 0, 1, 0])  # fire button
    driver.apply(Changes({(0, n): shortcut(a.CTRL, 4 + n) for n in range(12)}), forget)
    assert mouse.memory[0x478:0x478 + 200] == foreign


def test_more_shortcuts_than_macro_slots():
    mouse, driver = x39()
    changes = {(p, n): shortcut(a.CTRL, 4 + p * 12 + n) for p in range(5) for n in range(12)}
    state = driver.apply(Changes(changes), forget)
    assert all(state.buttons[p][n] == action for (p, n), action in changes.items())
    assert all(mouse.play(p, n) == [(a.CTRL, action.key)] for (p, n), action in changes.items())
    codes = [mouse.memory[base + 0x42 + (6 + n) * 4] for base in redragon.PROFILES for n in range(12)]
    assert codes.count(0x91) == 20 and codes.count(0x8F) == 40  # macros first, they are quicker


def test_running_out_of_macro_slots_changes_nothing():
    mouse, driver = x39(replace(UNKNOWN_CLONE, macro_slots=20))
    changes = {(p, n): shortcut(a.CTRL, 4 + p * 12 + n) for p in range(2) for n in range(12)}
    with pytest.raises(MouseError, match="limit"):
        driver.apply(Changes(changes), forget)
    assert mouse.writes == []
    # 20 fit, and replacing them frees their slots again
    first = dict(list(changes.items())[:20])
    driver.apply(Changes(first), forget)
    state = driver.apply(Changes({key: shortcut(a.ALT, 4 + i) for i, key in enumerate(first)}), forget)
    assert state.buttons[0][0] == shortcut(a.ALT, 4)


def test_backup_comes_first_and_can_be_restored():
    mouse, driver = x39()
    driver.apply(Changes({(0, 0): COPY}), forget)
    with_copy, saved, writes_at_backup = driver.load(), [], []

    def backup(snapshot):
        saved.append(snapshot)
        writes_at_backup.append(len(mouse.writes))

    count = len(mouse.writes)
    driver.apply(Changes({(0, 0): shortcut(a.ALT, 0x2B), (3, 3): OFF}), backup)
    assert writes_at_backup == [count]
    assert driver.restore(saved[0], forget) == with_copy
    assert mouse.play(0, 0) == [(a.CTRL, 0x06)]


def test_failed_write_is_noticed():
    mouse, driver = x39()
    driver.load()
    original = mouse.set_feature
    mouse.set_feature = lambda r: original(r) if r[1] != 0xF3 else None
    with pytest.raises(MouseError, match="did not store"):
        driver.apply(Changes({(0, 0): OFF}), forget)


# --- DPI -------------------------------------------------------------------------------------

def test_dpi_encoding_matches_documented_values():
    for dpi, raw in ((200, 4), (800, 16), (16000, 0x140), (16100, 0x80A1), (32000, 0x8140)):
        assert encode_dpi(dpi, 50) == raw and decode_dpi(raw, 50) == dpi


def test_dpi_round_trip():
    _mouse, driver = x39()
    stages = tuple(DpiStage(i != 4, 400 * (i + 1)) for i in range(5))
    wanted = DpiSettings(stages, 2)
    assert driver.apply(Changes(dpi={1: wanted}), forget).dpi[1] == wanted


@pytest.mark.parametrize("saved_on, expected", [
    ((1, 1, 1, 1, 1), 0),   # the saved stage 5 is gone, so the first one is used
    ((0, 0, 1, 1, 1), 2),
    ((0, 0, 0, 1, 1), 1),   # none of the saved ones can be used: left as it is
])
def test_restoring_more_dpi_stages_than_there_are(saved_on, expected):
    mouse, driver = x39()
    for i, on in enumerate(saved_on):
        mouse.memory[0x44 + 6 * i] = on
    mouse.memory[0x42] = 4
    driver.load()
    snapshot = driver.snapshot()
    for i in range(5):
        mouse.memory[0x44 + 6 * i] = 1
    mouse.memory[0x40], mouse.memory[0x42] = 3, 1
    dpi = driver.restore(snapshot, forget).dpi[0]
    assert len(dpi.stages) == 3 and dpi.active == expected and dpi.stages[expected].enabled
    assert driver.load().dpi[0] == dpi


def test_disabling_the_dpi_stage_in_use_is_refused():
    mouse, driver = x39()
    stages = tuple(DpiStage(False, 800) for _ in range(5))
    with pytest.raises(MouseError, match="switched on"):
        driver.apply(Changes(dpi={0: DpiSettings(stages, 0)}), forget)
    assert mouse.writes == []


# --- lighting --------------------------------------------------------------------------------

def test_light_is_read():
    # as found on a real X-39 Pro
    light = x39()[1].load().light
    assert light[0] == Light("breathing", (255, 0, 0), brightness=2, speed=5)
    assert light[1].color == (0, 0, 255)


@pytest.mark.parametrize("variant", [PUYA_X39, HOLTEK_X39, REDRAGON_M908])
@pytest.mark.parametrize("effect", ["off", "solid", "breathing", "blinking", "rainbow"])
def test_light_round_trip(variant, effect):
    _mouse, driver = x39(variant)
    before, wanted = driver.load(), Light(effect, (1, 2, 3), 3, 8)
    after = driver.apply(Changes(light={3: wanted}), forget)
    assert after.light[3] == wanted
    assert after.light[:3] == before.light[:3] and after.buttons == before.buttons


def test_light_bytes():
    mouse, driver = x39()
    driver.apply(Changes(light={0: Light("solid", (0x12, 0x34, 0x56), 3, 8)}), forget)
    assert mouse.writes == [(0x448, bytes.fromhex("80 123456 01 01 01 03"))]


def test_unknown_effect_survives_a_new_colour():
    mouse, driver = x39()
    mouse.memory[0x44C:0x450] = bytes([7, 9, 5, 6])
    light = driver.load().light[0]
    assert light.effect == ""
    driver.apply(Changes(light={0: Light("", (9, 9, 9), light.brightness, light.speed)}), forget)
    assert mouse.memory[0x448:0x450] == bytes([0x80, 9, 9, 9, 7, 9, 5, 6])


def test_light_is_part_of_the_backup():
    for _mouse, driver in (x39(), venus()):
        before, saved = driver.load(), []
        driver.apply(Changes(light={0: Light("off", (1, 1, 1), 1, 1)}), saved.append)
        assert driver.restore(saved[0], forget) == before


def test_venus_light():
    mouse, driver = venus()
    assert driver.load().light == (Light("solid", (255, 0, 255), 3, 3),)
    wanted = Light("breathing", (255, 0, 0), 5, 5)
    assert driver.apply(Changes(light={0: wanted}), forget).light == (wanted,)
    assert mouse.memory[0x54:0x5E] == bytes.fromhex("ff000056 0253 ff56 0154")


# --- Venus Pro family --------------------------------------------------------------------------

def test_venus_factory_state_is_read():
    _mouse, driver = venus()
    buttons = driver.load().buttons
    assert len(buttons) == 1 and buttons[0][:12] == tuple(shortcut(0, 0x1E + n) for n in range(12))
    assert buttons[0][12:15] == (function("left"), function("right"), function("middle"))


@pytest.mark.parametrize("action", [x for x in ASSIGNMENTS if x != shortcut(a.SHIFT, 0)])
def test_venus_round_trip(action):
    _mouse, driver = venus()
    before = driver.load().buttons[0]
    after = driver.apply(Changes({(0, 8): action}), forget).buttons[0]
    assert after == before[:8] + (action,) + before[9:]


def test_venus_events_match_captured_traffic():
    # Shift+1 as recorded from the Windows software
    block = compx.encode_events(shortcut(a.SHIFT, 0x1E))
    assert block[:-1] == bytes.fromhex("04 800200 811e00 400200 411e00") and compx.checksum_ok(block)


def test_venus_restore():
    _mouse, driver = venus()
    before, saved = driver.load(), []
    driver.apply(Changes({(0, 0): COPY, (0, 5): OFF}), saved.append)
    assert driver.restore(saved[0], forget) == before


def test_sleeping_wireless_mouse():
    assert venus(asleep_for=1)[1].load()
    with pytest.raises(MouseGone, match="wake"):
        venus(asleep_for=9)[1].load()


# --- helpers ----------------------------------------------------------------------------------

def test_combo_macro_matches_the_verified_one():
    # Shift+C, checked on real hardware by the x39tool project (there with a longer hold time)
    assert combo_macro(a.SHIFT, 6)[:18] == bytes.fromhex("84e100 840600 060300 040600 04e100 000000")
    assert parse_combo(combo_macro(a.CTRL | a.ALTGR, 0x4C)) == (a.CTRL | a.ALTGR, 0x4C)
    assert parse_combo(b"\xff" * 8) is None and parse_combo(bytes(8)) is None


X39_DESCRIPTOR = bytes.fromhex(
    "050c0901a1018501050c19002aff0f150026ff0f751095028100750895038101c0"
    "06a0ff0901a10185020902150026ff007508950fb10285030903953fb102850409"
    "0495ffb1028505090596ff03b1028506090696ff07b10285070907950781008508090895078100c0")


def test_identification():
    def node(vendor, product, descriptor=X39_DESCRIPTOR):
        return HidNode("/dev/hidraw0", vendor, product, "", descriptor)

    assert identify(node(0x36B7, 0xFD13)) is MODELS[0x36B7, 0xFD13]
    assert identify(node(0x36B7, 0xFD13, b"\x05\x01\x09\x02")) is None  # its pointer interface
    assert identify(node(0x1234, 0x5678)).known is False                # same firmware, new brand
    assert identify(node(0x1234, 0x5678, b"\x05\x01")) is None
