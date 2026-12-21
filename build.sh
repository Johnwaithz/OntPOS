#!/usr/bin/env bash
# Build the Android APK(s).
# Requires: JDK 17, the Android SDK (ANDROID_HOME) and Python 3.12 (python3.12 on PATH;
# the build downloads the embedded Python runtime + packages, so internet access is needed).
#   ./build.sh                 -> all three variants
#   ./build.sh ontpos          -> just one (ontpos | rosette | charlene)
# If your Python 3.12 has a different command:  BUILD_PYTHON="py -3.12" ./build.sh ontpos
set -euo pipefail
cd "$(dirname "$0")"
variant="${1:-all}"
extra=()
if [ -n "${BUILD_PYTHON:-}" ]; then extra+=("-PBUILD_PYTHON=${BUILD_PYTHON}"); fi
if [ "$variant" = "all" ]; then
  ./gradlew assembleRelease "${extra[@]}"
else
  cap="$(tr '[:lower:]' '[:upper:]' <<< "${variant:0:1}")${variant:1}"
  ./gradlew "assemble${cap}Release" "${extra[@]}"
fi
echo; echo "APKs:"; find app/build/outputs/apk -name '*.apk' -print
