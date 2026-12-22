#!/usr/bin/env bash
# Comprueba una clave de ArcGIS Location Platform sin mostrarla nunca en el registro.
#
# Uso:
#   K=...  comprobar-esri.sh NOMBRE [WEB_PERMITIDA ...]
#       NOMBRE         texto para el registro ("web", "iPhone")
#       WEB_PERMITIDA  webs desde las que la clave debe funcionar (referrers). Si se dan,
#                      la clave también debe ser RECHAZADA desde https://example.com/.
#                      Si no se da ninguna, la clave no debe tener referrers (app del iPhone):
#                      tiene que funcionar sin Referer y desde cualquier web.
#   KW=... KI=...  comprobar-esri.sh --distintas
#       comprueba que la clave web y la del iPhone existen y no son la misma.
#
# Por qué Places: el servidor de teselas del satélite devuelve imágenes incluso con claves
# inventadas, así que una imagen no demuestra nada. Places sí valida la clave y su web:
#   403 "token is valid but does not have permission"  -> clave VÁLIDA (y sin permiso de Places)
#   498 / 499 "Token invalid / required"                -> clave RECHAZADA (falsa, caducada o web no permitida)
# La consulta pide 1 lugar en un radio de 10 m y, al no tener permiso, Esri no la ejecuta.
#
# Toda la salida se revisa antes de imprimirla: si contuviera la clave (o sus 20 primeros
# caracteres) no se muestra nada y el paso falla.
set -uo pipefail

PLACES='https://places-api.arcgis.com/arcgis/rest/services/places-service/v1/places/near-point?x=-3.7038&y=40.4168&radius=10&pageSize=1&f=json'
TILE='https://ibasemaps-api.arcgis.com/arcgis/rest/services/World_Imagery/MapServer/tile/3/3/4'
GEO='https://geocode-api.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates?f=json&singleLine=Madrid'
PROHIBIDA='https://example.com/'
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT

# Imprime la salida solo si no contiene ninguna de las claves dadas.
sin_fugas() { # $1 = archivo con la salida; resto = claves
  local f="$1" k; shift
  for k in "$@"; do
    [ -z "$k" ] && continue
    if grep -qF -- "$k" "$f" || grep -qF -- "${k:0:20}" "$f"; then
      echo "::error::La salida de la comprobación contenía una clave y no se muestra."; return 1
    fi
  done
  cat "$f"
}

# --- Modo: las dos claves son distintas -------------------------------------------------------
if [ "${1:-}" = "--distintas" ]; then
  {
    st=0
    if [ -z "${KW:-}" ]; then echo "::error::ESRI_KEY_WEB está vacío o no existe."; st=1; fi
    if [ -z "${KI:-}" ]; then echo "::error::ESRI_KEY_IOS está vacío o no existe."; st=1; fi
    if [ "$st" = 0 ]; then
      if [ "$KW" = "$KI" ]; then echo "::error::ESRI_KEY_WEB y ESRI_KEY_IOS son la MISMA clave."; st=1
      else echo "OK  ESRI_KEY_WEB y ESRI_KEY_IOS son claves distintas (${#KW} y ${#KI} caracteres; no se muestran)."; fi
    fi
    echo "$st" > "$TMP/st"
  } > "$TMP/out" 2>&1
  sin_fugas "$TMP/out" "${KW:-}" "${KI:-}" || exit 1
  exit "$(cat "$TMP/st")"
fi

NOMBRE="${1:?Uso: comprobar-esri.sh NOMBRE [WEB_PERMITIDA ...]}"; shift
PERMITIDAS=("$@")
if [ -z "${K:-}" ]; then echo "::error::No hay clave $NOMBRE: el secreto está vacío o no existe."; exit 1; fi

# Pregunta a Places con una clave y una web. Deja en EST: valida | valida-con-places | rechazada | desconocida
# y en HTTP, CODIGO y CORS (cabecera Access-Control-Allow-Origin de la respuesta).
places() { # $1 = clave, $2 = Referer ("" = sin Referer), $3 = Origin ("" = sin Origin)
  local a=(-s --max-time 30 -o "$TMP/p.json" -D "$TMP/p.h" -w '%{http_code}')
  [ -n "$2" ] && a+=(-H "Referer: $2")
  [ -n "$3" ] && a+=(-H "Origin: $3")
  : > "$TMP/p.json"; : > "$TMP/p.h"
  HTTP=$(curl "${a[@]}" "$PLACES&token=$1") || HTTP=000
  CODIGO=$(grep -o '"code"[[:space:]]*:[[:space:]]*[0-9]*' "$TMP/p.json" | head -1 | grep -o '[0-9]*$')
  CORS=$(grep -i '^access-control-allow-origin:' "$TMP/p.h" | head -1 | cut -d' ' -f2- | tr -d '\r')
  if [ "$HTTP" = 200 ] && ! grep -q '"error"' "$TMP/p.json"; then EST=valida-con-places
  elif [ "$CODIGO" = 403 ] && grep -qi 'token.\{0,20\}is valid' "$TMP/p.json"; then EST=valida
  elif [ "$CODIGO" = 498 ] || [ "$CODIGO" = 499 ]; then EST=rechazada
  else EST=desconocida; fi
}
desde() { [ -n "$1" ] && echo "desde $1" || echo "sin Referer"; }
origen() { [ -n "$1" ] && echo "$1" | sed -E 's#^(https?://[^/]+).*#\1#' || echo "capacitor://localhost"; }
cors_ok() { [ "$CORS" = "*" ] || [ "$CORS" = "$1" ]; }

{
FALLO=0
echo "Clave $NOMBRE: ${#K} caracteres (no se muestra)."

# 0) Control: la prueba tiene que distinguir una clave falsa. Si Places aceptara una clave
#    inventada, las demás comprobaciones no servirían.
FALSA="AAPT$(head -c 900 /dev/urandom | LC_ALL=C tr -dc 'A-Za-z0-9' | head -c 289)"
places "$FALSA" "${PERMITIDAS[0]:-}" ""
if [ "$EST" = rechazada ]; then echo "OK  control: Places rechaza una clave inventada ($CODIGO)"
else echo "::error::Control fallido: Places no rechaza una clave inventada (HTTP $HTTP, código ${CODIGO:-ninguno}). La prueba no es fiable."; FALLO=1; fi

valida_desde() { # $1 = Referer ("" = ninguno)
  local o; o=$(origen "$1")
  places "$K" "$1" "$o"
  case "$EST" in
    valida) echo "OK  la clave $NOMBRE es válida $(desde "$1") (Places: válida y sin permiso de Places)";;
    valida-con-places) echo "::warning::La clave $NOMBRE es válida $(desde "$1"), pero también tiene permiso de Places: quítaselo en Esri.";;
    rechazada) echo "::error::La clave $NOMBRE es RECHAZADA $(desde "$1") (código $CODIGO): caducada, revocada o esa web no está en sus referrers."; FALLO=1;;
    *) echo "::error::Respuesta inesperada de Esri $(desde "$1") (HTTP $HTTP, código ${CODIGO:-ninguno})."; FALLO=1;;
  esac
  if [ "$EST" = valida ] || [ "$EST" = valida-con-places ]; then
    if cors_ok "$o"; then echo "OK  la app puede leer esa respuesta desde $o (CORS: $CORS)"
    else echo "::error::Esri no permite leer la respuesta desde $o (CORS: ${CORS:-ninguno}); la app no podría comprobar la clave."; FALLO=1; fi
  fi
}

if [ ${#PERMITIDAS[@]} -gt 0 ]; then
  # 1) Clave con referrers (web): válida desde cada web permitida…
  for R in "${PERMITIDAS[@]}"; do valida_desde "$R"; done
  # 2) …y rechazada desde otra web
  places "$K" "$PROHIBIDA" "https://example.com"
  if [ "$EST" = rechazada ]; then echo "OK  la clave $NOMBRE es rechazada desde $PROHIBIDA (código $CODIGO): los referrers funcionan"
  else echo "::error::La clave $NOMBRE NO es rechazada desde $PROHIBIDA (resultado: $EST, código ${CODIGO:-ninguno}): revisa sus referrers en Esri."; FALLO=1; fi
  places "$K" "" ""
  if [ "$EST" = rechazada ]; then echo "OK  la clave $NOMBRE es rechazada sin Referer (código $CODIGO)"
  else echo "::warning::La clave $NOMBRE se acepta sin cabecera Referer (resultado: $EST)."; fi
else
  # 1) Clave sin referrers (iPhone): válida sin Referer y desde cualquier web
  valida_desde ""
  places "$K" "$PROHIBIDA" "https://example.com"
  if [ "$EST" = valida ] || [ "$EST" = valida-con-places ]; then echo "OK  la clave $NOMBRE no tiene restricción de web (también vale desde $PROHIBIDA)"
  else echo "::error::La clave $NOMBRE es rechazada desde $PROHIBIDA (resultado: $EST): la app del iPhone necesita una clave sin referrers."; FALLO=1; fi
fi

# 3) El servicio de satélite responde (no valida la clave: solo que el servicio funciona)
: > "$TMP/t.bin"
TT=$(curl -s --max-time 30 -o "$TMP/t.bin" -w '%{content_type}' ${PERMITIDAS[0]:+-H "Referer: ${PERMITIDAS[0]}"} "$TILE?token=$K") || TT=error
if [[ "$TT" == image/* ]] && [ "$(wc -c < "$TMP/t.bin")" -gt 1000 ]; then echo "OK  el servicio de satélite responde con imagen (esto solo prueba que el servicio funciona, no la clave)"
else echo "::error::El servicio de satélite no devuelve imagen (respuesta: $TT)."; FALLO=1; fi

# 4) Geocodificación: solo informativo
: > "$TMP/g.json"
curl -s --max-time 30 -o "$TMP/g.json" ${PERMITIDAS[0]:+-H "Referer: ${PERMITIDAS[0]}"} "$GEO&token=$K" || true
if grep -q '"candidates"' "$TMP/g.json"; then
  echo "::notice::Informativo: Esri acepta la clave $NOMBRE para buscar direcciones sin guardarlas (geocodificación). No se trata como error; puedes revisar en Esri si la credencial tiene 'Geocode (not stored)'."
elif grep -q '"error"' "$TMP/g.json"; then echo "OK  informativo: la geocodificación rechaza la clave $NOMBRE"
else echo "::notice::Informativo: no se pudo consultar la geocodificación."; fi

echo "$FALLO" > "$TMP/st"
} > "$TMP/out" 2>&1

sin_fugas "$TMP/out" "$K" || exit 1
exit "$(cat "$TMP/st" 2>/dev/null || echo 1)"
