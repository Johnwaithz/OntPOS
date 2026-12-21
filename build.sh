#!/usr/bin/env bash
# Build the Android APK(s).  Requires JDK 17 and the Android SDK (ANDROID_HOME).
#   ./build.sh                 -> all three variants
#   ./build.sh ontpos          -> just one (ontpos | rosette | charlene)
#   ./build.sh ontpos https://shop.example.com   -> bake in the server address
set -euo pipefail
cd "$(dirname "$0")"
variant="${1:-all}"
url="${2:-}"
extra=()
if [ -n "$url" ] && [ "$variant" != "all" ]; then extra+=("-P${variant}ServerUrl=${url}"); fi
if [ "$variant" = "all" ]; then
  ./gradlew assembleRelease "${extra[@]}"
else
  cap="$(tr '[:lower:]' '[:upper:]' <<< "${variant:0:1}")${variant:1}"
  ./gradlew "assemble${cap}Release" "${extra[@]}"
fi
echo; echo "APKs:"; find app/build/outputs/apk -name '*.apk' -print
