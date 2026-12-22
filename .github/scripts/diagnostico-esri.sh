#!/usr/bin/env bash
# Diagnóstico de las pruebas de Esri. NO cambia nada en Esri, NO publica nada.
# Las claves llegan en KW (web) y KI (iPhone) y nunca se muestran: todo lo que se imprime pasa por "tapa".
set -uo pipefail
: "${KW:?falta KW}" "${KI:?falta KI}"
FALSA=$(head -c 400 /dev/urandom | tr -dc 'A-Za-z0-9' | head -c 120)   # clave inventada, no vale nada
tapa() { KW="$KW" KI="$KI" perl -pe 's/\Q$ENV{KW}\E/[CLAVE-WEB]/g; s/\Q$ENV{KI}\E/[CLAVE-IPHONE]/g; s/token=[A-Za-z0-9._-]{100,}/token=[CLAVE-FALSA]/g'; }

# prueba ETIQUETA URL_COMPLETA [cabeceras extra...]
prueba() {
  local et="$1" url="$2"; shift 2
  local h=(); for c in "$@"; do h+=(-H "$c"); done
  curl -sS -v --max-time 30 "${h[@]}" -o /tmp/b.bin -D /tmp/h.txt "$url" 2>/tmp/v.txt
  local cod tipo tam
  cod=$(awk 'toupper($1) ~ /^HTTP/ {c=$2} END{print c}' /tmp/h.txt)
  tipo=$(grep -i '^content-type:' /tmp/h.txt | tail -1 | cut -d' ' -f2- | tr -d '\r')
  tam=$(wc -c < /tmp/b.bin)
  echo "── $et"
  echo "   petición enviada:"; grep -E '^> (GET|Referer|Origin|Host)' /tmp/v.txt | sed 's/^> /      /' | tapa
  echo "   respuesta: HTTP $cod · $tipo · $tam bytes"
  grep -iE '^(age|x-cache|cache-control|via|cf-cache-status|x-served-by|x-esri-[a-z-]*):' /tmp/h.txt | tr -d '\r' | sed 's/^/      /' | tapa
  if [[ "$tipo" != image/* ]]; then echo "   cuerpo: $(head -c 220 /tmp/b.bin | tr -d '\r\n' | tapa)"; fi
}
R() { echo "$((6080 + RANDOM % 200))/$((7920 + RANDOM % 220))"; }   # tesela z14 al azar sobre tierra (España), y/x
T=https://ibasemaps-api.arcgis.com/arcgis/rest/services/World_Imagery/MapServer/tile/14
G=https://geocode-api.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates
Q='f=json&singleLine=Madrid'

echo "=================== 1-3. GEOCODIFICACIÓN (misma petición, distinto token) ==================="
prueba "Geocodificación SIN token"               "$G?$Q"
prueba "Geocodificación con clave INVENTADA"      "$G?$Q&token=$FALSA"
prueba "Geocodificación con clave WEB"            "$G?$Q&token=$KW" "Referer: https://tracemapapp.com/"
prueba "Geocodificación con clave IPHONE"         "$G?$Q&token=$KI"
prueba "Geocodificación GUARDANDO resultados (forStorage=true) con clave WEB" "$G?$Q&forStorage=true&token=$KW" "Referer: https://tracemapapp.com/"
prueba "Geocodificación GUARDANDO resultados (forStorage=true) con clave IPHONE" "$G?$Q&forStorage=true&token=$KI"
prueba "Geocodificación inversa con clave IPHONE" "https://geocode-api.arcgis.com/arcgis/rest/services/World/GeocodeServer/reverseGeocode?f=json&location=-3.7038,40.4168&token=$KI"
prueba "Geocodificación (servidor antiguo geocode.arcgis.com) SIN token" "https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates?$Q"

echo; echo "=================== CONTROL: servicios que NO marcaste (Basemap styles y Places) ==================="
S=https://basemapstyles-api.arcgis.com/arcgis/rest/services/styles/v2/styles/arcgis/imagery
P='https://places-api.arcgis.com/arcgis/rest/services/places-service/v1/places/near-point?x=-3.7038&y=40.4168&radius=200&f=json'
prueba "Basemap styles SIN token"     "$S"
prueba "Basemap styles con clave WEB" "$S?token=$KW" "Referer: https://tracemapapp.com/"
prueba "Basemap styles con clave IPHONE" "$S?token=$KI"
prueba "Places SIN token"             "$P"
prueba "Places con clave WEB"         "$P&token=$KW" "Referer: https://tracemapapp.com/"
prueba "Places con clave IPHONE"      "$P&token=$KI"

echo; echo "=================== 4. REFERRER (clave web, cada prueba con una tesela nueva z14 al azar) ==================="
prueba "Tesela SIN token (control)"                        "$T/$(R)" "Referer: https://example.com/"
prueba "Tesela con clave INVENTADA (control)"              "$T/$(R)?token=$FALSA" "Referer: https://example.com/"
prueba "Clave WEB · Referer https://tracemapapp.com/"      "$T/$(R)?token=$KW" "Referer: https://tracemapapp.com/"
prueba "Clave WEB · Referer https://example.com/"          "$T/$(R)?token=$KW" "Referer: https://example.com/"
prueba "Clave WEB · Referer https://gasparveraa.github.io/" "$T/$(R)?token=$KW" "Referer: https://gasparveraa.github.io/"
prueba "Clave WEB · Referer + Origin https://example.com"  "$T/$(R)?token=$KW" "Referer: https://example.com/" "Origin: https://example.com"
prueba "Clave WEB · SIN Referer"                           "$T/$(R)?token=$KW"
prueba "Clave IPHONE · Referer https://example.com/"       "$T/$(R)?token=$KI" "Referer: https://example.com/"
U="$T/$(R)"
prueba "Caché: tesela nueva, 1ª vez (clave WEB, example.com)" "$U?token=$KW" "Referer: https://example.com/"
prueba "Caché: la MISMA tesela, 2ª vez"                       "$U?token=$KW" "Referer: https://example.com/"
rm -f /tmp/b.bin /tmp/h.txt /tmp/v.txt
