#!/usr/bin/env bash
# Elige Xcode 26 (o más nuevo) en el Mac de GitHub y comprueba que el SDK de iOS es el 26 o posterior.
# Desde el 28 de abril de 2026, App Store Connect solo acepta apps compiladas así.
# Si no lo encuentra, falla: así nunca se compila por error con una versión antigua.
set -euo pipefail

todas=$(ls -d /Applications/Xcode_*.app 2>/dev/null | xargs -n1 basename 2>/dev/null | tr '\n' ' ' || true)
echo "Xcode instalados en este Mac: ${todas:-ninguno}"

# Versiones 26 o más nuevas; primero las definitivas y, solo si no hay, las beta o RC
candidatas=$(ls -d /Applications/Xcode_2[6-9]*.app /Applications/Xcode_[3-9][0-9]*.app 2>/dev/null || true)
X=$(printf '%s\n' $candidatas | grep -viE 'beta|release_candidate|_rc' | sort -V | tail -1 || true)
[ -z "$X" ] && X=$(printf '%s\n' $candidatas | sort -V | tail -1 || true)
if [ -z "$X" ]; then
  echo "::error::Este Mac no tiene Xcode 26 o posterior. Cambia runs-on a una imagen que lo tenga."
  exit 1
fi

sudo xcode-select -s "$X/Contents/Developer"
# Primero se guarda la salida entera y después se busca en ella. Con «xcodebuild -version | head -1», head cerraba al leer
# la primera línea y, si xcodebuild aún estaba escribiendo la segunda, se caía (código 134)
TODO=$(xcodebuild -version); V=${TODO%%$'\n'*}
SDKS=$(xcodebuild -showsdks); SDK=$(grep -oE 'iphoneos[0-9.]+' <<< "$SDKS" | sort -V | tail -1)
echo "Usando $V ($X), SDK de iPhone: $SDK"

case "$V" in
  "Xcode 2"[6-9]*|"Xcode "[3-9][0-9]*) ;;
  *) echo "::error::Se esperaba Xcode 26 o posterior y se está usando $V"; exit 1 ;;
esac
case "$SDK" in
  iphoneos2[6-9]*|iphoneos[3-9][0-9]*) ;;
  *) echo "::error::Se esperaba el SDK de iOS 26 o posterior y hay $SDK"; exit 1 ;;
esac
echo "OK  Xcode y SDK válidos para App Store Connect"
