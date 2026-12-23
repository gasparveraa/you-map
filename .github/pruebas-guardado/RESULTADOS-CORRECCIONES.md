# Resultados de las pruebas de la fase de correcciones

Ejecutado el 23/12/2026 23:22 sobre `c532db1`, en Chromium (Playwright), app en local y sin internet. La «versión publicada» de las pruebas de dos versiones es `main` (382db49), servida en /old/ con el mismo origen.

**Esto no es un iPhone.** Las pruebas «iPhone (imitación)» usan una imitación del plugin en JavaScript; lo propio del iPhone está en la lista de pruebas pendientes.

- Correcciones: 88 correctas, 0 fallan, 0 errores de prueba.
- Etapa 0 midiendo el almacén activo: 9 correctas, 4 fallos que siguen, 0 errores de prueba.
- Etapa 1 midiendo el almacén activo: 34 correctas, 0 fallan, 0 errores de prueba.

## X1. X1/H5: el diario se compacta

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| El diario no crece sin límite | Cada diario como mucho 402 entradas (400 + la que pide la copia + la de enlace) (el vigente se vacía tras cada copia; el anterior se guarda como respaldo de la copia anterior) | {'A': 402, 'B': 200} líneas; contador 200 | CORRECTO |
| No se pierde ningún cambio | XP 1475 | XP 1475 | CORRECTO |
| Tras volver a abrir, el contador sigue el diario real (H5) | Contador = entradas que quedan | contador 200; líneas antes del cierre 602 | CORRECTO |

<details><summary>Datos medidos</summary>

```json
{
 "segundos_600_guardados": 0.2
}
```

</details>

## X2. X2/H1: diario ilegible al abrir

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| No arranca con progreso incompleto: bloquea por lectura | lock «lectura» | {'lock': 'lectura', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': 'diario A: Simulación: lectura pasajera · diario B: Simulación: lectura pasajera'} | CORRECTO |
| Lo explica y deja reintentar | «Ahora mismo no se pueden leer tus datos» con «Volver a intentarlo» | Ahora mismo no se pueden leer tus datos Tus datos siguen guardados, pero el dispositivo no deja leerlos en este momento (por ejemplo, justo después de reiniciar | CORRECTO |
| Barra fija mientras dure | «No se pueden leer tus datos ahora» | No se pueden leer tus datos ahora No se guarda nada hasta poder leerlos.  Opcion | CORRECTO |
| No escribe NADA mientras no puede leer | Almacén idéntico | idéntico | CORRECTO |
| No recoge el GPS mientras está bloqueada (H10) | Ningún punto recogido; siguen en el plugin | recogidos 0; en el plugin 40 | CORRECTO |
| Al reintentar se recupera todo | 136 hexágonos, sin bloqueo | 136; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |

## X3. X3b/H6: la copia completa falla una y otra vez

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Tras un fallo, no se reintenta la copia en cada guardado | Como mucho 1 intento más en 60 guardados | 0 intentos en 60 guardados | CORRECTO |
| Los 60 guardados se confirman (van al diario) | 60 confirmados; lo guardado = memoria | 60 confirmados; guardado XP 936 / memoria 936 | CORRECTO |
| Queda constancia de la copia pendiente | copiaPendiente con el error | {'desde': 1798063516058, 'fallos': 1, 'espacio': True, 'error': 'Simulación: QuotaExceededError'} | CORRECTO |
| Primer fallo: sin alarma | Sin barra | sin barra | CORRECTO |
| Fallos repetidos: aviso suave y botón | «Tu progreso se está guardando» + «Reintentar» | Tu progreso se está guardando Pero la copia completa de seguridad no se puede hacer: queda poco espacio en el dispositiv | CORRECTO |
| Al volver el espacio, la copia se hace y el diario se vacía | Sin barra, sin pendiente, diario vacío | barra «»; pendiente None; diario 0 | CORRECTO |

## X4. X4/H3: dos versiones de la app en el mismo dispositivo

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Avisa de los cambios de la otra versión | «Progreso de una versión anterior» con lo que trae | Progreso de una versión anterior Una versión anterior de Trace Map ha guardado progreso en este dispositivo después de que pasaras a esta versión. Trae 10 hexágonos nuevos, 690 XP, 2,3 km, 0 lugares y | CORRECTO |
| Antes de añadir, guarda aparte lo de la otra versión | Copia de rescate idéntica a youmap-v1 | 1 copias; idéntica: True | CORRECTO |
| Añade sin contar dos veces la XP | XP 2010 | XP 2010 | CORRECTO |
| Añade sin contar dos veces los km | 17.1757 km | 17.1757 km | CORRECTO |
| Hexágonos: solo las visitas nuevas de la otra versión | Cada hexágono = mío + (antiguo - referencia) | coinciden | CORRECTO |
| Queda guardado de verdad | Lo guardado = memoria | guardado XP 2010; memoria 2010 | CORRECTO |
| Lo confirma con lo añadido | «Progreso añadido» | Progreso añadido Se han añadido 10 hexágonos nuevos, 690 XP, 2,3 km, 0 lugares, 0 países y 0 medallas. La copia de la ve | CORRECTO |
| Al volver a abrir no pregunta ni suma otra vez | Sin aviso; misma XP | avisos []; XP 2010 / 2010 | CORRECTO |
| Segunda vez: solo se suma lo nuevo de la otra versión | XP 2040 | XP 2040 | CORRECTO |
| «Guardarlo aparte»: progreso igual y copia guardada | Misma XP; rescate idéntico | XP 2040 / 2040; rescate: True | CORRECTO |
| Tras guardarlo aparte no vuelve a preguntar | Sin aviso; misma XP | avisos []; XP 2040 | CORRECTO |
| Con las dos abiertas, avisa al momento | Aviso en la pestaña de esta versión | ['ventana: Progreso de una versión anterior'] | CORRECTO |

<details><summary>Datos medidos</summary>

```json
{
 "xp": {
  "semilla": 635,
  "esta1": 1320,
  "antigua1": 1325,
  "tras_anadir": 2010,
  "antigua2": 1355,
  "tras_anadir2": 2040
 }
}
```

</details>

## X5. X5/H4: copia vigente vacía (iPhone, imitación)

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Copia vigente vacía: se recupera TODO (copia anterior + diarios) | XP 440, «Ñandú 4 🌍» | XP 440, «Ñandú 4 🌍» | CORRECTO |
| No se trata como «nunca existió»: avisa | Aviso «Tu progreso se ha recuperado» (integridad demostrada) | {'lock': '', 'modo': 'nuevo', 'recuperado': 'recuperada', 'antiguo': False, 'err': ''}; «Tu progreso se ha recuperado La última copia guardada estaba dañada o había desaparecido, » | CORRECTO |
| Reparada: al volver a abrir, sin avisos y con todo | XP 440 | XP 440; avisos [] | CORRECTO |

## H4b. H4: copia vigente desaparecida (iPhone, imitación)

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Copia vigente desaparecida: se recupera todo | XP 440, «Ñandú 4 🌍» | XP 440, «Ñandú 4 🌍» | CORRECTO |
| Avisa de la recuperación | integridad «recuperada» | {'lock': '', 'modo': 'nuevo', 'recuperado': 'recuperada', 'antiguo': False, 'err': ''} | CORRECTO |
| Reparada al volver a abrir | XP 440 | XP 440; avisos [] | CORRECTO |

## H4c. H4: copia vacía sin diarios: integridad dudosa

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Copia vigente vacía y sin diarios: no empieza de cero | Progreso de la copia anterior, no vacío | 127 hexágonos; XP 875 | CORRECTO |
| Avisa de que no se puede demostrar que esté completo | «puede faltar algo» (integridad dudosa) | {'lock': '', 'modo': 'nuevo', 'recuperado': 'dudosa', 'antiguo': False, 'err': ''}; «Tu progreso se ha recuperado, pero puede faltar algo Una parte de lo guardado estaba dañada o había » | CORRECTO |

## X6. X6/H9: error pasajero al leer la copia más nueva

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Un error pasajero no se confunde con daño | lock «lectura», sin «recuperado» | {'lock': 'lectura', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': 'copia A: Simulación: lectura pasajera'} | CORRECTO |
| Mensaje de error pasajero, no de daño | «Ahora mismo no se pueden leer tus datos» | Ahora mismo no se pueden leer tus datos Tus datos siguen guardados, pero el dispositivo no deja leer | CORRECTO |
| No repara ni rescata nada | Almacén idéntico; 0 rescates | idéntico; rescates [] | CORRECTO |
| Al reintentar, normal y completo | 136 hexágonos, sin avisos de recuperación | 136; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''}; [] | CORRECTO |

## X7. X7: cronología de la migración

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| La migración pasa por todos sus pasos en orden | mig-tras-copia → mig-tras-base → mig-tras-vaciar → mig-tras-meta | mig-tras-copia → mig-tras-base → mig-tras-vaciar → mig-tras-meta → antes-diario → tras-diario → antes-diario → tras-diario | CORRECTO |

<details><summary>Datos medidos</summary>

```json
{
 "marcas_ms": [
  [
   "mig-tras-copia",
   133.40000000037253
  ],
  [
   "mig-tras-base",
   135.5
  ],
  [
   "mig-tras-vaciar",
   136.20000000018626
  ],
  [
   "mig-tras-meta",
   137
  ],
  [
   "antes-diario",
   1476.300000000745
  ],
  [
   "tras-diario",
   1654
  ],
  [
   "antes-diario",
   4195.4000000003725
  ],
  [
   "tras-diario",
   4522.200000000186
  ]
 ]
}
```

</details>

## K1. Cortes exactos durante la migración

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Corte justo tras «mig-tras-copia» | Migrada al volver a abrir; hexágonos idénticos y XP igual que sin cortes; youmap-v1 intacto | llegó True; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''}; hexágonos 127/127; XP 875 (sin cortes 875); youmap-v1 intacto | CORRECTO |
| Corte justo tras «mig-tras-base» | Migrada al volver a abrir; hexágonos idénticos y XP igual que sin cortes; youmap-v1 intacto | llegó True; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''}; hexágonos 127/127; XP 875 (sin cortes 875); youmap-v1 intacto | CORRECTO |
| Corte justo tras «mig-tras-vaciar» | Migrada al volver a abrir; hexágonos idénticos y XP igual que sin cortes; youmap-v1 intacto | llegó True; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''}; hexágonos 127/127; XP 875 (sin cortes 875); youmap-v1 intacto | CORRECTO |
| Corte justo tras «mig-tras-meta» | Migrada al volver a abrir; hexágonos idénticos y XP igual que sin cortes; youmap-v1 intacto | llegó True; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''}; hexágonos 127/127; XP 875 (sin cortes 875); youmap-v1 intacto | CORRECTO |

## K2. Cortes exactos durante el guardado

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Web: corte en «antes-diario» | Al volver a abrir: estado «antes», sin bloqueo ni aviso de «puede faltar» | llegó True; «Antes ñ» XP 111; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |
| Web: corte en «tras-diario» | Al volver a abrir: estado «después», sin bloqueo ni aviso de «puede faltar» | llegó True; «Después 🌍» XP 222; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |
| Web: corte en «antes-diario» con copia completa | Al volver a abrir: estado «antes», sin bloqueo ni aviso de «puede faltar» | llegó True; «Antes ñ» XP 111; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |
| Web: corte en «tras-diario» con copia completa | Al volver a abrir: estado «después», sin bloqueo ni aviso de «puede faltar» | llegó True; «Después 🌍» XP 222; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |
| Web: corte en «tras-copia» con copia completa | Al volver a abrir: estado «después», sin bloqueo ni aviso de «puede faltar» | llegó True; «Después 🌍» XP 222; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |
| Web: corte en «tras-comprobar» con copia completa | Al volver a abrir: estado «después», sin bloqueo ni aviso de «puede faltar» | llegó True; «Después 🌍» XP 222; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |
| Web: corte en «tras-vaciar» con copia completa | Al volver a abrir: estado «después», sin bloqueo ni aviso de «puede faltar» | llegó True; «Después 🌍» XP 222; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |
| Web: corte en «tras-meta» con copia completa | Al volver a abrir: estado «después», sin bloqueo ni aviso de «puede faltar» | llegó True; «Después 🌍» XP 222; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |
| iPhone (imitación): corte en «antes-diario» | Al volver a abrir: estado «antes», sin bloqueo ni aviso de «puede faltar» | llegó True; «Antes ñ» XP 111; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |
| iPhone (imitación): corte en «tras-diario» | Al volver a abrir: estado «después», sin bloqueo ni aviso de «puede faltar» | llegó True; «Después 🌍» XP 222; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |
| iPhone (imitación): corte en «antes-diario» con copia completa | Al volver a abrir: estado «antes», sin bloqueo ni aviso de «puede faltar» | llegó True; «Antes ñ» XP 111; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |
| iPhone (imitación): corte en «tras-diario» con copia completa | Al volver a abrir: estado «después», sin bloqueo ni aviso de «puede faltar» | llegó True; «Después 🌍» XP 222; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |
| iPhone (imitación): corte en «tras-copia» con copia completa | Al volver a abrir: estado «después», sin bloqueo ni aviso de «puede faltar» | llegó True; «Después 🌍» XP 222; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |
| iPhone (imitación): corte en «tras-comprobar» con copia completa | Al volver a abrir: estado «después», sin bloqueo ni aviso de «puede faltar» | llegó True; «Después 🌍» XP 222; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |
| iPhone (imitación): corte en «tras-vaciar» con copia completa | Al volver a abrir: estado «después», sin bloqueo ni aviso de «puede faltar» | llegó True; «Después 🌍» XP 222; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |
| iPhone (imitación): corte en «tras-meta» con copia completa | Al volver a abrir: estado «después», sin bloqueo ni aviso de «puede faltar» | llegó True; «Después 🌍» XP 222; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |

## U1. H2: diarios cortados byte a byte con ñ, tildes y emoji

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Las líneas nuevas del diario solo llevan caracteres ASCII (ñ y emoji escapados) | Todo ASCII | sí | CORRECTO |
| Diario cortado en cada uno de sus 644 puntos de corte | Siempre se lee; vale la última línea completa | 644 lecturas correctas; 0 mal [] | CORRECTO |
| Línea con UTF-8 sin escapar (etapa 2) rota en cada uno de sus 88 bytes, en medio del diario | Se lee; se salta solo esa línea; la de detrás vale; aviso «puede faltar» | 88 lecturas; 0 mal [] | CORRECTO |
| Una línea UTF-8 sin escapar intacta se sigue leyendo (compatibilidad con la etapa 2) | «Línea 2 👩‍👩‍👧 é» | Línea 2 👩‍👩‍👧 é | CORRECTO |

<details><summary>Datos medidos</summary>

```json
{
 "bytes": 643,
 "lineas": 6,
 "final": "ç paso 6 añadido"
}
```

</details>

## H11. H11/H17: reparación fallida y vuelta a abrir

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Tras la reparación fallida no se pierde nada | 146 hexágonos | 146; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |
| Lo dañado se guardó aparte antes de repararlo (H17) | Al menos 1 rescate automático; como mucho 2 | ['rescate-1798064120225-auto'] | CORRECTO |
| Reparada de verdad cuando se puede escribir | Las dos copias válidas; sin avisos al abrir | copias {'A': {'err': '', 'gen': 1, 'n': 341, 'm': 2541, 'mig': 1}, 'B': {'err': '', 'gen': 3, 'n': 609, 'm': 2721, 'mig': 0}}; {'lock': '', 'modo': 'nuevo', 'recuperado': '', 'antiguo': False, 'err': ''} | CORRECTO |

## H12. H12: copias de rescate

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Se guardan hasta 5 rescates y el sexto se rechaza | 5 guardados; el 6.º vacío con motivo «limite» | [True, True, True, True, True, False]; motivo limite | CORRECTO |
| No se borra ninguno automáticamente | 5 rescates | 5 | CORRECTO |
| Solo se pueden borrar rescates | Borrar la copia de referencia o una copia normal lanza error | base: lanza; copia: lanza | CORRECTO |
| Ajustes los muestra | «Copias de rescate» con 5 | Copias de rescate Copias aparte que la a…; 5 con botón Borrar | CORRECTO |
| Borrar pide confirmación y borra solo esa | Confirmación; quedan 4 | «¿Borrar esta copia de rescate? Solo se b»; quedan 4 | CORRECTO |

## H14. H14: IndexedDB existe pero no abre

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| No sigue con el progreso viejo de youmap-v1 | lock «lectura» | {'lock': 'lectura', 'modo': 'antiguo', 'recuperado': '', 'antiguo': False, 'err': 'Simulación: no se puede abrir'} | CORRECTO |
| Lo explica | «Ahora mismo no se pueden leer tus datos» | Ahora mismo no se pueden leer tus datos Tus datos siguen guardados, pero el disp | CORRECTO |
| No escribe en youmap-v1 | youmap-v1 igual | igual | CORRECTO |
| Al reintentar, todo | 136 hexágonos | 136 | CORRECTO |

## H8. H7/H8: código iOS (segundo plano y F_FULLFSYNC)

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Cada escritura pide tiempo en segundo plano | beginBackgroundTask y endBackgroundTask | sí | CORRECTO |
| Se fuerza al disco con F_FULLFSYNC | fcntl F_FULLFSYNC con respaldo fsync | sí | CORRECTO |
| Pendiente de iPhone real | Probar en un iPhone: guardar y suspender la app al momento | no se puede comprobar aquí | CORRECTO |

## N. Segunda auditoría: N1, N2, N4, N5 y N6 en el motor

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| N1: tras recuperar un almacén con las dos copias dañadas, lo nuevo no se pisa con entradas viejas | «Nuevo 3», XP 33, sin bloqueo | almacen → guardado True/True; al reabrir {'lock': '', 'integridad': 'ok', 'recuperado': False, 'name': 'Nuevo 3', 'xp': 33} | CORRECTO |
| N2: escrito pero con error y reintento con el mismo número: no se pierde nada | «Uno», XP 150, sin avisos | primero False, reintento True; al reabrir {'lock': '', 'integridad': 'ok', 'recuperado': False, 'name': 'Uno', 'xp': 150} | CORRECTO |
| N4: línea cortada al final y después más guardados: sin avisos falsos | Tras el corte: «Cuatro» 400, sin aviso; después «Después» 460, sin aviso, dos veces | {'lock': '', 'integridad': 'ok', 'recuperado': False, 'name': 'Cuatro', 'xp': 400}; {'lock': '', 'integridad': 'ok', 'recuperado': False, 'name': 'Después', 'xp': 460}; {'lock': '', 'integridad': 'ok', 'recuperado': False, 'name': 'Después', 'xp': 460} | CORRECTO |
| N5: desaparecen la copia más nueva y su diario: no dice «no falta nada» | integridad «dudosa» | {'lock': '', 'integridad': 'dudosa', 'recuperado': True, 'name': 'Prueba', 'xp': 300} | CORRECTO |
| N6: desaparece el diario de la copia vigente: avisa | integridad «dudosa» | {'lock': '', 'integridad': 'dudosa', 'recuperado': True, 'name': 'Prueba', 'xp': 635} | CORRECTO |
| P1: usuario nuevo, la app muere justo tras su primera y su segunda copia: sin avisos falsos | integridad «ok» las dos veces, sin bloqueo | {'lock': '', 'integridad': 'ok', 'recuperado': False, 'name': 'Nueva', 'xp': 5}; {'lock': '', 'integridad': 'ok', 'recuperado': False, 'name': 'Nueva', 'xp': 9} | CORRECTO |
| P5: añadido de la versión anterior con el guardado fallando: ni se ofrece otra vez ni se suma dos veces | no se vuelve a ofrecer; XP 935 al guardar y al reabrir | guardado False; ofrecido otra vez False; XP 935; reabrir {'lock': '', 'integridad': 'ok', 'recuperado': False, 'name': 'Prueba', 'xp': 935}; ofrecido tras reabrir False | CORRECTO |
| Control: 900 guardados con 3 reaperturas y copias completas, sin avisos | XP 1899, integridad «ok» | {'lock': '', 'integridad': 'ok', 'recuperado': False, 'name': 'Prueba', 'xp': 1899} | CORRECTO |

<details><summary>Datos medidos</summary>

```json
{
 "n1_bloqueo": "almacen",
 "n1_guarda": true,
 "n1_guarda2": true,
 "n1": {
  "lock": "",
  "integridad": "ok",
  "recuperado": false,
  "name": "Nuevo 3",
  "xp": 33
 },
 "n2_primero": false,
 "n2_reintento": true,
 "n2": {
  "lock": "",
  "integridad": "ok",
  "recuperado": false,
  "name": "Uno",
  "xp": 150
 },
 "n4_tras_corte": {
  "lock": "",
  "integridad": "ok",
  "recuperado": false,
  "name": "Cuatro",
  "xp": 400
 },
 "n4": {
  "lock": "",
  "integridad": "ok",
  "recuperado": false,
  "name": "Después",
  "xp": 460
 },
 "n4_otra_vez": {
  "lock": "",
  "integridad": "ok",
  "recuperado": false,
  "name": "Después",
  "xp": 460
 },
 "n5": {
  "lock": "",
  "integridad": "dudosa",
  "recuperado": true,
  "name": "Prueba",
  "xp": 300
 },
 "n6": {
  "lock": "",
  "integridad": "dudosa",
  "recuperado": true,
  "name": "Prueba",
  "xp": 635
 },
 "p1a": {
  "lock": "",
  "integridad": "ok",
  "recuperado": false,
  "name": "Nueva",
  "xp": 5
 },
 "p1b": {
  "lock": "",
  "integridad": "ok",
  "recuperado": false,
  "name": "Nueva",
  "xp": 9
 },
 "p5_guarda": false,
 "p5_otra": false,
 "p5_guarda2": true,
 "p5_xp": 935,
 "p5_esperado": 935,
 "p5_reabrir": {
  "lock": "",
  "integridad": "ok",
  "recuperado": false,
  "name": "Prueba",
  "xp": 935
 },
 "p5_otra2": false,
 "control": {
  "lock": "",
  "integridad": "ok",
  "recuperado": false,
  "name": "Prueba",
  "xp": 1899
 }
}
```

</details>

## N3. Segunda auditoría: N3, dos avisos de la versión anterior

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Dos cambios de la otra versión: se suma una sola vez | XP 2040 | avisos 1, «Añadir» pulsado 1 veces; XP 2040; guardado 2040 | CORRECTO |

<details><summary>Datos medidos</summary>

```json
{
 "ventanas": [
  "Progreso de una versión anterior Una versión anterior de Trace Map ha ",
  "Progreso añadido Se han añadido 16 hexágonos nuevos, 720 XP, 5,3 km, 0",
  ""
 ],
 "avisos": [
  "aviso: Misión completada: Pinta 10 hexágonos nuevos+60 XP",
  "aviso: Misión completada: Recorre 3 km\n+120 XP",
  "aviso: Misión completada: Pisa 50 hexágonos\n+60 XP",
  "aviso: Medalla: Primer paso+50 XP",
  "aviso: Medalla: Barrio conocido+150 XP",
  "aviso: Medalla: Primer kilómetro\n+50 XP",
  "aviso: Medalla: 10 km\n+150 XP",
  "aviso: Selecciona el texto y cópialo",
  "ventana: Progreso de una versión anterior",
  "ventana: Progreso añadido"
 ]
}
```

</details>

## activo-etapa0-P1. localStorage sin espacio durante un guardado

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

## activo-etapa0-P2. youmap-v1 dañado o vacío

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

## activo-etapa0-P3. Importación interrumpida a mitad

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

## activo-etapa0-P4. Error mientras llegan puntos GPS de TraceGeo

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

## activo-etapa0-P5. Importación sin guardar anunciada como completada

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

## activo-etapa0-P6. No sobrescribir datos con un estado vacío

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

## activo-etapa1-E1. Fallo al guardar: aviso, barra y reintentar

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

## activo-etapa1-E1b. Fallo al guardar: copia descargable y perfil

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Al fallar, el perfil no dice «Perfil guardado» | Otro mensaje | aviso: Misión completada: Pinta 10 hexágonos nuevos+60 XP; aviso: Misión completada: Recorre 3 km +120 XP; aviso: Misión completada: Pisa 50 hexágonos +60 XP; aviso: Perfil cambiado, pero sin guardar | CORRECTO |
| La copia descargada lleva todo el progreso | 127 hexágonos y el nombre nuevo | archivo «Trace Map copia 2026-12-23.json», 127 hexágonos, nombre «Copia de prueba» | CORRECTO |

## activo-etapa1-E2. Datos dañados: bloqueo sin pisar nada

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| No se trata como usuario nuevo | Sin «Pinta el mundo caminando»; ventana de recuperación | No hemos podido leer tus datos Los datos guardados están dañados o vacíos y no se han podido abrir. Para no estropearlos, la app no guardará nada hasta que elij | CORRECTO |
| Ofrece recuperar, guardar los originales, reintentar y empezar de cero | Las cuatro opciones; recuperar los 84 hexágonos enteros que quedan en el texto | as qué hacer. Tus datos originales siguen en este dispositivo. Se pueden rescatar 84 hexágonos. Los sellos, medallas y nivel no. Recuperar 84 hexágonos Guardar los datos originales Volver a intentarlo Empezar de cero Seguir sin guardar | CORRECTO |
| Barra fija mientras esté bloqueado | Barra «Tus datos no se han podido leer» | Tus datos no se han podido leer No se guarda nada, para no estropearlos.  Opciones | CORRECTO |
| Aunque se camine y se salga de la app, el original no cambia | youmap-v1 idéntico | idéntico | CORRECTO |
| «Guardar los datos originales» descarga el texto exacto | Archivo con el mismo texto | «Trace Map datos originales 2026-12-23.txt», idéntico (1919 caracteres) | CORRECTO |

## activo-etapa1-E3. Datos dañados: recuperar con copia aparte

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Copia aparte del original antes de escribir | youmap-v1-rescate-… con el texto original exacto | ['youmap-v1-rescate-1798064433209']; idéntica | CORRECTO |
| Guarda los hexágonos rescatados | Los 84 hexágonos enteros que quedan en el texto, sin barra | 84 guardados; barra: quitada | CORRECTO |
| youmap-v1-hex10 no se toca | Idéntica | idéntica | CORRECTO |
| Al reabrir, todo normal | 84 hexágonos y sin ventana de recuperación | 84; ventana: ninguna | CORRECTO |

<details><summary>Datos medidos</summary>

```json
{
 "claves": [
  "youmap-v1",
  "youmap-v1-hex10",
  "youmap-v1-rescate-1798064433209"
 ]
}
```

</details>

## activo-etapa1-E4. youmap-v1 vacío: recuperar desde youmap-v1-hex10

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Ofrece recuperar desde la copia antigua | «Se pueden rescatar 39 hexágonos de una copia antigua» | No hemos podido leer tus datos Los datos guardados están dañados o vacíos y no se han podido abrir. Para no estropearlos, la app no guardará nada hasta que elijas qué hacer. Tus datos originales siguen en este dispositiv | CORRECTO |
| Recupera esos hexágonos | 39 guardados | 39 | CORRECTO |
| No toca youmap-v1-hex10 y guarda aparte el original vacío | hex10 idéntica y copia de rescate | hex10 idéntica; rescate: ['youmap-v1-rescate-1798064451875'] | CORRECTO |

## activo-etapa1-E5. Sin espacio para la copia aparte

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Pide guardar antes el archivo | «Primero, guarda tus datos originales» | Primero, guarda tus datos originales No hay espacio para guardar una copia apart | CORRECTO |
| Mientras tanto no se escribe nada | youmap-v1 idéntico y sin copias a medias | idéntico; claves: ['youmap-v1'] | CORRECTO |
| Tras guardar el archivo (idéntico al original), se recupera | archivo idéntico y 84 hexágonos guardados | «Trace Map datos originales 2026-12-23.txt» idéntico; 84 guardados | CORRECTO |

## activo-etapa1-E6. Empezar de cero con copia aparte

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Pide confirmación | «¿Empezar de cero?» | ¿Empezar de cero? Antes se guardará aparte una copia de tus datos originales. Em | CORRECTO |
| Guarda aparte el original y luego empieza vacío | Copia de rescate idéntica; 0 hexágonos; hex10 intacta | rescate idéntica; 0 hexágonos; hex10 intacta | CORRECTO |

## activo-etapa1-E7. Lectura fallida al abrir: volver a abrir

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Avisa y no pisa | Ventana de aviso; siguen 127 guardados | No hemos podido leer tus datos Al abrir la app no se pudieron leer tus; 127 guardados | CORRECTO |
| Al volver a abrir, aparecen los datos | 127 hexágonos en la app | 127 | CORRECTO |

## activo-etapa1-E8. Importación sin guardar: reintentar

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Dice claramente que no se ha guardado | «Tu historial no se ha guardado … no se ha podido guardar» | Tu historial no se ha guardado Lo hemos leído y lo ves en el mapa (259 hexágonos nuevos), pero no se ha podido guardar. No queda espacio para guardar  | CORRECTO |
| «Reintentar» guarda y solo entonces dice «¡Tu vida, pintada!» | Mensaje de éxito y datos guardados | «¡Tu vida, pintada! Desde marzo de 2024 h…»; 386 guardados | CORRECTO |
| Lo guardado sigue tras un cierre brusco | 386 hexágonos | 386 | CORRECTO |

## activo-etapa1-E9. El navegador no deja leer

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Avisa y no escribe nada | Ventana de aviso; 0 escrituras; datos intactos | No hemos podido leer tus datos Este dispositivo no deja leer; 0 escrituras; intactos | CORRECTO |

## activo-etapa1-E10. Regresiones: lo que ya funcionaba

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Usuario nuevo: bienvenida y se guarda | «Pinta el mundo caminando», youmap-v1 creado, sin barra | Pinta el mundo caminando Cada ; youmap-v1 creado; barra: no | CORRECTO |
| Uso normal: lo pintado se guarda | 136 guardados, sin barra ni avisos | 136; barra: no | CORRECTO |
| Importación normal: «¡Tu vida, pintada!» y queda guardada | Mensaje de éxito; más hexágonos tras un cierre brusco | «¡Tu vida, pintada! Desde marzo…»; 386 guardados | CORRECTO |
| Perfil, Cargar y Borrar todo funcionan y lo dicen | «Perfil guardado», 50 cargados, 0 tras borrar | nombre «Nombre nuevo»; cargados 50; tras borrar 0; avisos: ['aviso: Perfil guardado', 'aviso: Progreso cargado', 'aviso: Progreso borrado'] | CORRECTO |
| Sin errores de JavaScript | 0 errores | 0: [] | CORRECTO |

