#!/usr/bin/env bash
# Comprueba una clave de ArcGIS Location Platform sin mostrarla nunca en el registro.
# Uso: comprobar-esri.sh NOMBRE [REFERER]   (la clave va en la variable de entorno K)
#   NOMBRE   texto para el registro (p. ej. "web" o "iPhone")
#   REFERER  la web desde la que se usará (solo para la clave web); vacío = sin referrer
set -uo pipefail
NOMBRE="$1"; REF="${2:-}"; FALLO=0
if [ -z "${K:-}" ]; then echo "::error::No hay clave $NOMBRE: el secreto está vacío o no existe."; exit 1; fi
echo "Clave $NOMBRE: ${#K} caracteres (no se muestra)."
TILE="https://ibasemaps-api.arcgis.com/arcgis/rest/services/World_Imagery/MapServer/tile/3/3/4"
pide() { # $1 = url sin token, $2 = referer opcional -> escribe "código tipo tamaño"
  local h=(); [ -n "${2:-}" ] && h=(-H "Referer: $2"); : > /tmp/r.bin
  curl -s --max-time 30 "${h[@]}" -o /tmp/r.bin -w '%{http_code} %{content_type}' "$1?token=$K" || echo "000 error"
  printf ' %s' "$(wc -c < /tmp/r.bin 2>/dev/null || echo 0)"
}
# 1) el satélite carga con la clave
R=$(pide "$TILE" "$REF"); read -r COD TIPO TAM <<<"$R"
if [[ "$TIPO" == image/* && "$TAM" -gt 1000 ]]; then echo "OK  satélite: devuelve imagen ($TAM bytes)"
else echo "::error::La clave $NOMBRE no carga el satélite (respuesta $COD $TIPO): $(head -c 200 /tmp/r.bin | tr -d '\r\n' | sed "s/${K//\//\\/}/***/g")"; FALLO=1; fi
# 2) si tiene referrer, desde otra web no debe funcionar
if [ -n "$REF" ]; then
  Z=12; X=$((RANDOM % 4096)); Y=$((1200 + RANDOM % 1600))
  R=$(pide "https://ibasemaps-api.arcgis.com/arcgis/rest/services/World_Imagery/MapServer/tile/$Z/$Y/$X" "https://example.com/"); read -r COD TIPO TAM <<<"$R"
  echo "    (prueba desde otra web con una tesela nueva $Z/$Y/$X: respuesta $COD $TIPO)"
  if [[ "$TIPO" == image/* ]]; then echo "::warning::La clave $NOMBRE también funciona desde otra web: revisa los referrers en Esri."
  else echo "OK  referrers: desde otra web la rechaza"; fi
fi
# 3) no debe servir para otros servicios (geocodificación como ejemplo)
: > /tmp/g.json
curl -s --max-time 30 -o /tmp/g.json "https://geocode-api.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates?f=json&singleLine=Madrid&token=$K" ${REF:+-H "Referer: $REF"} || true
if [ ! -s /tmp/g.json ]; then echo "::error::No se pudo conectar con Esri para comprobar los permisos."; FALLO=1
else echo "    (respuesta de la geocodificación: $(head -c 160 /tmp/g.json | tr -d '\r\n' | sed "s/${K//\//\\/}/***/g"))"; fi
if [ ! -s /tmp/g.json ]; then :
elif grep -q '"error"' /tmp/g.json; then echo "OK  permisos: no sirve para otros servicios (geocodificación rechazada)"
else echo "::error::La clave $NOMBRE también puede usar la geocodificación: quítale todos los permisos salvo Static basemap tiles."; FALLO=1; fi
rm -f /tmp/r.bin /tmp/g.json
exit $FALLO
