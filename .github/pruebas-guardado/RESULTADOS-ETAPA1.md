# Resultados de las pruebas de la etapa 1

Ejecutado el 23/12/2026 17:01 sobre `1b7b1ab`, en Chromium (Playwright), app en local y sin internet.

Resumen: 34 correctas, 0 fallan, 0 errores de prueba.

## E1. Fallo al guardar: aviso, barra y reintentar

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Antes del fallo no hay barra | Sin barra | sin barra | CORRECTO |
| El fallo abre un aviso claro | «No se ha podido guardar tu progreso» con Reintentar y Guardar una copia | No se ha podido guardar tu progreso No queda espacio para guardar en este dispositivo. Lo que has hecho desde el último guardado está solo e | CORRECTO |
| Tras cerrar el aviso queda una barra fija | Barra con Reintentar y Copia | No se ha podido guardar Lo último que has hecho está solo en la app abierta.  Reintentar Copia | CORRECTO |
| «Reintentar» guarda cuando vuelve el espacio | 136 hexágonos guardados, barra quitada y aviso «Progreso guardado» | 136 guardados; barra: quitada; avisos: ['aviso: Progreso guardado'] | CORRECTO |

## E1b. Fallo al guardar: copia descargable y perfil

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Al fallar, el perfil no dice «Perfil guardado» | Otro mensaje | aviso: Misión completada: Pinta 10 hexágonos nuevos+60 XP; aviso: Misión completada: Recorre 3 km +120 XP; aviso: Misión completada: Pisa 50 hexágonos +60 XP; aviso: Perfil cambiado, pero sin guardar | CORRECTO |
| La copia descargada lleva todo el progreso | 127 hexágonos y el nombre nuevo | archivo «Trace Map copia 2026-12-23.json», 127 hexágonos, nombre «Copia de prueba» | CORRECTO |

## E2. Datos dañados: bloqueo sin pisar nada

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| No se trata como usuario nuevo | Sin «Pinta el mundo caminando»; ventana de recuperación | No hemos podido leer tus datos Los datos guardados están dañados o vacíos y no se han podido abrir. Para no estropearlos, la app no guardará nada hasta que elij | CORRECTO |
| Ofrece recuperar, guardar los originales, reintentar y empezar de cero | Las cuatro opciones; recuperar los 84 hexágonos enteros que quedan en el texto | as qué hacer. Tus datos originales siguen en este dispositivo. Se pueden rescatar 84 hexágonos. Los sellos, medallas y nivel no. Recuperar 84 hexágonos Guardar los datos originales Volver a intentarlo Empezar de cero Seguir sin guardar | CORRECTO |
| Barra fija mientras esté bloqueado | Barra «Tus datos no se han podido leer» | Tus datos no se han podido leer No se guarda nada, para no estropearlos.  Opciones | CORRECTO |
| Aunque se camine y se salga de la app, el original no cambia | youmap-v1 idéntico | idéntico | CORRECTO |
| «Guardar los datos originales» descarga el texto exacto | Archivo con el mismo texto | «Trace Map datos originales 2026-12-23.txt», idéntico (1919 caracteres) | CORRECTO |

## E3. Datos dañados: recuperar con copia aparte

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Copia aparte del original antes de escribir | youmap-v1-rescate-… con el texto original exacto | ['youmap-v1-rescate-1798041552877']; idéntica | CORRECTO |
| Guarda los hexágonos rescatados | Los 84 hexágonos enteros que quedan en el texto, sin barra | 84 guardados; barra: quitada | CORRECTO |
| youmap-v1-hex10 no se toca | Idéntica | idéntica | CORRECTO |
| Al reabrir, todo normal | 84 hexágonos y sin ventana de recuperación | 84; ventana: ninguna | CORRECTO |

## E4. youmap-v1 vacío: recuperar desde youmap-v1-hex10

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Ofrece recuperar desde la copia antigua | «Se pueden rescatar 39 hexágonos de una copia antigua» | No hemos podido leer tus datos Los datos guardados están dañados o vacíos y no se han podido abrir. Para no estropearlos, la app no guardará nada hasta que elijas qué hacer. Tus datos originales siguen en este dispositiv | CORRECTO |
| Recupera esos hexágonos | 39 guardados | 39 | CORRECTO |
| No toca youmap-v1-hex10 y guarda aparte el original vacío | hex10 idéntica y copia de rescate | hex10 idéntica; rescate: ['youmap-v1-rescate-1798041571641'] | CORRECTO |

## E5. Sin espacio para la copia aparte

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Pide guardar antes el archivo | «Primero, guarda tus datos originales» | Primero, guarda tus datos originales No hay espacio para guardar una copia apart | CORRECTO |
| Mientras tanto no se escribe nada | youmap-v1 idéntico y sin copias a medias | idéntico; claves: ['youmap-v1'] | CORRECTO |
| Tras guardar el archivo (idéntico al original), se recupera | archivo idéntico y 84 hexágonos guardados | «Trace Map datos originales 2026-12-23.txt» idéntico; 84 guardados | CORRECTO |

## E6. Empezar de cero con copia aparte

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Pide confirmación | «¿Empezar de cero?» | ¿Empezar de cero? Antes se guardará aparte una copia de tus datos originales. Em | CORRECTO |
| Guarda aparte el original y luego empieza vacío | Copia de rescate idéntica; 0 hexágonos; hex10 intacta | rescate idéntica; 0 hexágonos; hex10 intacta | CORRECTO |

## E7. Lectura fallida al abrir: volver a abrir

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Avisa y no pisa | Ventana de aviso; siguen 127 guardados | No hemos podido leer tus datos Al abrir la app no se pudieron leer tus; 127 guardados | CORRECTO |
| Al volver a abrir, aparecen los datos | 127 hexágonos en la app | 127 | CORRECTO |

## E8. Importación sin guardar: reintentar

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Dice claramente que no se ha guardado | «Tu historial no se ha guardado … no se ha podido guardar» | Tu historial no se ha guardado Lo hemos leído y lo ves en el mapa (259 hexágonos nuevos), pero no se ha podido guardar. No queda espacio para guardar  | CORRECTO |
| «Reintentar» guarda y solo entonces dice «¡Tu vida, pintada!» | Mensaje de éxito y datos guardados | «¡Tu vida, pintada! Desde marzo de 2024 h…»; 386 guardados | CORRECTO |
| Lo guardado sigue tras un cierre brusco | 386 hexágonos | 386 | CORRECTO |

## E9. El navegador no deja leer

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Avisa y no escribe nada | Ventana de aviso; 0 escrituras; datos intactos | No hemos podido leer tus datos Este dispositivo no deja leer; 0 escrituras; intactos | CORRECTO |

## E10. Regresiones: lo que ya funcionaba

| Comprobación | Esperado | Obtenido | Estado |
| --- | --- | --- | --- |
| Usuario nuevo: bienvenida y se guarda | «Pinta el mundo caminando», youmap-v1 creado, sin barra | Pinta el mundo caminando Cada ; youmap-v1 creado; barra: no | CORRECTO |
| Uso normal: lo pintado se guarda | 136 guardados, sin barra ni avisos | 136; barra: no | CORRECTO |
| Importación normal: «¡Tu vida, pintada!» y queda guardada | Mensaje de éxito; más hexágonos tras un cierre brusco | «¡Tu vida, pintada! Desde marzo…»; 386 guardados | CORRECTO |
| Perfil, Cargar y Borrar todo funcionan y lo dicen | «Perfil guardado», 50 cargados, 0 tras borrar | nombre «Nombre nuevo»; cargados 50; tras borrar 0; avisos: ['aviso: Perfil guardado', 'aviso: Progreso cargado', 'aviso: Progreso borrado'] | CORRECTO |
| Sin errores de JavaScript | 0 errores | 0: [] | CORRECTO |

