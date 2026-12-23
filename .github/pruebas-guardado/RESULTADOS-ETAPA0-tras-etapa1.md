# Resultados del banco de pruebas del guardado

Ejecutado el 23/12/2026 16:58 sobre el commit `1b7b1ab`, en Chromium (Playwright) con la app servida en local y sin internet.

Resumen: 6 fallos reproducidos, 7 comprobaciones correctas, 0 errores de prueba.

## P1. localStorage sin espacio durante un guardado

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

## P2. youmap-v1 dañado o vacío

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

## P3. Importación interrumpida a mitad

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Una importación fallida no cambia el progreso guardado | Siguen 127 hexágonos guardados | mensaje «No se ha podido leer Puede que el archivo sea demasiado gran…»; guardados 310 (+183 de una importación a medias) | FALLO REPRODUCIDO |
| Repetirla después deja el mismo resultado que importarla una vez | visitas 492, XP 5520 (importación limpia) | visitas 746 (+254 contadas dos veces), XP 3455 (-2065) | FALLO REPRODUCIDO |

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
  "texto": 7645,
  "legible": true,
  "hexagonos": 310,
  "visitas": 381,
  "xp": 875,
  "paises": 1,
  "importados": 0
 },
 "mensaje_fallo": "No se ha podido leer Puede que el archivo sea demasiado grande para el móvil o que no sea de Google Maps. Prueba con la exportación de la Cronología (location-history.json). Cerrar",
 "mensaje_reintento": "¡Tu vida, pintada! Desde marzo de 2024 hasta marzo de 2024. 76 hexágonos nuevos 0 países n",
 "final": {
  "existe": true,
  "texto": 10074,
  "legible": true,
  "hexagonos": 386,
  "visitas": 746,
  "xp": 3455,
  "paises": 1,
  "importados": 1
 }
}
```

</details>

## P4. Error mientras llegan puntos GPS de TraceGeo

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

## P5. Importación sin guardar anunciada como completada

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

## P6. No sobrescribir datos con un estado vacío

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

## Pendiente de probar en un iPhone real

- Límite real de localStorage dentro de la app (WebKit en iPhone); aquí se simula con un error de cuota.
- TraceGeo.swift real: que drain() borra los puntos antes de que la web los guarde (aquí se imita su regla en el navegador).
- Cierre forzoso de la app por iOS durante un guardado o justo después de recibir puntos (aquí se simula cerrando la página de golpe).
- Que iOS vacíe localStorage por falta de espacio, y qué ve el usuario al volver.
- Importar un historial real grande (Records.json o .zip de Takeout de cientos de MB) sin que la app se cierre.
- Actualizar la app desde TestFlight, reiniciar el iPhone y restaurar una copia de iCloud en otro iPhone.
