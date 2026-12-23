#!/usr/bin/env bash
# Comprueba que el paso se ejecuta con pipefail: si un comando falla delante de "| tail",
# el error no puede quedar escondido. Se llama con "source" para mirar las opciones del propio paso.
if (exit 3) | tail -n 1; then
  echo "::error::pipefail no está activo: un fallo de xcodebuild podría quedar oculto por la tubería a tail"
  exit 1
fi
echo "OK  pipefail activo: un fallo delante de una tubería hace fallar el paso"
