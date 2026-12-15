#!/bin/bash
# Baut die Mac-App als DMG (Intel + Apple Silicon) und das passende Update-Paket:
#   release/Vivi-<version>.dmg   zum Download auf felixlick.me
#   release/Vivi-<version>.zip   Update-Paket (nur backend/ und frontend/dist/)
#   release/latest.json          signiert, nur wenn eine Beschreibung übergeben wird: ./macos/build_dmg.sh "Was neu ist"
# Signieren: VIVI_SIGN_ID="Developer ID Application: Name (TEAMID)". Notarisieren zusätzlich: VIVI_NOTARY_PROFILE=<profil>
# (einmalig: xcrun notarytool store-credentials <profil>). Ohne beides entsteht eine unsignierte Test-DMG.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
UV_VERSION=0.13.4
UV_SHA_aarch64=e0b1d4743ce64c55d9f0f4a444afa6b81125680070ee04e853fcd0f6c1ebf8f1
UV_SHA_x86_64=7be2dcd316122f4b3e5a0a7889f6248266c14425374e105ff7dc9779184603a6
VERSION=$(sed -n 's/^version = "\(.*\)"$/\1/p' backend/pyproject.toml | head -1)
OUT="$ROOT/release"
BUILD="$OUT/dmg-build"
APP="$BUILD/Vivi..app"
RES="$APP/Contents/Resources"

[ -f backend/studirag/update-key.pem ] || { echo "Es fehlt backend/studirag/update-key.pem. Einmalig: uv run --project backend python macos/sign_release.py --new-key"; exit 1; }
(cd frontend && npm run build)

rm -rf "$BUILD"
mkdir -p "$APP/Contents/MacOS" "$RES/app/frontend"
# Programmcode ohne Tests, Entwicklerskripte, Umgebung und Jura-Fachpaket (GerLayQA nur nichtkommerziell)
rsync -a --exclude=.venv --exclude=/tests --exclude=/scripts --exclude=__pycache__ --exclude=.pytest_cache \
  --exclude=.ruff_cache --exclude=.DS_Store --exclude=.env --exclude=/studirag/fach/ backend/ "$RES/app/backend/"
rsync -a --exclude=.DS_Store frontend/dist "$RES/app/frontend/"
cp macos/launcher.py macos/start.sh "Vivi..app/Contents/Resources/AppIcon.icns" "$RES/"

# uv für beide Architekturen, Prüfsummen fest im Skript
CACHE="$OUT/.uv-$UV_VERSION"
mkdir -p "$CACHE"
for arch in aarch64 x86_64; do
  tarball="uv-$arch-apple-darwin.tar.gz"
  [ -f "$CACHE/$tarball" ] || curl -fsSL -o "$CACHE/$tarball" "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/$tarball"
  sha="UV_SHA_$arch"
  echo "${!sha}  $CACHE/$tarball" | shasum -a 256 -c - >/dev/null || { echo "Prüfsumme von $tarball stimmt nicht"; rm -f "$CACHE/$tarball"; exit 1; }
  tar -xzf "$CACHE/$tarball" -C "$CACHE"
done
lipo -create "$CACHE/uv-aarch64-apple-darwin/uv" "$CACHE/uv-x86_64-apple-darwin/uv" -output "$RES/uv"

clang -O2 -arch arm64 -arch x86_64 -mmacosx-version-min=13.0 -o "$APP/Contents/MacOS/Vivi" macos/stub.c

# LSUIElement: Das Bundle selbst ist nur der Starter; im Dock erscheint das Fenster der App (pywebview, mit Vivis Symbol)
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Vivi.</string>
  <key>CFBundleDisplayName</key><string>Vivi.</string>
  <key>CFBundleIdentifier</key><string>me.felixlick.vivi</string>
  <key>CFBundleExecutable</key><string>Vivi</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>LSUIElement</key><true/>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
PLIST

# Update-Paket: dieselben Dateien wie in der App
rm -f "$OUT/Vivi-$VERSION.zip"
mkdir -p "$BUILD/zip/Vivi"
cp -R "$RES/app/backend" "$RES/app/frontend" "$BUILD/zip/Vivi/"
ditto -c -k --norsrc --noextattr --keepParent "$BUILD/zip/Vivi" "$OUT/Vivi-$VERSION.zip"
if [ $# -gt 0 ]; then
  (cd backend && uv run python ../macos/sign_release.py "$*")
fi

# Signatur: innen nach außen. Ohne Developer-ID ad hoc (läuft nur nach Rechtsklick → Öffnen bzw. ohne Quarantäne)
ID="${VIVI_SIGN_ID:--}"
SIGN=(codesign --force --sign "$ID")
[ "$ID" = "-" ] || SIGN+=(--options runtime --timestamp)
"${SIGN[@]}" "$RES/uv"
"${SIGN[@]}" "$APP"
codesign --verify --strict --deep "$APP"

DMG="$OUT/Vivi-$VERSION.dmg"
rm -f "$DMG"
mkdir -p "$BUILD/dmg"
cp -R "$APP" "$BUILD/dmg/"
ln -s /Applications "$BUILD/dmg/Programme"
hdiutil create -quiet -volname "Vivi" -srcfolder "$BUILD/dmg" -fs HFS+ -format UDZO -ov "$DMG"
if [ "$ID" != "-" ]; then
  codesign --force --sign "$ID" --timestamp "$DMG"
  if [ -n "${VIVI_NOTARY_PROFILE:-}" ]; then
    xcrun notarytool submit "$DMG" --keychain-profile "$VIVI_NOTARY_PROFILE" --wait
    xcrun stapler staple "$DMG"
  fi
fi
echo "Fertig: $DMG ($(du -h "$DMG" | cut -f1)), Update-Paket $OUT/Vivi-$VERSION.zip"
[ "$ID" = "-" ] && echo "Hinweis: unsigniert. Für die Veröffentlichung mit VIVI_SIGN_ID und VIVI_NOTARY_PROFILE bauen."
exit 0
