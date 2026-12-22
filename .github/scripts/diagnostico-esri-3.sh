#!/usr/bin/env bash
# Referrer probado en servicios que SÍ validan la clave (geocodificación y Places). Solo lectura.
set -uo pipefail
: "${KW:?}" "${KI:?}"
tapa() { KW="$KW" KI="$KI" perl -pe 's/\Q$ENV{KW}\E/[CLAVE-WEB]/g; s/\Q$ENV{KI}\E/[CLAVE-IPHONE]/g'; }
ver() { local h=(); [ -n "${3:-}" ] && h=(-H "Referer: $3")
  curl -s --max-time 30 "${h[@]}" -o /tmp/b.bin -w '%{http_code}' "$2" >/tmp/c.txt
  printf '%-58s → HTTP %s · %s\n' "$1" "$(cat /tmp/c.txt)" "$(head -c 150 /tmp/b.bin | tr -d '\r\n' | tapa)"; }
G='https://geocode-api.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates?f=json&singleLine=Sevilla'
P='https://places-api.arcgis.com/arcgis/rest/services/places-service/v1/places/near-point?x=-5.99&y=37.39&radius=150&f=json'
ver "Geocodificación · WEB · Referer tracemapapp.com"    "$G&token=$KW" https://tracemapapp.com/
ver "Geocodificación · WEB · Referer gasparveraa.github.io" "$G&token=$KW" https://gasparveraa.github.io/
ver "Geocodificación · WEB · Referer example.com"        "$G&token=$KW" https://example.com/
ver "Geocodificación · WEB · SIN Referer"                "$G&token=$KW"
ver "Places · WEB · Referer tracemapapp.com"             "$P&token=$KW" https://tracemapapp.com/
ver "Places · WEB · Referer example.com"                 "$P&token=$KW" https://example.com/
ver "Places · WEB · SIN Referer"                         "$P&token=$KW"
ver "Places · IPHONE · Referer example.com"              "$P&token=$KI" https://example.com/
rm -f /tmp/b.bin /tmp/c.txt
