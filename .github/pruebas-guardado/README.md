# Banco de pruebas del guardado (etapa 0)

Estas pruebas reproducen los fallos que tiene hoy el guardado de Trace Map, **antes** de cambiar nada del código de la app.
No modifican `index.html`, `sw.js`, el plugin `TraceGeo` ni la forma de guardar.

La carpeta está dentro de `.github/`, así que no se copia ni a la web (`web.yml` excluye `.github`) ni a la app del iPhone (`app/copy-www.js` excluye `.github`).

## Cómo se ejecutan

```bash
pip install playwright
python -m playwright install chromium
python3 .github/pruebas-guardado/banco.py                          # todas
python3 .github/pruebas-guardado/banco.py P1 P5                    # solo algunas
python3 .github/pruebas-guardado/banco.py --informe RESULTADOS.md  # además escribe el informe
python3 .github/pruebas-guardado/banco.py --exigir-correcto        # etapa 1: termina con error si queda algún fallo
```

Cada prueba abre la app en un Chromium nuevo, vacío y sin internet, servida en local desde la carpeta del repositorio. No toca datos reales: el progreso de partida es inventado (127 hexágonos en Madrid) y el historial de Google también (20 días en Barcelona).

## Qué simula cada prueba

| Prueba | Situación | Cómo se simula sin tocar la app |
| --- | --- | --- |
| P1 | `localStorage` se queda sin espacio durante un guardado | Se hace que guardar `youmap-v1` lance `QuotaExceededError`, el mismo error que da el navegador |
| P2 | `youmap-v1` dañado o vacío | Se deja `youmap-v1` con un JSON cortado, o vacío con la copia antigua `youmap-v1-hex10` presente |
| P3 | Importación interrumpida a mitad | Un fallo interno simulado en el punto 600 de la importación (sustituyendo `h3.latLngToCell` solo en esa página) |
| P4 | Error mientras llegan puntos del GPS | Se imita el plugin `TraceGeo` con la misma regla que `TraceGeo.swift`: `drain()` entrega los puntos y los borra a la vez. Se provoca un error en un punto y, aparte, un cierre brusco 0,25 s después de recibirlos |
| P5 | Importación sin guardar anunciada como completada | Importación normal con `localStorage` sin espacio |
| P6 | Datos anteriores sobrescritos por un estado vacío | La primera lectura de `youmap-v1` al arrancar devuelve «nada», como si no se hubiera podido leer en ese momento |

El cierre brusco se hace matando la página (`Page.crash`), sin que la app reciba `pagehide` ni `visibilitychange`.

## Cómo leer el resultado

- **CORRECTO**: la app hace lo que debería.
- **FALLO REPRODUCIDO**: la app hace otra cosa. En la etapa 0 es lo esperado: demuestra el fallo.
- **ERROR DE PRUEBA**: la prueba no ha podido ejecutarse. No dice nada de la app.

Cuando se arregle el guardado (etapa 1 y siguientes), las mismas pruebas tendrán que pasar a **CORRECTO**.

Los resultados están en `RESULTADOS.md` (etapa 0, antes de corregir nada) y `RESULTADOS-ETAPA0-tras-etapa1.md` (las mismas pruebas, sin cambiar, después de la etapa 1).

## Pruebas de la etapa 1

`etapa1.py` comprueba que las correcciones de la etapa 1 (guardado seguro) funcionan y que lo que ya iba bien sigue igual. Usa la misma infraestructura que `banco.py`, que no se ha modificado:

```bash
python3 .github/pruebas-guardado/etapa1.py --informe RESULTADOS-ETAPA1.md
```

Termina con error si alguna comprobación falla. Los resultados están en `RESULTADOS-ETAPA1.md`.

## Lo que este banco no puede probar

Lo que depende del iPhone real queda pendiente y no se da por probado:

- El límite real de espacio de `localStorage` dentro de la app (WebKit de iOS).
- El plugin `TraceGeo.swift` de verdad (aquí se imita su regla en el navegador).
- Que iOS cierre la app a la fuerza durante un guardado o justo después de recibir puntos.
- Que iOS vacíe `localStorage` por falta de espacio.
- Importar un historial real grande sin que la app se cierre.
- Actualizar desde TestFlight, reiniciar el iPhone y restaurar una copia de iCloud en otro iPhone.

## Pruebas de la etapa 2

`etapa2.py` prueba el almacén nuevo (copias A/B, diario, migración desde `youmap-v1`) con IndexedDB y con una imitación del plugin de archivos del iPhone. Después vuelve a pasar, sin cambiarlas, las pruebas de las etapas 0 y 1 en «modo antiguo» (sin IndexedDB), que es el camino que sigue usando la app antes de migrar o donde no hay almacén nuevo.

```bash
python3 .github/pruebas-guardado/etapa2.py --informe RESULTADOS-ETAPA2.md
```

Si se ejecutan `banco.py` o `etapa1.py` solos, con IndexedDB disponible, la app migra al almacén nuevo al abrir. Algunas de sus comprobaciones miden `youmap-v1`, que después de migrar ya no cambia, así que dan otro resultado: no es que hayan dejado de funcionar. Las mismas situaciones se prueban contra el almacén nuevo en `etapa2.py`. La explicación del almacén y la migración campo por campo están en `../almacen/ALMACENAMIENTO.md`.

## Fase de correcciones

`correcciones.py` repite los experimentos X1–X7 de la auditoría y prueba cada corrección (H1–H17 y los casos N1–N6 y P1–P5 de la segunda auditoría). Corta la app en puntos exactos del guardado (`TMStore._gancho`) y no a tiempos fijos. Corta los diarios byte a byte con ñ, tildes y emoji. Y abre en el mismo navegador la versión publicada (`main`, servida en `/old/`) junto a esta.

Después pasa las pruebas de las etapas 0 y 1 **sin cambiarlas**, pero midiendo el almacén activo (H13). Las clases `Activo0` y `Activo1` leen «lo guardado» con `TMStore.leerGuardado()` cuando el almacén nuevo está activo, y «sin espacio» llena también IndexedDB. De la etapa 0 quedan 4 comprobaciones que no se pueden cumplir sin la etapa 3 o que la etapa 1 ya resolvió de otra forma, con un aviso:
- P1: sin espacio y la app se cierra de golpe.
- P4 (dos comprobaciones): el GPS de TraceGeo, que es la etapa 3.
- P5: sin espacio durante la importación.

```
python3 .github/pruebas-guardado/correcciones.py --informe RESULTADOS-CORRECCIONES.md
```

Las pruebas «iPhone (imitación)» no son un iPhone. El código Swift se prueba aparte, en un Mac de GitHub: `.github/almacen/pruebas-swift/main.swift` (workflow «Almacén (código Swift probado en macOS)»).

## Etapa 3: GPS nativo

`python3 .github/pruebas-guardado/gps.py [E1 E2 E3 E4]` imita el plugin nuevo (entrega sin borrar y confirmación). Con `--antes` y el `index.html` anterior se ve que detecta el problema. No es un iPhone ni ejecuta el código Swift.
