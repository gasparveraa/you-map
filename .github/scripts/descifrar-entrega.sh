#!/usr/bin/env bash
# Abre un archivo hecho con cifrar-entrega.sh y comprueba sus sumas (SUMAS.txt) si las lleva.
# La clave privada NO está en el repositorio: se pasa la ruta de un archivo de fuera. No enseña nunca su contenido.
# Uso: descifrar-entrega.sh <entrada.age> <archivo de clave privada> <carpeta de salida, nueva>
set -euo pipefail
ENTRADA="$1"; CLAVE="$2"; SALIDA="$3"
command -v age >/dev/null || { echo "falta el programa age"; exit 1; }
[ ! -e "$SALIDA" ] || { echo "la carpeta de salida ya existe"; exit 1; }
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
age -d -i "$CLAVE" -o "$TMP/entrega.tgz" "$ENTRADA" || { echo "NO SE ABRE: clave equivocada o archivo alterado"; exit 1; }
mkdir "$TMP/dentro"; tar -xzf "$TMP/entrega.tgz" -C "$TMP/dentro"
if [ -f "$TMP/dentro/SUMAS.txt" ]; then (cd "$TMP/dentro" && sha256sum -c --quiet SUMAS.txt) || { echo "LAS SUMAS NO COINCIDEN"; exit 1; }; echo "OK: sumas correctas"; else echo "AVISO: no lleva SUMAS.txt"; fi
mv "$TMP/dentro" "$SALIDA"; echo "OK: abierto en $SALIDA"
