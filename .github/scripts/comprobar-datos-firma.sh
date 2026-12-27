#!/usr/bin/env bash
# Antes de compilar: ¿están los cuatro datos para firmar y tienen la forma correcta?
# NUNCA enseña valores, solo el NOMBRE de lo que falta o está mal. No se conecta a Apple: no puede saber si la clave es Admin.
set -euo pipefail
MAL=0; di() { echo "::error::$1"; MAL=1; }
[[ "${APPLE_TEAM_ID:-}" =~ ^[A-Z0-9]{10}$ ]] || di "APPLE_TEAM_ID falta o no tiene 10 letras o números"
[[ "${ASC_KEY_ID:-}" =~ ^[A-Z0-9]{8,14}$ ]] || di "ASC_KEY_ID falta o no tiene la forma esperada"
[[ "${ASC_ISSUER_ID:-}" =~ ^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$ ]] || di "ASC_ISSUER_ID falta o no tiene la forma esperada"
if [ -z "${ASC_KEY_P8:-}" ]; then di "ASC_KEY_P8 falta"
elif ! printf '%s\n' "$ASC_KEY_P8" | openssl pkey -noout >/dev/null 2>&1; then di "ASC_KEY_P8 no es una clave completa: hay que pegar el archivo .p8 entero, con sus líneas BEGIN y END"; fi
[ "$MAL" = 0 ] || exit 1
echo "OK: los cuatro datos para firmar están y tienen la forma correcta"
