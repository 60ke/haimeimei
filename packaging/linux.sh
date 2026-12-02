#!/usr/bin/env bash
# Build the installable Debian package and the executable type-2 AppImage.
set -euo pipefail
src=$(realpath "$1")
out=$(realpath "$2")
version=$3
runtime=$(realpath "$4")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
deb="$tmp/deb"
app="$tmp/AppDir"
mkdir -p "$deb/DEBIAN" "$deb/usr/lib" "$deb/usr/bin" "$deb/usr/share/applications" "$deb/usr/share/pixmaps"
cp -a "$src" "$deb/usr/lib/hanmeimei"
cat > "$deb/usr/bin/hanmeimei" <<'LAUNCH'
#!/bin/sh
exec /usr/bin/python3 /usr/lib/hanmeimei/app.py "$@"
LAUNCH
chmod 755 "$deb/usr/bin/hanmeimei"
cat > "$deb/usr/share/applications/hanmeimei.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=Hanmeimei
Name[zh_CN]=韩梅梅
Exec=hanmeimei
Icon=hanmeimei
Terminal=false
Categories=Education;Languages;
DESKTOP
cp "$src/assets/hanmeimei/hanmeimei-portrait.png" "$deb/usr/share/pixmaps/hanmeimei.png"
cat > "$deb/DEBIAN/control" <<CONTROL
Package: hanmeimei
Version: $version
Architecture: amd64
Maintainer: 60ke <10956315+60ke@users.noreply.github.com>
Section: utils
Priority: optional
Depends: python3, python3-pyqt6, python3-gi, python3-pil, python3-packaging, python3-evdev, python3-websockets, gir1.2-atspi-2.0, libwayland-client0
Recommends: kde-spectacle, wl-clipboard
Description: Desktop translation and screenshot tools for KDE Plasma on Wayland
CONTROL
dpkg-deb --root-owner-group --build "$deb" "$out/hanmeimei-linux-amd64.deb"
mkdir -p "$app/usr/lib"
cp -a "$src" "$app/usr/lib/hanmeimei"
cp "$deb/usr/share/applications/hanmeimei.desktop" "$app/"
cp "$deb/usr/share/pixmaps/hanmeimei.png" "$app/"
ln -s hanmeimei.png "$app/.DirIcon"
cat > "$app/AppRun" <<'LAUNCH'
#!/bin/sh
exec /usr/bin/python3 "$(dirname "$0")/usr/lib/hanmeimei/app.py" "$@"
LAUNCH
chmod 755 "$app/AppRun"
mksquashfs "$app" "$tmp/app.sqfs" -noappend -all-root -no-progress
cat "$runtime" "$tmp/app.sqfs" > "$out/hanmeimei-x86_64.AppImage"
chmod 755 "$out/hanmeimei-x86_64.AppImage"
