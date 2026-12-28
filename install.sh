#!/bin/sh
# Installs Mouse Programmer for the current user. No root needed.
#   ./install.sh              install or update
#   ./install.sh --uninstall  remove it again (backups of mouse settings are kept)
set -eu

prefix="${PREFIX:-$HOME/.local}"
case "$prefix" in
    /*) ;;
    *) prefix="$PWD/$prefix" ;;
esac
app="$prefix/lib/mouse-programmer"
bin="$prefix/bin/mouse-programmer"
desktop="$prefix/share/applications/mouse-programmer.desktop"
icon="$prefix/share/icons/hicolor/scalable/apps/mouse-programmer.svg"
cd "$(dirname "$0")"

if [ "${1:-}" = "--uninstall" ]; then
    rm -rf "$app" "$app.new"
    rm -f "$bin" "$desktop" "$icon"
    echo "Removed. To also remove the access rule:"
    echo "  sudo rm /etc/udev/rules.d/70-mouse-programmer.rules"
    exit 0
fi

python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || {
    echo "Python 3.11 or newer is required." >&2; exit 1; }
python3 -c 'import sys, PySide6.QtQuick, PySide6.QtQuickControls2, PySide6.QtDBus
sys.exit(PySide6.__version_info__[:2] < (6, 7))' 2>/dev/null || {
    echo "PySide6 (Qt for Python) 6.7 or newer is needed. Install it first:" >&2
    echo "  Arch:          sudo pacman -S pyside6" >&2
    echo "  Fedora:        sudo dnf install python3-pyside6" >&2
    echo "  Debian/Ubuntu: sudo apt install python3-pyside6.qtquick python3-pyside6.qtquickcontrols2 \\" >&2
    echo "                   python3-pyside6.qtdbus qml6-module-qtquick-controls qml6-module-qtquick-layouts" >&2
    exit 1; }

mkdir -p "$(dirname "$bin")" "$(dirname "$desktop")" "$(dirname "$icon")"
rm -rf "$app.new"
mkdir -p "$app.new"
cp -R mouse_programmer "$app.new/"
find "$app.new" -name __pycache__ -prune -exec rm -rf {} +
rm -rf "$app"  # an installed version stays until the new one is complete
mv "$app.new" "$app"
cat > "$bin" <<EOF
#!/bin/sh
PYTHONPATH="$app" exec python3 -P -m mouse_programmer "\$@"
EOF
chmod +x "$bin"
sed "s|^Exec=.*|Exec=\"$bin\"|" data/mouse-programmer.desktop > "$desktop"
cp mouse_programmer/mouse-programmer.svg "$icon"
echo "Installed. Start \"Mouse Programmer\" from your application menu or run $bin"
