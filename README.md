# Mouse Programmer

Program the 12 side buttons, and all others, of MMO mice on Linux: E-YOOSO X-39, Redragon M908,
UtechSmart Venus and the many look-alikes. Replaces the Windows software that comes with them.

![The main window](data/screenshot.png)

- Shows what is currently stored on the mouse, for every profile.
- Click a button, press a shortcut, save. The mouse remembers it, so it works on any computer and
  without this program running.
- Made for the 12 side buttons, but the main buttons, wheel, front, DPI and profile buttons can be
  changed as well. One button per profile always stays the left click.
- Understands your keyboard layout. A mouse stores key *positions*; the program looks up which
  letter that is on QWERTZ, Neo, Dvorak and so on.
- Sets the light of each profile: effect, colour, brightness and speed.
- Backs up the settings before every change, writes only what you changed and checks the result.
- Sets the DPI stages (E-YOOSO X-39 Pro only). The numbers may be off by a factor of two: the
  sources disagree on whether one step of this mouse is 50 or 100 DPI, and 50 is assumed.

Polling rate and long macros are left alone.

## Install

Needs Python 3.11+ and PySide6 6.7+ (`sudo pacman -S pyside6` on Arch; `install.sh` names the
packages for other distributions).

```sh
git clone https://github.com/Rain92/mouse-programmer && cd mouse-programmer
./install.sh               # for the current user; --uninstall removes it
```

Or run it from this folder with `python3 -m mouse_programmer`. On first start, click
**Allow access…** once. That installs a udev rule which lets the logged-in user change the mouse's
settings. To do it by hand:

```sh
python3 -c 'from mouse_programmer.access import rules; print(rules(), end="")' |
    sudo tee /etc/udev/rules.d/70-mouse-programmer.rules
sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=hidraw
```

Other options: `--show` prints what is on the mouse without changing anything, `--demo` opens the
window with a pretend mouse.

## Supported mice

Brands share a few controllers, so the USB ID (`lsusb`) matters more than the logo.

| USB ID | Sold as | Protocol confirmed by |
|---|---|---|
| `36b7:fd13` | E-YOOSO X-39 Pro ("ARM USB Gaming Mouse") | this project and two others on real mice |
| `04d9:fc55` | E-YOOSO X-39, UtechSmart Venus MMO | two other projects on real mice |
| `04d9:fc4d` | Redragon M908 Impact | mouse_m908 |
| `25a7:fa08`, `25a7:fa07` | UtechSmart Venus Pro, Redragon M913, E-YOOSO X-33 (cable, wireless) | captures of the Windows software |
| any other | mice whose configuration interface looks like that of the X-39 | nobody, a warning is shown |

Light can be set on all of these except the untested look-alikes. Its codes for the `04d9:fc55`
are assumed to be those of the X-39 Pro, whose memory looks the same.

If the stored settings do not look as expected, the program refuses to write.

**What has been tried on a real mouse:** only the E-YOOSO X-39 Pro (`36b7:fd13`) so far. Reading all
settings works there, and so does giving side buttons a single key, a media key or a shortcut stored
with the second method described below. Shortcuts stored as macros, the light, DPI stages, the
buttons other than the side buttons and restoring a backup have only been tested on a simulated
mouse. The drivers for all other mice have only been tested on simulated ones. Reports of what works
and what does not are welcome.

**Shortcuts on the X-39 Pro:** a shortcut with modifiers (Ctrl+C) is sent once per press and does not
repeat while the button is held. The first 20 different ones, counted over all profiles, are stored
as macros and are over at once. Further ones use a second method, where the mouse holds the keys for
0.3 seconds.

## If something goes wrong

**More → Restore a backup…** puts the buttons, light and DPI back. Backups are JSON files in
`~/.local/share/mouse-programmer/backups`.

## Development

```sh
python3 -m pytest      # runs against simulated mice, takes a few seconds
```

| | |
|---|---|
| `mouse_programmer/drivers/` | one driver per protocol; the docstrings describe the protocols |
| `mouse_programmer/drivers/__init__.py` | the list of supported mice; new models go here |
| `mouse_programmer/keys.py` | key names and keyboard layouts |
| `mouse_programmer/backend.py`, `mouse_programmer/qml/` | the window's logic and look |
| `mouse_programmer/simulator.py` | pretend mice for tests and `--demo` |

## Credits and license

The protocols were worked out by others:
[dokutan/mouse_m908](https://github.com/dokutan/mouse_m908),
[HallowDance/x39tool](https://github.com/HallowDance/x39tool),
[DeoMatiz/x39ctl](https://github.com/DeoMatiz/x39ctl),
[meketreve/x39-linux](https://github.com/meketreve/x39-linux),
[Es00bac/UtechSmart-Venus-Pro-Linux-MMO-Mouse-Utility](https://github.com/Es00bac/UtechSmart-Venus-Pro-Linux-MMO-Mouse-Utility)
and [MrPurple666](https://mrpurple666.github.io/projects/eyoosore/).

GPL-3.0-or-later. Not affiliated with any of the brands mentioned.
