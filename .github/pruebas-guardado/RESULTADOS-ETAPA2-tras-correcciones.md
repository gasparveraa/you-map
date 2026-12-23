# Resultados de las pruebas de la etapa 2

Ejecutado el 23/12/2026 23:38 sobre `c532db1`, en Chromium (Playwright), app en local y sin internet.

- Etapa 2: 45 correctas, 0 fallan, 0 errores de prueba.
- Etapa 0 en modo antiguo (sin IndexedDB): 9 correctas, 4 fallos que siguen, 0 errores de prueba.
- Etapa 1 en modo antiguo (sin IndexedDB): 34 correctas, 0 fallan, 0 errores de prueba.

## M1. Migración: todos los campos y recuentos

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Pasa al almacén nuevo | modo «nuevo» con IndexedDB y sin error de migración | ['nuevo', 'idb', ''] | CORRECTO |
| Recuentos guardados en la migración = recuentos del original | {"campos": 37, "hexagonos": 127, "visitas": 127, "xp": 12345.5, "km": 987.654321, "paises": 3, "lugares": 3, "medallas":… | iguales | CORRECTO |
| Todos los campos se conservan, incluidos antiguos y desconocidos | 37 campos; solo cambian los ajustes que la app toca al arrancar | 37 campos; distintos: ['clean', 'cst', 'gps', 'lf'] | CORRECTO |
| youmap-v1 y youmap-v1-hex10 intactos | Idénticos | youmap-v1 idéntico; hex10 idéntica | CORRECTO |
| Los cambios en memoria son solo los de siempre de la app | Solo ajustes de arranque (ci, clean, cst, ctry, gm, gps, gpsOff, hr, lf, ov, sky, skyk) | ['clean', 'cst', 'gps', 'lf'] | CORRECTO |

<details><summary>Datos medidos</summary>

```json
{
 "diferencias_almacen": [
  "clean",
  "cst",
  "gps",
  "lf"
 ],
 "diferencias_memoria": [
  "clean",
  "cst",
  "gps",
  "lf"
 ],
 "meta": {
  "activo": true,
  "fmt": 1,
  "desde": "youmap-v1",
  "t": 1798064573198,
  "largoOriginal": 8521,
  "sumaOriginal": "13urxsf08vr.29znxqxpu1i.8521",
  "recuentos": {
   "campos": 37,
   "hexagonos": 127,
   "visitas": 127,
   "xp": 12345.5,
   "km": 987.654321,
   "paises": 3,
   "lugares": 3,
   "medallas": 2,
   "misiones": 3,
   "diasMisiones": 2,
   "cofres": 1,
   "dias": 2,
   "racha": 4,
   "mejorRacha": 9,
   "amigos": 1,
   "importaciones": 1,
   "deseos": 3,
   "aMano": 2,
   "vuelos": 3,
   "nombre": "Gaspar 🌍 Señor",
   "color": "#ff8800",
   "uid": "pruebaguardado",
   "perfil": 3,
   "ajustes": "sat|places|atardecer|region|neon|2"
  },
  "gen": 1,
  "lg": "13urxsf08vr.29znxqxpu1i.8521"
 }
}
```

</details>

## M2. Migración: copia exacta del original

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| La copia migrada es exacta | 0 campos distintos y misma suma del texto original | 0 distintos []; generación 1, marca de migración 1 | CORRECTO |

## M3. Migración interrumpida y reintento sin duplicar

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Si la migración falla, se sigue con youmap-v1 | modo «antiguo», con el motivo | ['antiguo', 'Simulación: AbortError'] | CORRECTO |
| Mientras tanto se guarda en youmap-v1 como antes | Los hexágonos del paseo en youmap-v1 (> 127) | 136 | CORRECTO |
| Al volver a abrir, migra con los datos más recientes | modo «nuevo», 136 hexágonos | ['nuevo', '']; almacén 136; memoria 136 | CORRECTO |
| Sin duplicar al reintentar | visitas = las de youmap-v1 (136); XP igual | visitas 136; XP 14890.5 (youmap-v1 14890.5) | CORRECTO |

<details><summary>Datos medidos</summary>

```json
{
 "al": {
  "cur": "A",
  "gen": 1,
  "seq": 0,
  "respaldo": false,
  "diario": {
   "aplicadas": 0,
   "malas": 0,
   "malasEnMedio": 0,
   "huecos": 0
  },
  "recuentos": {
   "campos": 38,
   "hexagonos": 136,
   "visitas": 136,
   "xp": 14890.5,
   "km": 989.9921470775571,
   "paises": 3,
   "lugares": 3,
   "medallas": 11,
   "misiones": 3,
   "diasMisiones": 2,
   "cofres": 1,
   "dias": 3,
   "racha": 1,
   "mejorRacha": 9,
   "amigos": 1,
   "importaciones": 1,
   "deseos": 3,
   "aMano": 2,
   "vuelos": 3,
   "nombre": "Gaspar 🌍 Señor",
   "color": "#ff8800",
   "uid": "pruebaguardado",
   "perfil": 3,
   "ajustes": "sat|paint|atardecer|region|-|2"
  }
 }
}
```

</details>

## M4. Cierres bruscos durante una migración grande

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Cierre brusco en 5 momentos de la migración (200467 hexágonos) | Siempre acaba migrado completo y youmap-v1 intacto | 150 ms: nuevo, 200467 hexágonos, youmap-v1 intacto · 400 ms: nuevo, 200467 hexágonos, youmap-v1 intacto · 800 ms: nuevo, 200467 hexágonos, youmap-v1 intacto · 1500 ms: nuevo, 200467 hexágonos, youmap-v1 intacto · 3000 ms: nuevo, 200467 hexágonos, youmap-v1 intacto | CORRECTO |

## A1. Copias A/B: guardar y leer

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Las copias se alternan entre A y B | A→B→A→B | [['B', 2], ['A', 3], ['B', 4]] | CORRECTO |
| Las dos copias son válidas | Sin errores en A ni en B | {"A": {"err": "", "gen": 3, "n": 380, "m": 2541, "mig": 0}, "B": {"err": "", "gen": 4, "n": 380, "m": 2541, "mig": 0}} | CORRECTO |
| Lo leído (copia + diario) es igual a lo que hay en la app | 0 campos distintos | []; diario {'A': 2, 'B': 1} | CORRECTO |

## A2. Una copia dañada

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Copia nueva dañada (core): se recupera todo | Lo recuperado = lo guardado (0 campos distintos); al reabrir, aviso «recuperado» y copia rehecha | recuperado vs guardado: []; tras reabrir solo ajustes de la app ['clean', 'gps', 'lf', 'ov', 'skyk']; aviso: ['ventana: Tu progreso se ha recuperado']; copias {"A": {"err": "", "gen": 1, "n": 341, "m": 2541, "mig": 1}, "B": {"err": "", "gen": 3, "n": 604, "m": 2721, "mig": 0}} | CORRECTO |
| Copia nueva dañada (hex): se recupera todo | Lo recuperado = lo guardado (0 campos distintos); al reabrir, aviso «recuperado» y copia rehecha | recuperado vs guardado: []; tras reabrir solo ajustes de la app ['clean', 'gps', 'lf', 'ov', 'skyk']; aviso: ['ventana: Tu progreso se ha recuperado']; copias {"A": {"err": "", "gen": 1, "n": 341, "m": 2541, "mig": 1}, "B": {"err": "", "gen": 3, "n": 604, "m": 2721, "mig": 0}} | CORRECTO |
| Copia nueva dañada (cabecera): se recupera todo | Lo recuperado = lo guardado (0 campos distintos); al reabrir, aviso «recuperado» y copia rehecha | recuperado vs guardado: []; tras reabrir solo ajustes de la app ['clean', 'gps', 'lf', 'ov', 'skyk']; aviso: ['ventana: Tu progreso se ha recuperado']; copias {"A": {"err": "", "gen": 1, "n": 341, "m": 2541, "mig": 1}, "B": {"err": "", "gen": 3, "n": 604, "m": 2721, "mig": 0}} | CORRECTO |

## A3. Las dos copias dañadas

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| No empieza vacío ni como usuario nuevo | Ventana «No hemos podido leer tus datos» y sin bienvenida | No hemos podido leer tus datos Las copias guardadas de tus datos están dañadas o no aparec | CORRECTO |
| Ofrece las opciones seguras | Copia de antes del cambio, rescatar hexágonos, guardar lo dañado | en. Para no estropear nada, la app no guardará nada hasta que elijas qué hacer. Usar la copia de antes del cambio (127 hexágonos) Recuperar 127 hexágonos Guardar los datos dañados Volver a intentarlo Seguir sin guardar | CORRECTO |
| Mientras decide no se escribe nada | Copias dañadas sin tocar tras salir de la app | {"A": {"err": "suma", "gen": 3, "n": 385, "m": 2541, "mig": 0}, "B": {"err": "suma", "gen": 2, "n": 378, "m": 2541, "mig": 0}} | CORRECTO |
| «Guardar los datos dañados» descarga todo lo que había | Archivo con las dos copias y los diarios | «Trace Map datos dañados 2026-12-23.txt», 7873 caracteres | CORRECTO |
| Usar la copia de antes guarda aparte lo dañado y sigue con youmap-v1 | Rescate guardado, progreso de youmap-v1, almacén válido, youmap-v1 intacto | rescates ['rescate-1798064832010']; hexágonos 127; lectura 4; youmap-v1 intacto | CORRECTO |

## A4. Fallo al escribir en el almacén

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Avisa del fallo | «No se ha podido guardar tu progreso» por falta de espacio | No se ha podido guardar tu progreso No queda espacio para guardar en este dispositivo. Lo que has he | CORRECTO |
| La copia vigente no se toca | Igual que antes del fallo | igual | CORRECTO |
| «Reintentar» guarda y quita la barra; lo guardado sigue tras un cierre brusco | 136 hexágonos tras reabrir | barra antes «No se ha podido guardar L», después «quitada»; tras reabrir 136 | CORRECTO |

## A5. Cierre brusco durante una copia completa

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Cierre brusco escribiendo 270901 hexágonos, en 4 momentos | Siempre el estado de antes o el de después, completo, sin bloqueo | 50 ms: 270901 hexágonos (después), copias [('A', 'ok'), ('B', 'ok')] · 300 ms: 270901 hexágonos (después), copias [('A', 'ok'), ('B', 'ok')] · 700 ms: 270901 hexágonos (después), copias [('A', 'ok'), ('B', 'ok')] · 1500 ms: 270901 hexágonos (después), copias [('A', 'ok'), ('B', 'ok')] | CORRECTO |

## A6. Un millón de hexágonos

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Copia completa de un millón de hexágonos, escrita y comprobada | Guardada | True en 857 ms (1000559 hexágonos al final) | CORRECTO |
| 40 guardados de un paseo: solo el diario, sin copia completa | Generación 1; diario pequeño; guardados rápidos | generación 1, 40 entradas, 3313 bytes; mediana 0 ms, máximo 1 ms | CORRECTO |
| Tras un cierre brusco se lee todo | 1000559 hexágonos y XP 835 | 1000559 hexágonos, XP 835, en 1054 ms | CORRECTO |
| La app abre ese millón desde el almacén | Modo «nuevo», con escritura | ['nuevo', False, 1]; leer y arrancar 1.5 s | CORRECTO |

<details><summary>Datos medidos</summary>

```json
{
 "almacen": {
  "ok": true,
  "msCopia": 857,
  "n0": 1000000,
  "n": 1000559,
  "gen": 1,
  "seq": 40,
  "jb": 3313,
  "msGuardadoMediana": 0,
  "msGuardadoMax": 1,
  "xp": 835
 },
 "lectura": {
  "modo": "nuevo",
  "n": 1000559,
  "xp": 835,
  "ms": 1054
 },
 "segundos_app": 1.5
}
```

</details>

## A7. Datos de un formato más nuevo

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Formato más nuevo: aviso y nada escrito | «Datos de una versión más nueva»; almacén idéntico tras caminar y salir | Datos de una versión más nueva Tus datos los ha gu; almacén idéntico; barra «Datos de una versión más nueva» | CORRECTO |

## A8. Dos pestañas abiertas

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| La segunda pestaña avisa y no escribe | «Ya está abierto en otra pestaña»; almacén sin cambios | Trace Map ya está abierto en otra pestaña Para no ; [True, 'nuevo']; almacén igual | CORRECTO |

## A9. Usuario nuevo y lectura fallida al abrir

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Usuario nuevo: bienvenida y datos en el almacén nuevo | «Pinta el mundo caminando»; almacén activo; youmap-v1 sin crear | Pinta el mundo caminando Cad; meta True; youmap-v1 False | CORRECTO |
| Lectura nula al abrir: no se pisa youmap-v1 ni se activa el almacén | Aviso; youmap-v1 intacto; almacén sin activar | No hemos podido leer tus datos Al abrir ; youmap-v1 intacto; meta None | CORRECTO |
| Al volver a abrir, migra los datos | 127 hexágonos en el almacén | 127 | CORRECTO |

## A10. Importación con el almacén nuevo

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Con fallo: «Tu historial no se ha guardado» | Sin «¡Tu vida, pintada!» | Tu historial no se ha guardado Lo hemos leído y lo ves en el | CORRECTO |
| Reintentar: se guarda, se anuncia y sigue tras un cierre brusco | «¡Tu vida, pintada!» y más hexágonos | «¡Tu vida, pintada! Desde marzo»; 386 hexágonos | CORRECTO |

## N1. iPhone (imitación): migración, trozos y diario cortado

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Migra a archivos del iPhone | modo «nuevo», motor «nativo» | ['nuevo', 'nativo', ''] | CORRECTO |
| Copia grande en trozos con emoji y acentos | 67951 hexágonos; copia de más de 1 M de caracteres; 0 campos distintos | copia-A 1364759 bytes; distintos ['clean', 'cst', 'lf'] | CORRECTO |
| Archivos esperados y ningún temporal a medias | copia-A, diario-A, estado; sin .tmp | ['base-cfb2jr4ypv-1xkkfsav51l-1500649.tm', 'copia-A.tm', 'diario-A.tm', 'diario-B.tm', 'estado.tm'] | CORRECTO |
| Línea de diario cortada: se descarta y lo confirmado sigue | 67951 hexágonos (lo guardado antes del corte) | 67951; entradas malas {'aplicadas': 2, 'malas': 1, 'malasEnMedio': 0, 'huecos': 0} | CORRECTO |

<details><summary>Datos medidos</summary>

```json
{
 "archivos": {
  "copia-A.tm": 1364759,
  "base-cfb2jr4ypv-1xkkfsav51l-1500649.tm": 1500656,
  "diario-A.tm": 708,
  "diario-B.tm": 0,
  "estado.tm": 581
 }
}
```

</details>

## N2. iPhone (imitación): copia dañada y fallo al sustituir

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Falla la copia completa pero no el diario: guardado, sin falsa alarma, y copia pendiente | Sin aviso de fallo; copia completa marcada para reintentar | ventana «»; pendiente [True, 'Simulación: no se ha podido sustituir el archivo'] | CORRECTO |
| Si falla todo, avisa | Ventana «No se ha podido guardar tu progreso» y barra | ventanas: ['ventana: No se ha podido guardar tu progreso']; barra: No se ha podido guardar  | CORRECTO |
| Copia vigente dañada: se recupera lo último guardado | «Cargado sin copia completa» y 127 hexágonos | «Cargado sin copia completa», 127; distintos []; aviso ['ventana: Tu progreso se ha recuperado'] | CORRECTO |

## G1. Código: cambios de hexágonos apuntados

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Cada cambio de un hexágono queda apuntado | 2 sitios, todos con HEXD.add; 0 borrados sueltos | sin apuntar en líneas []; borrados sueltos 0 | CORRECTO |

## antiguo-etapa0-P1. localStorage sin espacio durante un guardado

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Avisa al usuario de que no se ha podido guardar | Un aviso visible tipo «No se ha podido guardar tu progreso» | 2 guardados fallidos; avisos: ventana: No se ha podido guardar tu progreso | CORRECTO |
| El paseo queda guardado o, si no, se conserva para reintentar | Los 9 hexágonos nuevos del paseo siguen ahí tras reabrir | en memoria 136, guardados 127, tras reabrir 127: se pierden 9 | FALLO REPRODUCIDO |

<details><summary>Datos medidos</summary>

```json
{
 "guardado_antes": {
  "existe": true,
  "texto": 3027,
  "legible": true,
  "hexagonos": 127,
  "visitas": 127,
  "xp": 875,
  "paises": 1,
  "importados": 0
 },
 "en_memoria": {
  "hexagonos": 136,
  "visitas": 136,
  "xp": 1320,
  "paises": 1,
  "importados": 0
 },
 "guardado_despues": {
  "existe": true,
  "texto": 3027,
  "legible": true,
  "hexagonos": 127,
  "visitas": 127,
  "xp": 875,
  "paises": 1,
  "importados": 0
 },
 "tras_reabrir": {
  "existe": true,
  "texto": 3027,
  "legible": true,
  "hexagonos": 127,
  "visitas": 127,
  "xp": 875,
  "paises": 1,
  "importados": 0
 },
 "avisos": [
  "aviso: Misión completada: Pinta 10 hexágonos nuevos+60 XP",
  "aviso: Misión completada: Recorre 3 km\n+120 XP",
  "aviso: Misión completada: Pisa 50 hexágonos\n+60 XP",
  "aviso: Medalla: Primer paso+50 XP",
  "aviso: Medalla: Barrio conocido+150 XP",
  "aviso: Medalla: Primer kilómetro\n+50 XP",
  "aviso: Medalla: 10 km\n+150 XP",
  "ventana: No se ha podido guardar tu progreso"
 ],
 "guardados_fallidos": 2
}
```

</details>

## antiguo-etapa0-P2. youmap-v1 dañado o vacío

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Dañado: avisa de que no se ha podido leer | Aviso o pantalla de recuperación | en memoria 0 hexágonos; avisos: ventana: No hemos podido leer tus datos | CORRECTO |
| Dañado: conserva los datos originales | El texto original sigue en localStorage para poder recuperarlo | conservado | CORRECTO |
| Vacío: avisa y ofrece recuperar la copia youmap-v1-hex10 | Aviso u oferta de recuperar | en memoria 0 hexágonos; avisos: ventana: No hemos podido leer tus datos; la copia hex10 (217 hexágonos) sigue ahí pero no se usa | CORRECTO |

<details><summary>Datos medidos</summary>

```json
{
 "dañado": {
  "original_intacto_nada_mas_abrir": true,
  "hexagonos_en_memoria": 0,
  "avisos": [
   "ventana: No hemos podido leer tus datos",
   "ventana: Sin tu ubicación"
  ],
  "original_conservado": true,
  "guardado_ahora": "{\"v\": 4, \"name\": \"Prueba\", \"color\": \"#2e5bff\", \"hex\": {\"89390cb1b0bffff\": 1, \"89…"
 },
 "vacío": {
  "hexagonos_en_memoria": 0,
  "avisos": [
   "ventana: No hemos podido leer tus datos",
   "ventana: Sin tu ubicación"
  ],
  "copia_hex10_intacta": true
 }
}
```

</details>

## antiguo-etapa0-P3. Importación interrumpida a mitad

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Una importación fallida no cambia el progreso guardado | Siguen 127 hexágonos guardados | mensaje «No se ha podido leer Puede que el archivo sea demasiado gran…»; guardados 127 (+0 de una importación a medias) | CORRECTO |
| Repetirla después deja el mismo resultado que importarla una vez | visitas 492, XP 5520 (importación limpia) | visitas 492 (+0 contadas dos veces), XP 5520 (+0) | CORRECTO |

<details><summary>Datos medidos</summary>

```json
{
 "control": {
  "existe": true,
  "texto": 10074,
  "legible": true,
  "hexagonos": 386,
  "visitas": 492,
  "xp": 5520,
  "paises": 1,
  "importados": 1
 },
 "antes": {
  "existe": true,
  "texto": 3037,
  "legible": true,
  "hexagonos": 127,
  "visitas": 127,
  "xp": 875,
  "paises": 1,
  "importados": 0
 },
 "tras_fallo": {
  "existe": true,
  "texto": 3045,
  "legible": true,
  "hexagonos": 127,
  "visitas": 127,
  "xp": 875,
  "paises": 1,
  "importados": 0
 },
 "mensaje_fallo": "No se ha podido leer Puede que el archivo sea demasiado grande para el móvil o que no sea de Google Maps. Prueba con la exportación de la Cronología (location-history.json). Cerrar",
 "mensaje_reintento": "¡Tu vida, pintada! Desde marzo de 2024 hasta marzo de 2024. 259 hexágonos nuevos 0 países ",
 "final": {
  "existe": true,
  "texto": 10074,
  "legible": true,
  "hexagonos": 386,
  "visitas": 492,
  "xp": 5520,
  "paises": 1,
  "importados": 1
 }
}
```

</details>

## antiguo-etapa0-P4. Error mientras llegan puntos GPS de TraceGeo

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Error con un punto: los demás no se pierden | Se aplican o quedan pendientes los 40 puntos (9 hexágonos en la prueba sin fallo) | el plugin entregó y borró 40; quedan pendientes 0; guardados 1 hexágonos; ningún aviso; enseña la bienvenida de usuario nuevo («Pinta el mundo caminando») (sí hubo 4 avisos o ventanas de otro tipo, p. ej. misiones; se listan en los datos medidos) | FALLO REPRODUCIDO |
| Cierre brusco tras recibir los puntos: se recuperan al reabrir | 9 hexágonos tras reabrir, o los puntos siguen pendientes | pendientes en el plugin: 0 antes del cierre y 0 después; guardados tras reabrir: 0 | FALLO REPRODUCIDO |

<details><summary>Datos medidos</summary>

```json
{
 "control": {
  "existe": true,
  "texto": 705,
  "legible": true,
  "hexagonos": 9,
  "visitas": 9,
  "xp": 645,
  "paises": 1,
  "importados": 0
 },
 "error": {
  "entregados_y_borrados": 40,
  "pendientes": 0,
  "guardado": {
   "existe": true,
   "texto": 530,
   "legible": true,
   "hexagonos": 1,
   "visitas": 1,
   "xp": 555,
   "paises": 1,
   "importados": 0
  },
  "avisos": [
   "ventana: Pinta el mundo caminando",
   "aviso: ¡Nivel 4!",
   "ventana: España",
   "aviso: Medalla: Primer paso\n+50 XP"
  ]
 },
 "cierre": {
  "pendientes_antes": 0,
  "pendientes_despues": 0,
  "guardado": {
   "existe": true,
   "texto": 362,
   "legible": true,
   "hexagonos": 0,
   "visitas": 0,
   "xp": 0,
   "paises": 0,
   "importados": 0
  }
 },
 "nota": "TraceGeo simulado en el navegador con la regla de TraceGeo.swift (drain vacía la lista al entregarla). El plugin real está pendiente de probar en un iPhone."
}
```

</details>

## antiguo-etapa0-P5. Importación sin guardar anunciada como completada

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| No se anuncia como completada | Un mensaje de error en lugar de «¡Tu vida, pintada!» | «Tu historial no se ha guardado Lo hemos leído y lo ves en el mapa (259 hexágonos nuevos), pero no se ha podido…» | CORRECTO |
| Lo anunciado está guardado | Los 259 hexágonos nuevos siguen tras reabrir | guardados 127 (antes 127); tras reabrir 127; la marca de «ya importado» estaba en memoria pero no se guardó | FALLO REPRODUCIDO |

<details><summary>Datos medidos</summary>

```json
{
 "antes": {
  "existe": true,
  "texto": 3037,
  "legible": true,
  "hexagonos": 127,
  "visitas": 127,
  "xp": 875,
  "paises": 1,
  "importados": 0
 },
 "en_memoria": {
  "hexagonos": 386,
  "visitas": 492,
  "xp": 5520,
  "paises": 1,
  "importados": 1
 },
 "guardado": {
  "existe": true,
  "texto": 3037,
  "legible": true,
  "hexagonos": 127,
  "visitas": 127,
  "xp": 875,
  "paises": 1,
  "importados": 0
 },
 "tras_reabrir": {
  "existe": true,
  "texto": 3037,
  "legible": true,
  "hexagonos": 127,
  "visitas": 127,
  "xp": 875,
  "paises": 1,
  "importados": 0
 },
 "mensaje": "Tu historial no se ha guardado Lo hemos leído y lo ves en el mapa (259 hexágonos nuevos), pero no se ha podido guardar. No queda espacio para guardar en este dispositivo. Si cierras la app, se perderá. Reintentar Guardar una copia Cerrar",
 "avisos": [
  "aviso: Misión completada: Pinta 10 hexágonos nuevos+60 XP",
  "aviso: Misión completada: Recorre 3 km\n+120 XP",
  "aviso: Misión completada: Pisa 50 hexágonos\n+60 XP",
  "ventana: Sin tu ubicación",
  "ventana: Tu vida en el mapa",
  "aviso: Medalla: Primer paso+50 XP",
  "aviso: Medalla: Barrio conocido+150 XP",
  "aviso: Medalla: Primer kilómetro+50 XP",
  "aviso: Medalla: 10 km+150 XP",
  "aviso: Medalla: Maratón+400 XP",
  "aviso: Medalla: 100 km+1000 XP",
  "aviso: Medalla: Primer sello+50 XP",
  "aviso: Medalla: 5 sellos+150 XP",
  "aviso: Medalla: Patrimonio\n+150 XP",
  "aviso: Medalla: Capitalino\n+50 XP",
  "ventana: Tu historial no se ha guardado"
 ]
}
```

</details>

## antiguo-etapa0-P6. No sobrescribir datos con un estado vacío

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| No guarda un progreso vacío encima de datos que no ha leído | Siguen los 127 hexágonos guardados | al arrancar la lectura falló una vez; nada más abrir quedan 127 guardados; en memoria 0; al salir de la app 127 | CORRECTO |
| Avisa de que no ha podido leer los datos | Aviso o pantalla de recuperación | avisos: ventana: No hemos podido leer tus datos | CORRECTO |

<details><summary>Datos medidos</summary>

```json
{
 "hexagonos_guardados_al_abrir_la_app": 127,
 "en_memoria": {
  "hexagonos": 0,
  "visitas": 0,
  "xp": 0,
  "paises": 0,
  "importados": 0
 },
 "guardado_tras_salir": {
  "existe": true,
  "texto": 3199,
  "legible": true,
  "hexagonos": 127,
  "visitas": 127,
  "xp": 635,
  "paises": 1,
  "importados": 0
 },
 "avisos": [
  "ventana: No hemos podido leer tus datos",
  "ventana: Sin tu ubicación"
 ]
}
```

</details>

## antiguo-etapa1-E1. Fallo al guardar: aviso, barra y reintentar

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Antes del fallo no hay barra | Sin barra | sin barra | CORRECTO |
| El fallo abre un aviso claro | «No se ha podido guardar tu progreso» con Reintentar y Guardar una copia | No se ha podido guardar tu progreso No queda espacio para guardar en este dispositivo. Lo que has hecho desde el último guardado está solo e | CORRECTO |
| Tras cerrar el aviso queda una barra fija | Barra con Reintentar y Copia | No se ha podido guardar Lo último que has hecho está solo en la app abierta.  Reintentar Copia | CORRECTO |
| «Reintentar» guarda cuando vuelve el espacio | 136 hexágonos guardados, barra quitada y aviso «Progreso guardado» | 136 guardados; barra: quitada; avisos: ['aviso: Progreso guardado'] | CORRECTO |

<details><summary>Datos medidos</summary>

```json
{
 "en_memoria": {
  "hexagonos": 136,
  "visitas": 136,
  "xp": 1320,
  "paises": 1,
  "importados": 0
 }
}
```

</details>

## antiguo-etapa1-E1b. Fallo al guardar: copia descargable y perfil

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Al fallar, el perfil no dice «Perfil guardado» | Otro mensaje | aviso: Misión completada: Pinta 10 hexágonos nuevos+60 XP; aviso: Misión completada: Recorre 3 km +120 XP; aviso: Misión completada: Pisa 50 hexágonos +60 XP; aviso: Perfil cambiado, pero sin guardar | CORRECTO |
| La copia descargada lleva todo el progreso | 127 hexágonos y el nombre nuevo | archivo «Trace Map copia 2026-12-23.json», 127 hexágonos, nombre «Copia de prueba» | CORRECTO |

## antiguo-etapa1-E2. Datos dañados: bloqueo sin pisar nada

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| No se trata como usuario nuevo | Sin «Pinta el mundo caminando»; ventana de recuperación | No hemos podido leer tus datos Los datos guardados están dañados o vacíos y no se han podido abrir. Para no estropearlos, la app no guardará nada hasta que elij | CORRECTO |
| Ofrece recuperar, guardar los originales, reintentar y empezar de cero | Las cuatro opciones; recuperar los 84 hexágonos enteros que quedan en el texto | as qué hacer. Tus datos originales siguen en este dispositivo. Se pueden rescatar 84 hexágonos. Los sellos, medallas y nivel no. Recuperar 84 hexágonos Guardar los datos originales Volver a intentarlo Empezar de cero Seguir sin guardar | CORRECTO |
| Barra fija mientras esté bloqueado | Barra «Tus datos no se han podido leer» | Tus datos no se han podido leer No se guarda nada, para no estropearlos.  Opciones | CORRECTO |
| Aunque se camine y se salga de la app, el original no cambia | youmap-v1 idéntico | idéntico | CORRECTO |
| «Guardar los datos originales» descarga el texto exacto | Archivo con el mismo texto | «Trace Map datos originales 2026-12-23.txt», idéntico (1919 caracteres) | CORRECTO |

## antiguo-etapa1-E3. Datos dañados: recuperar con copia aparte

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Copia aparte del original antes de escribir | youmap-v1-rescate-… con el texto original exacto | ['youmap-v1-rescate-1798065366555']; idéntica | CORRECTO |
| Guarda los hexágonos rescatados | Los 84 hexágonos enteros que quedan en el texto, sin barra | 84 guardados; barra: quitada | CORRECTO |
| youmap-v1-hex10 no se toca | Idéntica | idéntica | CORRECTO |
| Al reabrir, todo normal | 84 hexágonos y sin ventana de recuperación | 84; ventana: ninguna | CORRECTO |

<details><summary>Datos medidos</summary>

```json
{
 "claves": [
  "youmap-v1",
  "youmap-v1-hex10",
  "youmap-v1-rescate-1798065366555"
 ]
}
```

</details>

## antiguo-etapa1-E4. youmap-v1 vacío: recuperar desde youmap-v1-hex10

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Ofrece recuperar desde la copia antigua | «Se pueden rescatar 39 hexágonos de una copia antigua» | No hemos podido leer tus datos Los datos guardados están dañados o vacíos y no se han podido abrir. Para no estropearlos, la app no guardará nada hasta que elijas qué hacer. Tus datos originales siguen en este dispositiv | CORRECTO |
| Recupera esos hexágonos | 39 guardados | 39 | CORRECTO |
| No toca youmap-v1-hex10 y guarda aparte el original vacío | hex10 idéntica y copia de rescate | hex10 idéntica; rescate: ['youmap-v1-rescate-1798065385554'] | CORRECTO |

## antiguo-etapa1-E5. Sin espacio para la copia aparte

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Pide guardar antes el archivo | «Primero, guarda tus datos originales» | Primero, guarda tus datos originales No hay espacio para guardar una copia apart | CORRECTO |
| Mientras tanto no se escribe nada | youmap-v1 idéntico y sin copias a medias | idéntico; claves: ['youmap-v1'] | CORRECTO |
| Tras guardar el archivo (idéntico al original), se recupera | archivo idéntico y 84 hexágonos guardados | «Trace Map datos originales 2026-12-23.txt» idéntico; 84 guardados | CORRECTO |

## antiguo-etapa1-E6. Empezar de cero con copia aparte

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Pide confirmación | «¿Empezar de cero?» | ¿Empezar de cero? Antes se guardará aparte una copia de tus datos originales. Em | CORRECTO |
| Guarda aparte el original y luego empieza vacío | Copia de rescate idéntica; 0 hexágonos; hex10 intacta | rescate idéntica; 0 hexágonos; hex10 intacta | CORRECTO |

## antiguo-etapa1-E7. Lectura fallida al abrir: volver a abrir

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Avisa y no pisa | Ventana de aviso; siguen 127 guardados | No hemos podido leer tus datos Al abrir la app no se pudieron leer tus; 127 guardados | CORRECTO |
| Al volver a abrir, aparecen los datos | 127 hexágonos en la app | 127 | CORRECTO |

## antiguo-etapa1-E8. Importación sin guardar: reintentar

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Dice claramente que no se ha guardado | «Tu historial no se ha guardado … no se ha podido guardar» | Tu historial no se ha guardado Lo hemos leído y lo ves en el mapa (259 hexágonos nuevos), pero no se ha podido guardar. No queda espacio para guardar  | CORRECTO |
| «Reintentar» guarda y solo entonces dice «¡Tu vida, pintada!» | Mensaje de éxito y datos guardados | «¡Tu vida, pintada! Desde marzo de 2024 h…»; 386 guardados | CORRECTO |
| Lo guardado sigue tras un cierre brusco | 386 hexágonos | 386 | CORRECTO |

## antiguo-etapa1-E9. El navegador no deja leer

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Avisa y no escribe nada | Ventana de aviso; 0 escrituras; datos intactos | No hemos podido leer tus datos Este dispositivo no deja leer; 0 escrituras; intactos | CORRECTO |

## antiguo-etapa1-E10. Regresiones: lo que ya funcionaba

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Usuario nuevo: bienvenida y se guarda | «Pinta el mundo caminando», youmap-v1 creado, sin barra | Pinta el mundo caminando Cada ; youmap-v1 creado; barra: no | CORRECTO |
| Uso normal: lo pintado se guarda | 136 guardados, sin barra ni avisos | 136; barra: no | CORRECTO |
| Importación normal: «¡Tu vida, pintada!» y queda guardada | Mensaje de éxito; más hexágonos tras un cierre brusco | «¡Tu vida, pintada! Desde marzo…»; 386 guardados | CORRECTO |
| Perfil, Cargar y Borrar todo funcionan y lo dicen | «Perfil guardado», 50 cargados, 0 tras borrar | nombre «Nombre nuevo»; cargados 50; tras borrar 0; avisos: ['aviso: Perfil guardado', 'aviso: Progreso cargado', 'aviso: Progreso borrado'] | CORRECTO |
| Sin errores de JavaScript | 0 errores | 0: [] | CORRECTO |

