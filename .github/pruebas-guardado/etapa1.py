#!/usr/bin/env python3
"""
Pruebas de la ETAPA 1 (guardado seguro). Comprueban que las correcciones funcionan y que lo que ya iba bien sigue igual.

Usa la misma infraestructura que banco.py (etapa 0), que no se modifica: navegador Chromium nuevo y sin internet por
prueba, datos inventados y la app servida en local tal cual está en el repositorio.

Uso (desde la raíz del repositorio):
    python3 .github/pruebas-guardado/etapa1.py                    # todas
    python3 .github/pruebas-guardado/etapa1.py E2 E8              # solo algunas
    python3 .github/pruebas-guardado/etapa1.py --informe RESULTADOS-ETAPA1.md --capturas DIR

Termina con código 1 si alguna comprobación falla y con 2 si alguna prueba no ha podido ejecutarse.
"""
import asyncio, json, os, sys, time, tempfile, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import banco as b
from banco import CLAVE

# Hace que guardar cualquier clave de rescate (youmap-v1-rescate-…) falle por falta de espacio
JS_SIN_ESPACIO_RESCATE = r"""
window.__setItemOriginal = window.__setItemOriginal || Storage.prototype.setItem;
const __prev = Storage.prototype.setItem;
Storage.prototype.setItem = function (k, v) {
  if (String(k).startsWith('youmap-v1-rescate')) throw new DOMException('Simulación: sin espacio', 'QuotaExceededError');
  return __prev.call(this, k, v);
};
"""
# El navegador no deja leer youmap-v1 (SecurityError) y se cuentan los intentos de escribirlo
# La primera lectura de youmap-v1 en esta pestaña devuelve «nada»; al volver a abrir la app ya lee bien (fallo pasajero)
JS_LECTURA_NULA_UNA_VEZ = r"""
(() => { const g = window.__getItemOriginal || Storage.prototype.getItem;
  Storage.prototype.getItem = function (k) {
    if (k === 'youmap-v1' && !sessionStorage.getItem('__yaFallo')) { sessionStorage.setItem('__yaFallo', '1'); return null; }
    return g.call(this, k); }; })();
"""
JS_SIN_LECTURA = r"""
window.__escriturasClave = 0;
const __g = Storage.prototype.getItem, __s = Storage.prototype.setItem;
Storage.prototype.getItem = function (k) { if (k === 'youmap-v1') throw new DOMException('Simulación: no se puede leer', 'SecurityError'); return __g.call(this, k); };
Storage.prototype.setItem = function (k, v) { if (k === 'youmap-v1') window.__escriturasClave++; return __s.call(this, k, v); };
"""

import re
def rescatables(texto):
    return len(set(re.findall(r'"(8[0-9a-f]{14})"\s*:\s*\d+', texto)))

def C(nombre, esperado, obtenido, ok):
    return {'comprobacion': nombre, 'esperado': esperado, 'obtenido': obtenido, 'estado': 'CORRECTO' if ok else 'FALLA'}

class B1(b.Banco):
    async def contexto(self, *, extra=(), **kw):
        ctx, pg = await super().contexto(**kw)
        for js in extra: await ctx.add_init_script(js)
        return ctx, pg

    async def raw(self, pg, clave=CLAVE):
        return await pg.evaluate("k => (window.__getItemOriginal || Storage.prototype.getItem).call(localStorage, k)", clave)

    async def claves(self, pg):
        return await pg.evaluate("() => Object.keys(localStorage).sort()")

    async def barra(self, pg):
        return await pg.evaluate("(document.querySelector('#savebar') || {}).innerText || ''")

    async def ventana(self, pg):
        return await pg.evaluate("document.querySelector('#modal.open') ? document.querySelector('#mbox').innerText.replace(/\\s+/g,' ').trim() : ''")

    async def boton(self, pg, texto):
        # Si delante hay otra ventana en cola (p. ej. «Sin tu ubicación», porque el navegador de pruebas no tiene GPS), se cierra primero
        sel = f'#modal.open #mbox button:text-is("{texto}")'
        for _ in range(6):
            if await pg.locator(sel).count(): break
            if not await pg.is_visible('#modal.open'): await pg.wait_for_timeout(400); continue
            await pg.click('#mbox [data-m]:last-child'); await pg.wait_for_timeout(400)
        await pg.click(sel); await pg.wait_for_timeout(500)

    async def ventana_con(self, pg, texto):
        # cierra ventanas ajenas en cola (como «Sin tu ubicación») hasta ver la que contiene `texto`
        for _ in range(6):
            v = await self.ventana(pg)
            if texto in v or not v: return v
            await pg.click('#mbox [data-m]:last-child'); await pg.wait_for_timeout(400)
        return await self.ventana(pg)

    async def descarga(self, pg, accion):
        async with pg.expect_download(timeout=10000) as d:
            await accion()
        dl = await d.value
        ruta = os.path.join(self.tmp, f'dl-{time.time_ns()}'); await dl.save_as(ruta)
        return dl.suggested_filename, open(ruta, encoding='utf-8').read()

    async def foto(self, pg, nombre):
        if self.capturas: await pg.screenshot(path=os.path.join(self.capturas, nombre))

    async def toasts(self, pg):
        return [a for a in await pg.evaluate("window.__avisos || []") if a.startswith('aviso:')]

    async def hex_guardados(self, pg):
        r = await self.raw(pg)
        try: return len(json.loads(r).get('hex', {}))
        except Exception: return None

# ---------------------------------------------------------------------------------------------------------------
async def e1_fallo_guardado(B):
    """Sin espacio: aviso + barra; al volver el espacio, «Reintentar» guarda; «Copia» descarga el estado completo."""
    ctx, pg = await B.contexto(tg=True, sin_espacio=True, datos={CLAVE: B.semilla})
    await B.abrir(pg); await pg.wait_for_timeout(1500)
    barra0 = await B.barra(pg)
    await pg.evaluate("window.__llena = true")
    await pg.evaluate("p => window.__tgEnviar(p)", b.puntos_paseo()); await pg.wait_for_timeout(2500)
    vent = await B.ventana(pg); await B.foto(pg, 'e1-aviso.png')
    await B.cerrar_ventanas(pg)
    barra1 = await B.barra(pg); await B.foto(pg, 'e1-barra.png')
    mem = await B.en_memoria(pg)
    # «Copia» (descarga) — se hace en un contexto sin plugin nativo, ver e1b
    await pg.evaluate("window.__llena = false")
    await pg.click('#savebar [data-sv=retry]'); await pg.wait_for_timeout(600)
    barra2 = await B.barra(pg); guard = await B.hex_guardados(pg); ts = await B.toasts(pg)
    await ctx.close()
    return [
        C('Antes del fallo no hay barra', 'Sin barra', barra0 or 'sin barra', not barra0),
        C('El fallo abre un aviso claro', '«No se ha podido guardar tu progreso» con Reintentar y Guardar una copia', vent[:140],
          'No se ha podido guardar tu progreso' in vent and 'Reintentar' in vent and 'Guardar una copia' in vent),
        C('Tras cerrar el aviso queda una barra fija', 'Barra con Reintentar y Copia', barra1.replace('\n', ' '), 'No se ha podido guardar' in barra1 and 'Reintentar' in barra1),
        C('«Reintentar» guarda cuando vuelve el espacio', f"{mem['hexagonos']} hexágonos guardados, barra quitada y aviso «Progreso guardado»",
          f"{guard} guardados; barra: {barra2 or 'quitada'}; avisos: {ts[-1:] or 'ninguno'}", guard == mem['hexagonos'] and not barra2 and any('Progreso guardado' in t for t in ts)),
    ], {'en_memoria': mem}

async def e1b_copia(B):
    """«Guardar una copia» cuando no se puede guardar: descarga un archivo con todo el progreso que se puede volver a cargar."""
    ctx, pg = await B.contexto(sin_espacio=True, datos={CLAVE: B.semilla})
    await B.abrir(pg)
    await pg.evaluate("window.__llena = true")
    await B.pestana(pg, 'me')
    await pg.evaluate("document.querySelector('[data-a=edit]').click()"); await pg.wait_for_timeout(700)
    await pg.fill('#enm', 'Copia de prueba'); await pg.click('#esave'); await pg.wait_for_timeout(700)
    ts = await B.toasts(pg)
    nombre, txt = await B.descarga(pg, lambda: B.boton(pg, 'Guardar una copia'))
    await B.cerrar_ventanas(pg)
    try: o = json.loads(txt)
    except Exception: o = {}
    await ctx.close()
    return [
        C('Al fallar, el perfil no dice «Perfil guardado»', 'Otro mensaje', '; '.join(ts) or 'ningún aviso', not any('Perfil guardado' in t for t in ts) and any('sin guardar' in t for t in ts)),
        C('La copia descargada lleva todo el progreso', f'{B.n_semilla} hexágonos y el nombre nuevo', f"archivo «{nombre}», {len(o.get('hex', {}))} hexágonos, nombre «{o.get('name')}»",
          len(o.get('hex', {})) == B.n_semilla and o.get('name') == 'Copia de prueba'),
    ], {}

async def e2_danado_bloqueado(B):
    """Datos dañados: sin bienvenida de usuario nuevo, barra de bloqueo, nada se escribe aunque se camine, y se pueden descargar."""
    cortado = B.semilla[: int(len(B.semilla) * 0.6)]; n = rescatables(cortado)
    ctx, pg = await B.contexto(tg=True, datos={CLAVE: cortado})
    await B.abrir(pg, cerrar_ventanas=False); await pg.wait_for_timeout(800)
    vent = await B.ventana(pg); av = await pg.evaluate("window.__avisos"); await B.foto(pg, 'e2-recuperar.png')
    await B.cerrar_ventanas(pg)
    barra = await B.barra(pg); await B.foto(pg, 'e2-barra.png')
    await pg.evaluate("p => window.__tgEnviar(p)", b.puntos_paseo()); await pg.wait_for_timeout(2500)
    await B.salir_de_la_app(pg); await pg.wait_for_timeout(300)
    intacto = await B.raw(pg) == cortado
    await ctx.close()
    ctx, pg = await B.contexto(datos={CLAVE: cortado})
    await B.abrir(pg, cerrar_ventanas=False)
    nombre, txt = await B.descarga(pg, lambda: B.boton(pg, 'Guardar los datos originales'))
    await ctx.close()
    return [
        C('No se trata como usuario nuevo', 'Sin «Pinta el mundo caminando»; ventana de recuperación', vent[:160],
          not any('Pinta el mundo' in a for a in av) and 'No hemos podido leer tus datos' in vent),
        C('Ofrece recuperar, guardar los originales, reintentar y empezar de cero', f'Las cuatro opciones; recuperar los {n} hexágonos enteros que quedan en el texto', vent[160:420],
          all(x in vent for x in [f'Recuperar {n} hexágonos', 'Guardar los datos originales', 'Volver a intentarlo', 'Empezar de cero'])),
        C('Barra fija mientras esté bloqueado', 'Barra «Tus datos no se han podido leer»', barra.replace('\n', ' '), 'no se han podido leer' in barra),
        C('Aunque se camine y se salga de la app, el original no cambia', 'youmap-v1 idéntico', 'idéntico' if intacto else 'ha cambiado', intacto),
        C('«Guardar los datos originales» descarga el texto exacto', 'Archivo con el mismo texto', f"«{nombre}», {'idéntico' if txt == cortado else 'distinto'} ({len(txt)} caracteres)", txt == cortado),
    ], {}

async def e3_recuperar(B):
    """Datos dañados → «Recuperar 127 hexágonos»: primero copia aparte del original (comprobada), luego guarda lo rescatado."""
    cortado = B.semilla[: int(len(B.semilla) * 0.6)]; n = rescatables(cortado); hex10 = json.dumps(B.hex10)
    ctx, pg = await B.contexto(datos={CLAVE: cortado, CLAVE + '-hex10': hex10})
    await B.abrir(pg, cerrar_ventanas=False)
    await B.boton(pg, f'Recuperar {n} hexágonos'); await B.boton(pg, 'Recuperar'); await pg.wait_for_timeout(800)
    claves = await B.claves(pg); resc = [k for k in claves if k.startswith(CLAVE + '-rescate-')]
    copia = await B.raw(pg, resc[0]) if resc else None
    guard = await B.hex_guardados(pg); barra = await B.barra(pg)
    h10 = await B.raw(pg, CLAVE + '-hex10')
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2)
    tras = await B.hex_guardados(pg2); vent2 = await B.ventana(pg2)
    await ctx.close()
    return [
        C('Copia aparte del original antes de escribir', 'youmap-v1-rescate-… con el texto original exacto', f"{resc or 'ninguna'}; {'idéntica' if copia == cortado else 'distinta'}", copia == cortado),
        C('Guarda los hexágonos rescatados', f'Los {n} hexágonos enteros que quedan en el texto, sin barra', f'{guard} guardados; barra: {barra or "quitada"}', guard == n and not barra),
        C('youmap-v1-hex10 no se toca', 'Idéntica', 'idéntica' if h10 == hex10 else 'cambiada', h10 == hex10),
        C('Al reabrir, todo normal', f'{n} hexágonos y sin ventana de recuperación', f'{tras}; ventana: {vent2[:60] or "ninguna"}', tras == n and 'No hemos podido leer' not in vent2),
    ], {'claves': claves}

async def e4_vacio_hex10(B):
    """youmap-v1 vacío con la copia antigua youmap-v1-hex10: se ofrece y se recupera desde la copia, sin tocarla."""
    hex10 = json.dumps(B.hex10)
    ctx, pg = await B.contexto(datos={CLAVE: '', CLAVE + '-hex10': hex10})
    await B.abrir(pg, cerrar_ventanas=False)
    padres = await pg.evaluate("cs => new Set(cs.map(c => h3.cellToParent(c, 9))).size", list(B.hex10))
    vent = await B.ventana(pg)
    await B.boton(pg, f'Recuperar {padres} hexágonos'); await B.boton(pg, 'Recuperar'); await pg.wait_for_timeout(800)
    guard = await B.hex_guardados(pg); h10 = await B.raw(pg, CLAVE + '-hex10')
    resc = [k for k in await B.claves(pg) if k.startswith(CLAVE + '-rescate-')]
    await ctx.close()
    return [
        C('Ofrece recuperar desde la copia antigua', f'«Se pueden rescatar {padres} hexágonos de una copia antigua»', vent[:220], f'{padres} hexágonos de una copia antigua' in vent),
        C('Recupera esos hexágonos', f'{padres} guardados', f'{guard}', guard == padres),
        C('No toca youmap-v1-hex10 y guarda aparte el original vacío', 'hex10 idéntica y copia de rescate', f"hex10 {'idéntica' if h10 == hex10 else 'cambiada'}; rescate: {resc}", h10 == hex10 and len(resc) == 1),
    ], {}

async def e5_sin_espacio_para_rescate(B):
    """Si no cabe la copia aparte, no se escribe nada hasta guardar antes el archivo con los datos originales."""
    cortado = B.semilla[: int(len(B.semilla) * 0.6)]; n = rescatables(cortado)
    ctx, pg = await B.contexto(datos={CLAVE: cortado}, extra=[JS_SIN_ESPACIO_RESCATE])
    await B.abrir(pg, cerrar_ventanas=False)
    await B.boton(pg, f'Recuperar {n} hexágonos'); await B.boton(pg, 'Recuperar')
    vent = await B.ventana(pg); antes = await B.raw(pg) == cortado
    claves = await B.claves(pg)
    nombre, txt = await B.descarga(pg, lambda: B.boton(pg, 'Guardar los datos originales')); await pg.wait_for_timeout(800)
    guard = await B.hex_guardados(pg)
    await ctx.close()
    return [
        C('Pide guardar antes el archivo', '«Primero, guarda tus datos originales»', vent[:80], 'Primero, guarda tus datos originales' in vent),
        C('Mientras tanto no se escribe nada', 'youmap-v1 idéntico y sin copias a medias', f"{'idéntico' if antes else 'cambiado'}; claves: {claves}", antes and claves == [CLAVE]),
        C('Tras guardar el archivo (idéntico al original), se recupera', f'archivo idéntico y {n} hexágonos guardados', f"«{nombre}» {'idéntico' if txt == cortado else 'distinto'}; {guard} guardados", txt == cortado and guard == n),
    ], {}

async def e6_empezar_de_cero(B):
    cortado = B.semilla[: int(len(B.semilla) * 0.6)]; n = rescatables(cortado); hex10 = json.dumps(B.hex10)
    ctx, pg = await B.contexto(datos={CLAVE: cortado, CLAVE + '-hex10': hex10})
    await B.abrir(pg, cerrar_ventanas=False)
    await B.boton(pg, 'Empezar de cero'); vent = await B.ventana_con(pg, '¿Empezar de cero?'); await B.boton(pg, 'Empezar de cero'); await pg.wait_for_timeout(800)
    resc = [k for k in await B.claves(pg) if k.startswith(CLAVE + '-rescate-')]
    copia = await B.raw(pg, resc[0]) if resc else None
    guard = await B.hex_guardados(pg); h10 = await B.raw(pg, CLAVE + '-hex10')
    await ctx.close()
    return [
        C('Pide confirmación', '«¿Empezar de cero?»', vent[:80], '¿Empezar de cero?' in vent),
        C('Guarda aparte el original y luego empieza vacío', 'Copia de rescate idéntica; 0 hexágonos; hex10 intacta',
          f"rescate {'idéntica' if copia == cortado else 'no'}; {guard} hexágonos; hex10 {'intacta' if h10 == hex10 else 'cambiada'}", copia == cortado and guard == 0 and h10 == hex10),
    ], {}

async def e7_lectura_nula_recargar(B):
    """La lectura falla al abrir (P6): no se pisa nada y «Volver a abrir la app» recupera los datos."""
    ctx, pg = await B.contexto(extra=[JS_LECTURA_NULA_UNA_VEZ], datos={CLAVE: B.semilla})
    await B.abrir(pg, cerrar_ventanas=False)
    vent = await B.ventana(pg); guard = await B.hex_guardados(pg)
    await B.boton(pg, 'Volver a abrir la app'); await pg.wait_for_timeout(6000); await B.cerrar_ventanas(pg)
    mem = await B.en_memoria(pg); vent2 = await B.ventana(pg)
    await ctx.close()
    return [
        C('Avisa y no pisa', f'Ventana de aviso; siguen {B.n_semilla} guardados', f'{vent[:70]}; {guard} guardados', 'No hemos podido leer' in vent and guard == B.n_semilla),
        C('Al volver a abrir, aparecen los datos', f'{B.n_semilla} hexágonos en la app', f"{mem['hexagonos']}", mem['hexagonos'] == B.n_semilla),
    ], {}

async def e8_importacion_reintentar(B, archivo):
    """Importación sin espacio: no se anuncia; al volver el espacio, «Reintentar» guarda y entonces sí se anuncia."""
    ctx, pg = await B.contexto(sin_espacio=True, datos={CLAVE: B.semilla})
    await B.abrir(pg); await pg.evaluate("window.__llena = true")
    msg = await importar_sin_cerrar(B, pg, archivo); await B.foto(pg, 'e8-sin-guardar.png')
    await pg.evaluate("window.__llena = false")
    await B.boton(pg, 'Reintentar'); msg2 = await B.ventana(pg)
    guard = await B.hex_guardados(pg)
    await B.cerrar_ventanas(pg)
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2); tras = await B.hex_guardados(pg2)
    await ctx.close()
    return [
        C('Dice claramente que no se ha guardado', '«Tu historial no se ha guardado … no se ha podido guardar»', msg[:150],
          'no se ha guardado' in msg and '¡Tu vida, pintada!' not in msg and 'No queda espacio' in msg),
        C('«Reintentar» guarda y solo entonces dice «¡Tu vida, pintada!»', 'Mensaje de éxito y datos guardados', f"«{msg2[:40]}…»; {guard} guardados",
          msg2.startswith('¡Tu vida, pintada!') and guard > B.n_semilla),
        C('Lo guardado sigue tras un cierre brusco', f'{guard} hexágonos', f'{tras}', tras == guard),
    ], {}

async def importar_sin_cerrar(B, pg, ruta):
    await B.pestana(pg, 'me')
    await pg.evaluate("document.querySelector('[data-a=life]').click()"); await pg.wait_for_timeout(600)
    async with pg.expect_file_chooser() as fc: await pg.click('#mbox [data-m]:first-child')
    await (await fc.value).set_files(ruta)
    await pg.wait_for_function("!document.querySelector('#busy') && document.querySelector('#modal.open')", timeout=120000)
    return await B.ventana(pg)

async def e9_sin_lectura(B):
    """El navegador no deja leer youmap-v1: se avisa y no se intenta escribirlo nunca."""
    ctx, pg = await B.contexto(extra=[JS_SIN_LECTURA], datos={CLAVE: B.semilla})
    await B.abrir(pg, cerrar_ventanas=False)
    vent = await B.ventana(pg); await B.cerrar_ventanas(pg)
    await B.salir_de_la_app(pg)
    n = await pg.evaluate("window.__escriturasClave"); intacto = await B.raw(pg) == B.semilla
    await ctx.close()
    return [C('Avisa y no escribe nada', 'Ventana de aviso; 0 escrituras; datos intactos', f'{vent[:60]}; {n} escrituras; {"intactos" if intacto else "cambiados"}',
              'No hemos podido leer' in vent and n == 0 and intacto)], {}

async def e10_regresiones(B, archivo):
    """Lo que ya iba bien sigue igual: usuario nuevo, uso normal, importación, perfil, Cargar y Borrar todo."""
    res = []
    # usuario nuevo
    ctx, pg = await B.contexto()
    await B.abrir(pg, cerrar_ventanas=False)
    vent = await B.ventana(pg); guard = await B.raw(pg); barra = await B.barra(pg)
    res.append(C('Usuario nuevo: bienvenida y se guarda', '«Pinta el mundo caminando», youmap-v1 creado, sin barra',
                 f"{vent[:30]}; youmap-v1 {'creado' if guard else 'no'}; barra: {barra or 'no'}", 'Pinta el mundo caminando' in vent and bool(guard) and not barra))
    await ctx.close()
    # uso normal con GPS y salida
    ctx, pg = await B.contexto(tg=True, datos={CLAVE: B.semilla})
    await B.abrir(pg); await pg.wait_for_timeout(1500)
    await pg.evaluate("p => window.__tgEnviar(p)", b.puntos_paseo()); await pg.wait_for_timeout(2500)
    await B.salir_de_la_app(pg); mem = await B.en_memoria(pg); g = await B.hex_guardados(pg); barra = await B.barra(pg)
    res.append(C('Uso normal: lo pintado se guarda', f"{mem['hexagonos']} guardados, sin barra ni avisos", f'{g}; barra: {barra or "no"}', g == mem['hexagonos'] and not barra))
    errores = list(pg.errores); await ctx.close()
    # importación normal
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla})
    await B.abrir(pg); msg = await importar_sin_cerrar(B, pg, archivo); await B.cerrar_ventanas(pg)
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2); tras = await B.hex_guardados(pg2)
    res.append(C('Importación normal: «¡Tu vida, pintada!» y queda guardada', 'Mensaje de éxito; más hexágonos tras un cierre brusco', f'«{msg[:30]}…»; {tras} guardados', msg.startswith('¡Tu vida, pintada!') and tras > B.n_semilla))
    errores += pg.errores + pg2.errores; await ctx.close()
    # perfil, Cargar y Borrar todo
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla})
    await B.abrir(pg); await B.pestana(pg, 'me')
    await pg.evaluate("document.querySelector('[data-a=edit]').click()"); await pg.wait_for_timeout(700)
    await pg.fill('#enm', 'Nombre nuevo'); await pg.click('#esave'); await pg.wait_for_timeout(500)
    nombre = json.loads(await B.raw(pg)).get('name')
    otro = json.loads(B.semilla); otro['hex'] = {k: 1 for k in list(otro['hex'])[:50]}; otro['name'] = 'Cargado'
    await B.pestana(pg, 'me')
    await pg.evaluate("t => { document.querySelector('#bk').value = t; document.querySelector('[data-a=load]').click() }", json.dumps(otro)); await pg.wait_for_timeout(500)
    await B.boton(pg, 'Cargar'); await pg.wait_for_timeout(800)
    cargado = await B.hex_guardados(pg)
    await B.pestana(pg, 'me')
    await pg.evaluate("document.querySelector('[data-a=reset]').click()"); await pg.wait_for_timeout(400)
    await B.boton(pg, 'Borrar todo'); await pg.wait_for_timeout(800)
    borrado = await B.hex_guardados(pg); ts = await B.toasts(pg)
    res.append(C('Perfil, Cargar y Borrar todo funcionan y lo dicen', '«Perfil guardado», 50 cargados, 0 tras borrar',
                 f"nombre «{nombre}»; cargados {cargado}; tras borrar {borrado}; avisos: {[t for t in ts if 'Perfil' in t or 'Progreso' in t]}",
                 nombre == 'Nombre nuevo' and cargado == 50 and borrado == 0 and any('Perfil guardado' in t for t in ts) and any('Progreso cargado' in t for t in ts) and any('Progreso borrado' in t for t in ts)))
    errores += pg.errores; await ctx.close()
    res.append(C('Sin errores de JavaScript', '0 errores', f'{len(errores)}: {errores[:3]}', not errores))
    return res, {}

PRUEBAS = {
    'E1': ('Fallo al guardar: aviso, barra y reintentar', e1_fallo_guardado),
    'E1b': ('Fallo al guardar: copia descargable y perfil', e1b_copia),
    'E2': ('Datos dañados: bloqueo sin pisar nada', e2_danado_bloqueado),
    'E3': ('Datos dañados: recuperar con copia aparte', e3_recuperar),
    'E4': ('youmap-v1 vacío: recuperar desde youmap-v1-hex10', e4_vacio_hex10),
    'E5': ('Sin espacio para la copia aparte', e5_sin_espacio_para_rescate),
    'E6': ('Empezar de cero con copia aparte', e6_empezar_de_cero),
    'E7': ('Lectura fallida al abrir: volver a abrir', e7_lectura_nula_recargar),
    'E8': ('Importación sin guardar: reintentar', e8_importacion_reintentar),
    'E9': ('El navegador no deja leer', e9_sin_lectura),
    'E10': ('Regresiones: lo que ya funcionaba', e10_regresiones),
}

async def main():
    args = sys.argv[1:]; informe = capturas = None
    for op in ('--informe', '--capturas'):
        if op in args:
            i = args.index(op); v = args[i + 1]; del args[i:i + 2]
            if op == '--informe': informe = v
            else: capturas = v; os.makedirs(v, exist_ok=True)
    elegidas = [a for a in args if not a.startswith('--')] or list(PRUEBAS)
    httpd, base = b.servidor(); tmp = tempfile.mkdtemp(prefix='tm-etapa1-')
    archivo = os.path.join(tmp, 'location-history.json'); open(archivo, 'w').write(b.historial_google())
    resultados = {}
    async with b.async_playwright() as p:
        nav = await p.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        B = B1(base, nav, tmp); B.capturas = capturas; await B.preparar_semilla()
        for k in elegidas:
            titulo, fn = PRUEBAS[k]; t0 = time.time()
            try: comp, det = await (fn(B, archivo) if k in ('E8', 'E10') else fn(B))
            except Exception as e: comp, det = [{'comprobacion': titulo, 'esperado': '-', 'obtenido': f'{type(e).__name__}: {e}'[:300], 'estado': 'ERROR DE PRUEBA'}], {}
            resultados[k] = {'titulo': titulo, 'segundos': round(time.time() - t0, 1), 'comprobaciones': comp}
            print(f"\n{k}. {titulo}  ({resultados[k]['segundos']} s)", flush=True)
            for c in comp: print(f"   [{c['estado']}] {c['comprobacion']}\n      esperado: {c['esperado']}\n      obtenido: {c['obtenido']}", flush=True)
        await nav.close()
    httpd.shutdown()
    todas = [c for r in resultados.values() for c in r['comprobaciones']]
    resumen = {e: sum(1 for c in todas if c['estado'] == e) for e in ['CORRECTO', 'FALLA', 'ERROR DE PRUEBA']}
    print(f"\nResumen: {resumen}")
    if informe:
        commit = os.popen(f'git -C "{b.RAIZ}" rev-parse --short HEAD').read().strip()
        dirty = ' (con cambios sin guardar en git)' if os.popen(f'git -C "{b.RAIZ}" status --porcelain -- index.html').read().strip() else ''
        L = ['# Resultados de las pruebas de la etapa 1', '', f"Ejecutado el {datetime.datetime.now().strftime('%d/%m/%Y %H:%M')} sobre `{commit}`{dirty}, en Chromium (Playwright), app en local y sin internet.", '',
             f"Resumen: {resumen['CORRECTO']} correctas, {resumen['FALLA']} fallan, {resumen['ERROR DE PRUEBA']} errores de prueba.", '']
        for k, r in resultados.items():
            L += [f"## {k}. {r['titulo']}", '', '| Comprobación | Esperado | Obtenido | Estado |', '| --- | --- | --- | --- |']
            L += [f"| {c['comprobacion']} | {c['esperado']} | {str(c['obtenido']).replace('|', '/')} | {c['estado']} |".replace('\n', ' ') for c in r['comprobaciones']] + ['']
        open(informe, 'w').write('\n'.join(L) + '\n')
    if resumen['ERROR DE PRUEBA']: sys.exit(2)
    if resumen['FALLA']: sys.exit(1)

if __name__ == '__main__':
    asyncio.run(main())
