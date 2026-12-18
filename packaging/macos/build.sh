#!/bin/bash
set -eu
cd "$(dirname "$0")/../.."
version=${BUILD_VERSION:-$(sed -n 's/^version = "\([^"]*\)"/\1/p' pyproject.toml)}
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
contents="$stage/root/Applications/PetsKTV.app/Contents"
app="$contents/Resources"
mkdir -p "$app/payload/web" "$contents/MacOS"
cp packaging/macos/start.sh "$app/"
packaging/macos/runtime.sh "$app/runtime" "$stage"
xcrun swiftc -target arm64-apple-macosx14.0 packaging/macos/Launcher.swift -o "$contents/MacOS/PetsKTV"
cat > "$contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleIdentifier</key><string>com.sunrimii.petsktv</string>
<key>CFBundleName</key><string>PetsKTV</string>
<key>CFBundleExecutable</key><string>PetsKTV</string>
<key>CFBundleShortVersionString</key><string>$version</string>
<key>CFBundleVersion</key><string>$version</string>
<key>LSMinimumSystemVersion</key><string>14.0</string>
</dict></plist>
EOF
rsync -a --exclude __pycache__ server "$app/payload/"
cp -R web/dist "$app/payload/web/"
cp pyproject.toml uv.lock "$app/payload/"
printf '[PetsKTV]\nVersion=%s\nReleaseRepo=%s\n' "$version" "${GITHUB_REPOSITORY:-}" > "$app/payload/installed.ini"
codesign --force --sign - "$stage/root/Applications/PetsKTV.app"
codesign --verify --strict "$stage/root/Applications/PetsKTV.app"
plutil -lint "$contents/Info.plist"
packaging/macos/smoke.sh "$app" "$stage"
pkgbuild --root "$stage/root" --install-location / --identifier com.sunrimii.petsktv --version "$version" --ownership recommended PetsKTV-macOS-arm64.pkg
pkgutil --payload-files PetsKTV-macOS-arm64.pkg > "$stage/contents"
grep -F 'Applications/PetsKTV.app/Contents/MacOS/PetsKTV' "$stage/contents"
grep -F 'web/dist/index.html' "$stage/contents"
