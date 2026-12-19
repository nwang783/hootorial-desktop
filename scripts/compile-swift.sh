#!/bin/bash
# Build the same media code for either host. The second argument is an absolute output path.
set -euo pipefail
cd "$(dirname "$0")/.."
cache=$(mktemp -d /tmp/hootorial-swift.XXXXXX)
trap 'rm -rf "$cache"' EXIT
compiler=(-target arm64-apple-macosx14.0 -module-cache-path "$cache" -O -whole-module-optimization)
# Older CLT installations can leave a second definition of SwiftBridging.
# Hide the duplicate from this invocation only. Leave the SDK unchanged.
swift_headers="$(xcode-select --print-path)/usr/include/swift"
if grep -qs 'module SwiftBridging' "$swift_headers/module.modulemap" &&
   grep -qs 'module SwiftBridging' "$swift_headers/bridging.modulemap"; then
  : > "$cache/empty"
  printf '{"version":0,"roots":[{"type":"file","name":"%s/module.modulemap","external-contents":"%s/empty"}]}\n' \
    "$swift_headers" "$cache" > "$cache/overlay.yaml"
  compiler+=(-vfsoverlay "$cache/overlay.yaml")
fi

media=(native/Media.swift native/Voice.swift native/VoiceInput.swift native/WindowShare.swift)
case "$1" in
  app)
    xcrun swiftc "${compiler[@]}" "${media[@]}" native/{Application,Desk,Engine}.swift -o "$2"
    ;;
  library)
    xcrun swiftc "${compiler[@]}" "${media[@]}" native/Tauri.swift -emit-library -static -o "$2"
    ;;
  *) echo "Use app or library." >&2; exit 1 ;;
esac
