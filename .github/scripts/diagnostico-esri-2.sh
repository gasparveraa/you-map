#!/usr/bin/env bash
# Segunda parte del diagnóstico: ¿cómo valida Esri la clave en las teselas? Solo lectura. Las claves nunca se muestran.
set -uo pipefail
: "${KW:?}" "${KI:?}"
tapa() { KW="$KW" KI="$KI" perl -pe 's/\Q$ENV{KW}\E/[CLAVE-WEB]/g; s/\Q$ENV{KI}\E/[CLAVE-IPHONE]/g'; }
ver() { # ETIQUETA URL [Referer]
  local h=(); [ -n "${3:-}" ] && h=(-H "Referer: $3")
  curl -s --max-time 30 "${h[@]}" -o /tmp/b.bin -D /tmp/h.txt "$2"
  printf '%-62s → HTTP %s · %s · %s bytes · %s' "$1" "$(awk 'toupper($1)~/^HTTP/{c=$2}END{print c}' /tmp/h.txt)" \
    "$(grep -i '^content-type:' /tmp/h.txt | tail -1 | cut -d' ' -f2 | tr -d '\r;')" "$(wc -c </tmp/b.bin)" \
    "$(grep -i '^x-cache:' /tmp/h.txt | cut -d' ' -f2 | tr -d '\r')"
  file -b --mime-type /tmp/b.bin | grep -q '^image/' || printf ' · %s' "$(head -c 120 /tmp/b.bin | tr -d '\r\n' | tapa)"; echo
}
E=https://ibasemaps-api.arcgis.com/arcgis/rest/services/World_Imagery/MapServer
t() { echo "$E/tile/14/$((6080 + RANDOM % 200))/$((7920 + RANDOM % 220))"; }
F1=$(head -c 300 /dev/urandom | tr -dc 'A-Za-z0-9' | head -c 60)
F2="AAPT$(head -c 900 /dev/urandom | tr -dc 'A-Za-z0-9' | head -c 289)"   # mismo aspecto y longitud que una clave real
echo "== Clave inventada corta (60 letras): 4 teselas nuevas seguidas, con 3 s entre una y otra"
for i in 1 2 3 4; do ver "falsa-corta · tesela $i" "$(t)?token=$F1" https://example.com/; sleep 3; done
echo "== Clave inventada con aspecto real (AAPT…, 293 caracteres)"
for i in 1 2 3; do ver "falsa-AAPT · tesela $i" "$(t)?token=$F2" https://example.com/; sleep 3; done
echo "== Token vacío y token de 1 letra"
ver "token vacío" "$(t)?token=" https://example.com/
ver "token=x" "$(t)?token=x" https://example.com/
echo "== Lo que usa la app para comprobar la clave (información del servicio ?f=json)"
ver "info · SIN token" "$E?f=json"
ver "info · clave falsa-AAPT" "$E?f=json&token=$F2" https://example.com/
ver "info · clave WEB · Referer tracemapapp.com" "$E?f=json&token=$KW" https://tracemapapp.com/
ver "info · clave WEB · Referer example.com" "$E?f=json&token=$KW" https://example.com/
ver "info · clave IPHONE" "$E?f=json&token=$KI"
echo "== tilemap (lo usa la app para saber si hay zoom alto)"
ver "tilemap · clave falsa-AAPT" "$E/tilemap/14/6180/8020/1/1?f=json&token=$F2" https://example.com/
ver "tilemap · clave WEB · example.com" "$E/tilemap/14/6181/8021/1/1?f=json&token=$KW" https://example.com/
rm -f /tmp/b.bin /tmp/h.txt
