#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
SDK="${ANDROID_SDK_ROOT:-$HOME/android-sdk}"
BUILD_TOOLS="${ANDROID_BUILD_TOOLS:-$SDK/build-tools/36.0.0}"
PLATFORM="${ANDROID_PLATFORM_JAR:-$SDK/platforms/android-34/android.jar}"

OUT="$ROOT/build"
GEN="$OUT/gen"
OBJ="$OUT/obj"
COMPILED_RES="$OUT/res.zip"
KEYSTORE="$OUT/debug.keystore"
APK_UNALIGNED="$OUT/hyperpulse-island-unaligned.apk"
APK_ALIGNED="$OUT/hyperpulse-island-aligned.apk"
APK_SIGNED="$OUT/hyperpulse-island.apk"

rm -rf "$GEN" "$OBJ" "$COMPILED_RES" "$APK_UNALIGNED" "$APK_ALIGNED" "$APK_SIGNED"
mkdir -p "$GEN" "$OBJ" "$OUT/dex"

if [ ! -f "$KEYSTORE" ]; then
  keytool -genkeypair -v \
    -keystore "$KEYSTORE" \
    -storepass android \
    -alias androiddebugkey \
    -keypass android \
    -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=HyperPulse,O=OpenSource,C=VN" >/dev/null 2>&1
fi

"$BUILD_TOOLS/aapt2" compile --dir "$ROOT/res" -o "$COMPILED_RES"
"$BUILD_TOOLS/aapt2" link \
  -o "$APK_UNALIGNED" \
  -I "$PLATFORM" \
  --manifest "$ROOT/AndroidManifest.xml" \
  --java "$GEN" \
  "$COMPILED_RES"

find "$ROOT/src" "$GEN" -name "*.java" | sed 's/.*/"&"/' > "$OUT/sources.txt"
javac --release 17 -cp "$PLATFORM" -d "$OBJ" @"$OUT/sources.txt"

mapfile -t CLASS_FILES < <(find "$OBJ" -name "*.class")
"$BUILD_TOOLS/d8" --min-api 30 --lib "$PLATFORM" --output "$OUT/dex" "${CLASS_FILES[@]}"
(cd "$OUT/dex" && zip -q -j "$APK_UNALIGNED" classes*.dex)

"$BUILD_TOOLS/zipalign" -f 4 "$APK_UNALIGNED" "$APK_ALIGNED"
"$BUILD_TOOLS/apksigner" sign \
  --ks "$KEYSTORE" \
  --ks-pass pass:android \
  --key-pass pass:android \
  --out "$APK_SIGNED" \
  "$APK_ALIGNED"

echo "Built signed APK: $APK_SIGNED"
