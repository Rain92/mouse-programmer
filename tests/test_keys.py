import subprocess

import pytest

from mouse_programmer import actions as a
from mouse_programmer import keys
from mouse_programmer.keys import Keymap, Layout

NEO, GERMAN = Keymap(Layout("de", "neo")), Keymap(Layout("de"))
needs_xkb = pytest.mark.skipif(not NEO._symbols, reason="libxkbcommon is not installed")


@needs_xkb
def test_same_key_has_the_name_printed_on_it():
    assert NEO.caps(a.shortcut(a.CTRL, 0x15)) == ["Ctrl", "C"]
    assert GERMAN.caps(a.shortcut(a.CTRL, 0x15)) == ["Ctrl", "R"]
    assert GERMAN.label(0x1C) == "Z" and GERMAN.label(0x1D) == "Y"


@needs_xkb
def test_letters_are_found_where_the_layout_has_them():
    assert NEO.usage_for("c") == 0x15
    assert GERMAN.usage_for("c") == 0x06


@needs_xkb
def test_extra_shift_keys():
    assert NEO.label(0x39) == "Mod3" and NEO.modifier_label(a.ALTGR) == "Mod4"
    assert GERMAN.label(0x39) == "Caps Lock" and GERMAN.modifier_label(a.ALTGR) == "AltGr"


def test_works_without_xkbcommon(monkeypatch):
    monkeypatch.setattr(keys, "_symbols", lambda layout: {})
    keymap = Keymap(Layout("de"))
    assert keymap.label(0x06) == "C" and keymap.usage_for("z") == 0x1D


def test_scan_codes():
    assert keys.usage_from_scancode(46 + 8) == 0x06  # C on a US keyboard
    assert keys.usage_from_scancode(97 + 8) == 0xE4
    assert keys.usage_from_scancode(9999) is None


def test_every_choice_has_a_distinct_label():
    for keymap in (NEO, GERMAN, Keymap()):
        labels = [label for _usage, label in keymap.choices()]
        assert len(labels) == len(set(labels))


def test_kde_configuration(tmp_path):
    path = tmp_path / "kxkbrc"
    path.write_text("[Layout]\nDisplayNames=,\nLayoutList=de,de\nUse=true\nVariantList=neo,\n")
    assert keys._kde_layouts(path) == [Layout("de", "neo"), Layout("de")]
    path.write_text("[Layout]\nLayoutList=de\nUse=false\n")
    assert keys._kde_layouts(path) == []


@pytest.mark.parametrize("recent, index", [
    ("[('xkb', 'de+neo'), ('xkb', 'us')]", 1), ("[('xkb', 'us')]", 0),
    ("[('ibus', 'anthy'), ('xkb', 'us')]", None), ("@a(ss) []", None),
])
def test_gnome_configuration(monkeypatch, recent, index):
    settings = {"sources": "[('xkb', 'us'), ('ibus', 'anthy'), ('xkb', 'de+neo')]",
                "mru-sources": recent}
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "ubuntu:GNOME")
    monkeypatch.setattr(keys.shutil, "which", lambda name: name)
    monkeypatch.setattr(keys.subprocess, "run", lambda command, **options:
                        subprocess.CompletedProcess(command, 0, settings[command[-1]]))
    layouts = keys._gnome_layouts()
    assert layouts == [Layout("us"), Layout("de", "neo")]
    assert keys.gnome_active_index(layouts) == index


def test_system_configuration(tmp_path):
    path = tmp_path / "00-keyboard.conf"
    path.write_text('Option "XkbLayout" "de,us"\nOption "XkbVariant" "neo"\n')
    assert keys._system_layouts(path) == [Layout("de", "neo"), Layout("us")]
