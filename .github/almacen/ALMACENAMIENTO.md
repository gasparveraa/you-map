# Almacén seguro de Trace Map (etapa 2)

Este documento está en `.github/`, así que no se publica en la web ni entra en la app.

## 1. Arquitectura

| Dónde | Motor | Archivos o registros |
| --- | --- | --- |
| iPhone (app) | Plugin nativo `TraceStore` (`app/ios/App/App/TraceStore.swift`) | `Application Support/TraceMap/copia-A.tm`, `copia-B.tm`, `diario-A.tm`, `diario-B.tm`, `estado.tm`, `rescate-*.tm` |
| Web | IndexedDB, base `tracemap-almacen` | almacenes `copias` (A, B), `diario` ([ranura, número]), `meta` (estado), `rescate` |
| Sin ninguno de los dos | `localStorage` `youmap-v1`, igual que en la etapa 1 | — |

Toda la lógica está en `lib/almacen.js` y es la misma para los dos motores. El plugin del iPhone solo sabe hacer cuatro cosas con archivos, y ninguna borra nada:

- `put`: escribe en un `.tmp`, fuerza la escritura al disco y sustituye el archivo de golpe con `rename(2)`. Queda el archivo anterior entero o el nuevo entero, nunca uno a medias.
- `append`: añade al final y fuerza la escritura al disco. Lo usa el diario.
- `get`: lee por trozos de 4 MB sin partir caracteres UTF-8.
- `info`: lista los archivos con su tamaño.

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

## 3. GPS del iPhone (etapa 3, no implementada)

Hoy `TraceGeo.drain()` entrega los puntos y los borra en el mismo momento. No se ha cambiado: es la etapa 3. El almacén ya deja preparado lo necesario:

1. **Lo que hará falta en `TraceGeo.swift`:**
   - Cambiar `drain()` por `peek()`, que entrega los puntos con un número correlativo sin borrarlos.
   - Añadir `ack(hasta)`, que borra los puntos hasta ese número.
2. **En la web:** se aplican los puntos, se llama a `TMStore.guardar()` y solo si devuelve `true` (diario escrito y comprobado) se llama a `ack`. La promesa de `guardar()` ya se resuelve solo cuando lo guardado está en disco.
3. **No aplicar un punto dos veces:** el último número de punto aplicado se guardará como un campo más del estado (por ejemplo, `gpsSeq`), y viaja en el mismo diario. Si la app se cierra después de guardar y antes del `ack`, al volver a abrir se saltan los puntos con número menor o igual.
4. **Dependencias:**
   - La etapa 3 necesita esta etapa 2: un guardado que confirme de verdad.
   - El búfer de puntos (`tracegeo-points.json`) sigue siendo un archivo aparte de `TraceGeo`.
   - El único cambio de esta etapa en `TraceGeo.swift` es una línea que registra el plugin `TraceStore`.

## 4. Lo que necesita un iPhone real

Ver la sección D del informe de la etapa 2 y `RESULTADOS-ETAPA2.md`.
