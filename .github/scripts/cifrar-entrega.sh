#!/usr/bin/env bash
# Cifra una carpeta entera en UN archivo .age con la clave pública de entrega-pruebas.pub.
# El repositorio es público: lo único que puede salir de aquí es el archivo cifrado. La clave privada no está en GitHub.
# Uso: cifrar-entrega.sh <carpeta> <salida.age>
set -euo pipefail
CARPETA="$1"; SALIDA="$2"; PUB="$(cd "$(dirname "$0")" && pwd)/entrega-pruebas.pub"
command -v age >/dev/null || { echo "::error::falta el programa age"; exit 1; }
[ -d "$CARPETA" ] && [ -n "$(ls -A "$CARPETA")" ] || { echo "::error::no hay nada que cifrar"; exit 1; }
case "$SALIDA" in *.age) ;; *) echo "::error::la salida debe acabar en .age"; exit 1;; esac
grep -qE '^age1[0-9a-z]{58}$' "$PUB" || { echo "::error::clave pública no válida"; exit 1; }
tar -czf - -C "$CARPETA" . | age -R "$PUB" -o "$SALIDA"
[ "$(head -c 21 "$SALIDA")" = "age-encryption.org/v1" ] || { rm -f "$SALIDA"; echo "::error::la salida no está cifrada"; exit 1; }
echo "OK: cifrado ($(wc -c < "$SALIDA" | tr -d ' ') bytes)"
