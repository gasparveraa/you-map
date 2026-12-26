# Almacén seguro de Trace Map (etapa 2 y correcciones)

Este documento está en `.github/`, así que no se publica en la web ni entra en la app.

## 1. Arquitectura

| Dónde | Motor | Archivos o registros |
| --- | --- | --- |
| iPhone (app) | Plugin nativo `TraceStore` (`app/ios/App/App/TraceStore.swift`) | `Application Support/TraceMap/copia-A.tm`, `copia-B.tm`, `diario-A.tm`, `diario-B.tm`, `estado.tm`, `rescate-*.tm` |
| Web | IndexedDB, base `tracemap-almacen` | almacenes `copias` (A, B), `diario` ([ranura, número]), `meta` (estado), `rescate` |
| Sin ninguno de los dos | `localStorage` `youmap-v1`, igual que en la etapa 1 | — |

Toda la lógica está en `lib/almacen.js` y es la misma para los dos motores. El plugin del iPhone sabe hacer cinco cosas con archivos; solo una borra, y solo copias de rescate que el usuario pide borrar:

- `put`: escribe en un `.tmp`, fuerza la escritura al disco con `F_FULLFSYNC` (si no se puede, `fsync`), sustituye el archivo de golpe con `rename(2)` y fuerza también la carpeta. Queda el archivo anterior entero o el nuevo entero, nunca uno a medias.
- `append`: añade al final y fuerza la escritura al disco igual. Lo usa el diario.
- `get`: lee por trozos de 4 MB sin partir caracteres UTF-8. Si hay bytes inválidos (una línea cortada a mitad de un carácter), los cambia por U+FFFD en vez de fallar: esa línea no pasa la suma y se descarta, las demás se leen.
- `info`: lista los archivos con su tamaño.
- `remove`: borra solo archivos `rescate-*.tm`, y solo cuando el usuario lo pide en Ajustes.

Cada escritura pide a iOS tiempo en segundo plano (`beginBackgroundTask`), para que suspender la app justo al salir no corte el guardado.

### Copias A/B

- Cada copia lleva una cabecera con el formato (`fmt`), la generación (`gen`), las longitudes y una suma de comprobación del contenido.
- Una copia completa nueva se escribe siempre en la ranura que no es la vigente. Después se vuelve a leer y se comprueba: suma, longitudes y generación. Solo entonces pasa a ser la vigente. La vigente no se toca nunca durante ese proceso, así que siempre hay al menos una copia completa comprobada.

### Diario de cambios

- Un guardado normal solo apunta lo que ha cambiado: los campos que cambian (completos) y el valor final de cada hexágono tocado.
- Cada línea lleva su suma de comprobación y la generación de la copia a la que se aplica.
- La copia completa se rehace cada 400 entradas o 4 MB de diario, cuando cambian más de 20.000 hexágonos de golpe, o cuando se sustituye todo el progreso («Cargar», «Borrar todo», una recuperación).
- Antes de cada copia completa, el diario vigente apunta exactamente la diferencia con lo que se va a copiar, calculada en el mismo instante. Por eso la copia anterior más su diario llegan exactamente al mismo estado que la copia nueva.
- Si la copia nueva no se puede escribir pero el diario sí, los cambios ya están guardados. La copia completa queda pendiente y se reintenta.

### Al abrir

1. Se toma la copia válida más nueva y se le aplica su diario.
2. Si la más nueva está dañada, se usa la anterior más su diario, y luego el diario de la dañada, que parte de ese mismo estado. No se pierde nada de lo que se dio por guardado. Después se rehace la copia dañada, nunca la buena.
3. Se descartan las líneas del diario con la suma mal. Si una escritura del iPhone quedó cortada a medias, esa entrada nunca se dio por guardada.
4. Si las dos copias están dañadas, no se empieza vacío. La app ofrece usar la copia de antes del cambio (`youmap-v1`), rescatar los hexágonos que se puedan leer de lo dañado o guardar lo dañado en un archivo. Antes de escribir nada guarda aparte lo dañado (`rescate-*`); si no cabe, pide guardar antes el archivo.
5. Si la copia es de un formato más nuevo que el de esta versión, la app avisa y no escribe nada.

### Una sola pestaña escribe

En la web, si la app está abierta en otra pestaña, esta no guarda nada y lo dice. Usa Web Locks.

## 2. Migración desde `youmap-v1`, campo por campo

La migración **no transforma ningún campo**:

1. Copia el objeto de `youmap-v1` tal cual: todo menos `hex` va en un texto, y `hex` en otro.
2. Vuelve a leer la copia y la compara campo a campo, con dos referencias: el objeto leído y el texto original de `youmap-v1`.
3. Compara los recuentos de la tabla de abajo.

Si algo no coincide, no se activa el almacén nuevo y la app sigue con `youmap-v1`. Al ser una copia literal, se conserva cualquier campo, también los antiguos y los que no se conocen.

| Campo | Qué es | Tipo | Migración | Comprobación |
| --- | --- | --- | --- | --- |
| `v` | Versión del formato del estado (4) | número | Copiado tal cual | Campo a campo |
| `name` | Nombre del jugador | texto | Copiado tal cual | Campo a campo + recuento |
| `color` | Color de pintura | texto `#rrggbb` | Copiado tal cual | Campo a campo + recuento |
| `hex` | Hexágonos H3 (resolución 9) → número de visitas | objeto | Copiado tal cual, en su propio texto | Campo a campo + nº de hexágonos + suma de visitas |
| `hr` | Resolución de `hex` (9) | número | Copiado tal cual | Campo a campo |
| `mons` | Lugares sellados → fecha | objeto | Copiado tal cual | Campo a campo + recuento |
| `ci` | Países visitados (ISO) → fecha | objeto | Copiado tal cual | Campo a campo + recuento |
| `xp` | Experiencia | número | Copiado tal cual | Campo a campo + valor |
| `km` | Kilómetros | número | Copiado tal cual | Campo a campo + valor |
| `days` | Por día: `h` hexágonos nuevos, `km`, `ch` cofres, `rv` repaso de una zona muy visitada, `m` lugares, `v` visitas | objeto | Copiado tal cual | Campo a campo + recuento |
| `streak`, `best`, `last` | Racha actual, mejor racha, último día | número / texto | Copiado tal cual | Campo a campo + valor |
| `ach` | Medallas → fecha | objeto | Copiado tal cual | Campo a campo + recuento |
| `claimed` | Misiones cobradas por día | objeto de listas | Copiado tal cual | Campo a campo + nº de días y de misiones |
| `chests` | Cofres abiertos (hexágono → fecha) | objeto | Copiado tal cual | Campo a campo + recuento |
| `flights` | Vuelos | número | Copiado tal cual | Campo a campo + valor |
| `pos` | Última posición | lista | Copiado tal cual | Campo a campo |
| `seen` | Bienvenida ya vista | número | Copiado tal cual | Campo a campo |
| `friends` | Amigos (nombre, color, XP, países, lugares…) | objeto | Copiado tal cual | Campo a campo + recuento |
| `uid` | Identificador para los enlaces de amigo | texto | Copiado tal cual | Campo a campo + valor |
| `pf` | Perfil: emoji, foto (data URL), país de casa | objeto | Copiado tal cual | Campo a campo + nº de campos |
| `imp` | Huellas de historiales ya importados | objeto | Copiado tal cual | Campo a campo + recuento |
| `wish` | Deseos: países `c`, lugares `p`, regiones `r` | objeto | Copiado tal cual | Campo a campo + recuento |
| `man` | Marcados a mano: países `c`, regiones `r` | objeto | Copiado tal cual | Campo a campo + recuento |
| `ms`, `gm`, `skyk`, `ov` | Ajustes: vista mapa/satélite, modo del GPS, cielo, capa | texto | Copiado tal cual | Campo a campo + valor |
| `gps`, `gpsNo`, `air` | GPS activo, aviso de GPS denegado ya visto, último momento en avión | número | Copiado tal cual | Campo a campo |
| `lf`, `clean` | Estado de la pantalla (la app los pone a 0 al abrir) | número | Copiado tal cual | Campo a campo |
| `ctry`, `sky`, `cst`, `gpsOff` | Campos de versiones antiguas, que la app convierte o quita al abrir, igual que antes | varios | Copiado tal cual | Campo a campo |
| Cualquier otro | Desconocido o futuro | cualquiera | Copiado tal cual | Campo a campo |

Lo que pasa en `localStorage`:

- `youmap-v1`: es el origen. **No se borra ni se cambia**; después de migrar queda como «copia de antes del cambio».
- `youmap-v1-hex10`: no se toca. Lo sigue usando el rescate de la etapa 1.
- `youmap-v1-rescate-*`: copias de rescate de la etapa 1. No se tocan.
- `youmap-v1-almacen`: marca nueva y pequeña que dice que los datos ya viven en el almacén nuevo. Si el almacén desaparece, la app no vuelve a `youmap-v1` sin preguntar.

Los ajustes que la app cambia al abrir (`ov`, `lf`, `clean`, `skyk`, `gps`, y la conversión de `ctry`, `sky`, `cst` y `gpsOff`) los cambiaba igual antes de esta etapa. No los cambia la migración: la prueba M2 comprueba que la copia migrada es idéntica al original.

### Interrupciones

- La migración solo se da por terminada cuando el estado del almacén (`activo`) está escrito y comprobado. Si se corta antes, al volver a abrir se repite desde `youmap-v1`.
- Repetirla no duplica nada, porque copia el estado entero; no suma.
- Solo se repite si lo único que hay es la primera copia de una migración sin terminar (generación 1, marcada como migración, sin diario). Si hay algo más, se considera que el almacén ya era el bueno y no se vuelve a `youmap-v1`.

## Correcciones tras la auditoría (rama `fase1-almacenamiento-seguro-correcciones`)

- **Números de entrada únicos y sin saltos.** Cada entrada del diario lleva un número (`s`) mayor que cualquiera visto en cualquier sitio; un intento fallido no gasta número. Cada copia guarda en su cabecera el número de la última entrada que incluye (`hdr.s`). Al abrir se aplican, en orden, TODAS las entradas válidas de los dos diarios con número mayor que el de la copia. Si falta algún número entre medias, se ha perdido una entrada: la app avisa de que puede faltar algo.
- **Enlace entre copias.** Antes de cada copia completa, el diario vigente apunta una entrada con `f` = generación de la copia nueva. Si la copia nueva aparece vacía, desaparece o está dañada, se sabe que existió: se reconstruye desde la anterior y los diarios, y se avisa («se ha recuperado» si se puede demostrar que está completo; «puede faltar algo» si no).
- **Errores de lectura.** Si algo no se puede leer en ese momento (por ejemplo, el iPhone recién encendido y bloqueado), la app no arranca con lo que sí pudo leer: se bloquea con «Ahora mismo no se pueden leer tus datos», no guarda nada, no recoge puntos del GPS y vuelve a intentarlo al volver a la app. Un error de lectura nunca se trata como daño ni provoca reparaciones.
- **Base de datos que existe pero no abre.** Igual: bloqueo de lectura, nunca vuelta a `youmap-v1`.
- **Versiones antiguas.** La cabecera de las copias y las entradas llevan `lg`, la suma del contenido de `youmap-v1` ya incorporado. Si al abrir (o, en la web, en directo) `youmap-v1` ha cambiado, la app avisa con lo que trae de nuevo y deja añadirlo o guardarlo aparte. Antes de nada guarda una copia de rescate. Para no contar dos veces, se guarda una copia de referencia (`base-<suma>`) de lo ya incorporado y solo se suma la diferencia.
- **Diario acotado.** Tras cada copia completa el diario vigente se vacía; el contador de entradas sale del diario real al abrir. Cada diario tiene como mucho unas 400 entradas, salvo mientras la copia completa no se pueda hacer: entonces el diario sigue creciendo (los cambios no se pierden) hasta que se pueda.
- **Copia completa que falla.** Si el diario sí se escribe, el progreso está guardado; la copia completa se reintenta pasado 1 minuto, luego 2, 4… hasta 15. Si falla dos veces, una barra discreta lo dice y deja reintentar.
- **Copias de rescate.** Como mucho 5 (o 100 MB). Nunca se borran solas. Si no caben, la app pide guardar un archivo antes de seguir. En Ajustes, «Copias de rescate» las lista, las exporta y deja borrar una a una, con confirmación.
- **Reparaciones.** Antes de rehacer una copia dañada se guarda aparte lo que contenía (rescate automático `-auto`, que no cuenta para el límite, para que el límite nunca impida una reparación). La generación nueva y el número de partida de la copia son siempre mayores que cualquiera visto, también cuando el usuario recupera un almacén con las dos copias dañadas: así las entradas viejas que queden en los diarios nunca se aplican encima de lo nuevo.
- **Números repetidos.** Si una entrada llegó a escribirse pero la llamada dio error, el reintento lleva el mismo número; al leer se aplican las dos en el orden del archivo y gana la última, que contiene todo lo de la primera.
- **Cuándo se avisa de que «puede faltar algo».** Si falta algún número de entrada, si desaparecen la copia más nueva y también su diario, o si desaparece el diario de la copia vigente (en el iPhone se distingue «vacío» de «no está»). Una línea cortada al final y reescrita después con el mismo número no es una pérdida y no avisa. Cuando se avisa, se guarda aparte todo tal cual estaba y la siguiente copia completa deja un punto de partida limpio, para que el aviso no se repita.
- **Versión anterior con varias pestañas.** Solo se muestra un aviso a la vez y, al pulsar, se vuelve a mirar `youmap-v1` con lo ya incorporado en ese momento: si ya se añadió, no se suma otra vez.
- **Importación del historial.** Es todo o nada: mientras dura no se guarda nada ni se recoge el GPS (en la web, las posiciones se aplican al terminar), y si falla a mitad el progreso vuelve exactamente a como estaba.
- **Texto en el diario.** Las líneas nuevas se escriben solo con caracteres ASCII (ñ, tildes y emoji van escapados), así que un corte nunca parte un carácter.

Pruebas: `.github/pruebas-guardado/correcciones.py` (Chromium) y `.github/almacen/pruebas-swift/main.swift` (el código Swift en un Mac de GitHub). Ninguna de las dos es un iPhone.

## 3. GPS del iPhone (etapa 3)

Antes, `TraceGeo.drain()` entregaba los puntos y los borraba en el mismo momento: si la app se cerraba antes de guardar, se perdían. Ahora:

1. **`TraceGeoLista.swift`** guarda los puntos en `tracegeo-lista.txt`, al que solo se añade. `take(b, after, max)` los entrega sin borrarlos y `ack(b, n)` borra hasta el punto `n`.
2. **La web** aplica una tanda (400 como mucho), guarda y, solo si `guardar()` confirma, llama a `ack`. Si algo falla, reintenta a los 10 segundos.
3. **Nada cuenta dos veces:** el último punto usado va dentro del progreso (`S.gq`), en el mismo guardado que los hexágonos. Los puntos repetidos se saltan.
4. **Cada punto cuenta en su día:** racha, km, misiones y fecha de los lugares usan la hora del punto, no la de abrir la app.
5. **iPhone recién encendido y sin desbloquear:** el archivo no se puede leer; los puntos esperan en memoria y el archivo no se toca.
6. **Lista llena (60.000 puntos):** no se borra el principio; se quita uno de cada dos puntos en la mitad antigua.

Pruebas: `.github/pruebas-guardado/gps.py` (Chromium, con el plugin imitado) y `.github/almacen/pruebas-swift-gps/main.swift` (código Swift en un Mac).
**Pendiente:** el código Swift no se ha compilado ni ejecutado todavía, ni en un Mac ni en un iPhone. En el iPhone real hay que comprobar además: paseo con el móvil bloqueado, app cerrada por iOS, reinicio sin desbloquear, gasto de batería, y si en el modo «lugares» se avisa cuando ya estabas dentro del círculo (el código no llama a `requestState`, así que probablemente no).

## 4. Lo que necesita un iPhone real

Ver la sección D del informe de la etapa 2 y `RESULTADOS-ETAPA2.md`.
