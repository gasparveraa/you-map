#!/usr/bin/env python3
"""
Banco de pruebas del guardado de Trace Map (etapa 0 del plan de protección de datos).

Reproduce los fallos actuales de almacenamiento SIN modificar el código de la app:
cada prueba abre la app en un navegador Chromium nuevo y aislado (sin datos reales),
prepara una situación (sin espacio, datos dañados, importación interrumpida, GPS...)
y compara lo que debería pasar con lo que pasa de verdad.

Uso (desde la raíz del repositorio):
    python3 .github/pruebas-guardado/banco.py                 # todas las pruebas
    python3 .github/pruebas-guardado/banco.py P1 P5           # solo algunas
    python3 .github/pruebas-guardado/banco.py --informe RESULTADOS.md
    python3 .github/pruebas-guardado/banco.py --exigir-correcto   # para la etapa 1: falla si queda algún fallo

Requisitos: Python 3.10+, `pip install playwright` y `python -m playwright install chromium`.

Resultado de cada comprobación:
    CORRECTO          la app hace lo esperado
    FALLO REPRODUCIDO la app hace otra cosa (es el fallo que se quiere demostrar)
    ERROR DE PRUEBA   la prueba no ha podido ejecutarse; no dice nada de la app
"""
import asyncio, json, os, sys, time, socket, threading, http.server, functools, tempfile, datetime, re
from playwright.async_api import async_playwright

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
CLAVE = 'youmap-v1'
AVISO_LECTURA = re.compile(r'no se ha podido leer|no se pudo leer|dañad|corrupt|recuperar|restaurar|copia de seguridad|tus datos', re.I)
AVISO_ERROR = re.compile(r'error|no se ha podido|no se pudo|perdid|reintentar', re.I)
AVISO_GUARDADO = re.compile(r'no se ha podido guardar|no se pudo guardar|no se ha guardado|sin espacio|espacio libre|guardar tu progreso|no cabe', re.I)

# ----------------------------------------------------------------------------------------
# Servidor local con la app tal cual está en el repositorio (solo lectura)
# ----------------------------------------------------------------------------------------
class _Silencioso(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store'); super().end_headers()

def servidor():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); puerto = s.getsockname()[1]; s.close()
    httpd = http.server.ThreadingHTTPServer(('127.0.0.1', puerto), functools.partial(_Silencioso, directory=RAIZ))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f'http://127.0.0.1:{puerto}/'

# ----------------------------------------------------------------------------------------
# Simulaciones que se inyectan ANTES de que cargue la app (no se toca su código)
# ----------------------------------------------------------------------------------------
JS_AVISOS = r"""
window.__avisos = [];
new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => {
  if (n.nodeType !== 1) return;
  if (n.classList && n.classList.contains('toast')) window.__avisos.push('aviso: ' + n.innerText);
  const h = n.matches && n.matches('h2') ? n : (n.querySelector && n.querySelector('h2'));
  if (h && h.closest && h.closest('#mbox')) window.__avisos.push('ventana: ' + h.innerText);
}))).observe(document, {childList: true, subtree: true});
window.__getItemOriginal = Storage.prototype.getItem;
window.__setItemOriginal = Storage.prototype.setItem;
"""
# localStorage "sin espacio": cuando window.__llena es true, guardar youmap-v1 lanza QuotaExceededError,
# igual que hace el navegador cuando no cabe.
JS_SIN_ESPACIO = r"""
window.__llena = false; window.__guardadosFallidos = 0;
Storage.prototype.setItem = function (k, v) {
  if (window.__llena && k === 'youmap-v1') { window.__guardadosFallidos++; throw new DOMException('Simulación: sin espacio', 'QuotaExceededError'); }
  return window.__setItemOriginal.call(this, k, v);
};
"""
# Lectura que falla una vez al arrancar (datos que existen pero no se han podido leer en ese momento)
JS_LECTURA_NULA = r"""
window.__lecturasNulas = 0;
Storage.prototype.getItem = function (k) {
  if (k === 'youmap-v1' && window.__lecturasNulas === 0) { window.__lecturasNulas++; return null; }
  return window.__getItemOriginal.call(this, k);
};
"""
# Imitación del plugin nativo TraceGeo con la misma regla que TraceGeo.swift:
# drain() devuelve los puntos y vacía la lista en el mismo momento.
JS_TRACEGEO = r"""
window.__tgBuf = []; window.__tgEntregados = 0; window.__tgL = {};
const tg = {
  start: async () => ({auth: 'always'}), stop: async () => {}, status: async () => ({auth: 'always', mode: 'paint', still: false}),
  setPlaces: async () => {}, openSettings: async () => {},
  drain: async () => { const out = window.__tgBuf.splice(0); window.__tgEntregados += out.length; return {points: out}; },
  addListener: (ev, fn) => { (window.__tgL[ev] = window.__tgL[ev] || []).push(fn); return Promise.resolve({remove() {}}); },
};
window.Capacitor = {isNativePlatform: () => true, getPlatform: () => 'ios', registerPlugin: () => tg, Plugins: {TraceGeo: tg}};
window.__tgEnviar = (pts) => { window.__tgBuf.push(...pts); (window.__tgL.points || []).forEach(f => f({})); };
"""

def puntos_paseo(n=40, la=40.4168, ln=-3.655, paso_m=60, cada_s=20):
    """Paseo en línea recta hacia el este, a unos 4 km del centro (fuera de la zona ya pintada), con horas recientes, en el formato de TraceGeo."""
    ahora = time.time() * 1000; out = []
    for i in range(n):
        out.append({'la': la, 'ln': ln + i * paso_m / (111320 * 0.7612), 'ac': 8, 't': ahora - (n - i) * cada_s * 1000})
    return out

def historial_google(n_dias=20, puntos=30, la=41.3874, ln=2.1686):
    """Historial sintético con el formato de exportación del iPhone (location-history.json)."""
    segs = []; t0 = datetime.datetime(2024, 3, 1, 9, 0, tzinfo=datetime.timezone.utc)
    for d in range(n_dias):
        ini = t0 + datetime.timedelta(days=d)
        path = [{'point': f'geo:{la + 0.0012*i + 0.003*d:.6f},{ln + 0.0015*i:.6f}', 'durationMinutesOffsetFromStartTime': str(i * 3)} for i in range(puntos)]
        segs.append({'startTime': ini.isoformat().replace('+00:00', 'Z'), 'endTime': (ini + datetime.timedelta(minutes=3 * puntos)).isoformat().replace('+00:00', 'Z'), 'timelinePath': path})
    return json.dumps(segs)

# ----------------------------------------------------------------------------------------
# Ayudas
# ----------------------------------------------------------------------------------------
class Banco:
    def __init__(self, base, navegador, tmp):
        self.base, self.b, self.tmp = base, navegador, tmp
        self.semilla = None

    async def contexto(self, *, tg=False, sin_espacio=False, lectura_nula=False, datos=None):
        """Navegador nuevo y aislado. `datos`: dict clave->texto que se pone en localStorage antes de abrir la app."""
        ctx = await self.b.new_context(viewport={'width': 390, 'height': 844})
        await ctx.route('**/*', self._solo_local)
        for js, on in [(JS_AVISOS, True), (JS_SIN_ESPACIO, sin_espacio), (JS_LECTURA_NULA, lectura_nula), (JS_TRACEGEO, tg)]:
            if on: await ctx.add_init_script(js)
        pg = await ctx.new_page(); pg.errores = []
        pg.on('pageerror', lambda e: pg.errores.append(str(e)[:200]))
        if datos:
            await pg.goto(self.base + 'licenses/fflate.txt')   # misma web, sin la app, para preparar los datos
            await pg.evaluate("d => { for (const k in d) window.localStorage.setItem(k, d[k]); }", datos)
        return ctx, pg

    async def _solo_local(self, route):
        # Sin internet: así las pruebas no dependen de mapas ni fotos externas, y no salen datos.
        if route.request.url.startswith(self.base): await route.continue_()
        else: await route.abort('internetdisconnected')

    async def abrir(self, pg, cerrar_ventanas=True):
        await pg.goto(self.base + 'index.html'); await pg.wait_for_timeout(6000)
        if cerrar_ventanas: await self.cerrar_ventanas(pg)

    async def cerrar_ventanas(self, pg):
        for _ in range(12):
            if not await pg.is_visible('#modal.open'): break
            await pg.click('#mbox [data-m]:last-child'); await pg.wait_for_timeout(250)

    async def guardado(self, pg):
        """Lo que hay de verdad en localStorage (leído sin pasar por ninguna simulación)."""
        return await pg.evaluate("""() => { const raw = (window.__getItemOriginal || Storage.prototype.getItem).call(localStorage, 'youmap-v1');
          let o = null; try { o = JSON.parse(raw) } catch (e) {}
          return {existe: raw !== null, texto: raw === null ? null : raw.length, legible: !!o,
                  hexagonos: o ? Object.keys(o.hex || {}).length : null, visitas: o ? Object.values(o.hex || {}).reduce((a, b) => a + b, 0) : null,
                  xp: o ? Math.round(o.xp || 0) : null, paises: o ? Object.keys(o.ci || {}).length : null, importados: o ? Object.keys(o.imp || {}).length : null} }""")

    async def pestana(self, pg, cual):
        await self.cerrar_ventanas(pg)
        await pg.evaluate("t => document.querySelector('#nav [data-tab=' + t + ']').click()", cual); await pg.wait_for_timeout(900)

    async def en_memoria(self, pg):
        """Lo que la app tiene en memoria, leído con su propio botón «Copiar» de Ajustes (no cambia nada)."""
        await self.pestana(pg, 'me')
        await pg.evaluate("document.querySelector('[data-a=copy]').click()"); await pg.wait_for_timeout(300)
        t = await pg.evaluate("(document.querySelector('#bk') || {}).value || ''")
        await self.pestana(pg, 'map')
        try: o = json.loads(t)
        except Exception: return {'legible': False}
        return {'hexagonos': len(o.get('hex', {})), 'visitas': sum(o.get('hex', {}).values()), 'xp': round(o.get('xp', 0)),
                'paises': len(o.get('ci', {})), 'importados': len(o.get('imp', {}) or {})}

    async def avisos(self, pg):
        # sin los avisos que provoca el propio banco al leer el estado con «Copiar»
        return [a for a in await pg.evaluate("window.__avisos || []") if 'Código copiado' not in a and 'Selecciona el texto' not in a]

    async def salir_de_la_app(self, pg):
        """Como cuando el usuario cambia de app o bloquea el móvil: la app guarda al momento."""
        await pg.evaluate("dispatchEvent(new Event('pagehide'))"); await pg.wait_for_timeout(400)

    async def cierre_forzoso(self, ctx, pg):
        """Cierre brusco (como si iOS matara la app): no se ejecuta ningún evento de salida."""
        nueva = await ctx.new_page(); nueva.errores = []   # se abre antes, para que el navegador siga vivo
        cdp = await ctx.new_cdp_session(pg)
        try: await asyncio.wait_for(cdp.send('Page.crash'), 3)   # Page.crash no responde: la página muere
        except Exception: pass
        await asyncio.sleep(0.5)
        nueva.on('pageerror', lambda e: nueva.errores.append(str(e)[:200]))
        return nueva

    async def importar(self, pg, ruta):
        await self.pestana(pg, 'me')
        await pg.evaluate("document.querySelector('[data-a=life]').click()"); await pg.wait_for_timeout(600)
        async with pg.expect_file_chooser() as fc: await pg.click('#mbox [data-m]:first-child')
        await (await fc.value).set_files(ruta)
        await pg.wait_for_function("!document.querySelector('#busy') && document.querySelector('#modal.open')", timeout=120000)
        texto = await pg.evaluate("((document.querySelector('#mbox') || {}).innerText || '').replace(/\\s+/g, ' ').trim()")
        await self.cerrar_ventanas(pg); await self.pestana(pg, 'map')
        return texto

    async def preparar_semilla(self):
        """Progreso de partida válido: 127 hexágonos alrededor de Madrid, como si el usuario ya llevara un tiempo."""
        ctx, pg = await self.contexto()
        await pg.goto(self.base + 'index.html'); await pg.wait_for_function("window.h3 && h3.gridDisk")
        cells = await pg.evaluate("h3.gridDisk(h3.latLngToCell(40.4168, -3.7038, 9), 6)")
        # copia antigua de hexágonos pequeños (resolución 10), como la que guarda la app al cambiar de tamaño
        self.hex10 = {c: 1 for c in await pg.evaluate("h3.gridDisk(h3.latLngToCell(40.4168, -3.7038, 10), 8)")}
        await ctx.close()
        hoy = datetime.date.today().isoformat(); ts = int(time.time() * 1000) - 86400000
        estado = {'v': 4, 'name': 'Prueba', 'color': '#2e5bff', 'hex': {c: 1 for c in cells}, 'hr': 9, 'mons': {}, 'ci': {'ES': ts}, 'xp': 635,
                  'km': 12.5, 'days': {hoy: {'h': len(cells), 'km': 12.5, 'ch': 0, 'rv': 0, 'm': 0, 'v': len(cells)}}, 'streak': 1, 'best': 1, 'last': hoy,
                  'ach': {}, 'claimed': {}, 'chests': {}, 'flights': 0, 'pos': [40.4168, -3.7038], 'seen': 1, 'friends': {}, 'uid': 'pruebaguardado', 'gm': 'paint'}
        self.semilla = json.dumps(estado); self.n_semilla = len(cells)
        return estado

# ----------------------------------------------------------------------------------------
# Pruebas
# ----------------------------------------------------------------------------------------
def describe_avisos(av, patron):
    utiles = [a for a in av if patron.search(a)]
    if utiles: return 'avisos: ' + '; '.join(utiles)
    nuevo = any('Pinta el mundo caminando' in a for a in av)
    return ('ningún aviso; enseña la bienvenida de usuario nuevo («Pinta el mundo caminando»)' if nuevo else 'ningún aviso') + (f' (sí hubo {len(av)} avisos o ventanas de otro tipo, p. ej. misiones; se listan en los datos medidos)' if av else '')

def comprobacion(nombre, esperado, obtenido, ok):
    return {'comprobacion': nombre, 'esperado': esperado, 'obtenido': obtenido, 'estado': 'CORRECTO' if ok else 'FALLO REPRODUCIDO'}

async def p1_sin_espacio(B):
    """localStorage se queda sin espacio durante un guardado normal (paseo con GPS)."""
    ctx, pg = await B.contexto(tg=True, sin_espacio=True, datos={CLAVE: B.semilla})
    await B.abrir(pg); await pg.wait_for_timeout(1500)
    antes = await B.guardado(pg)
    await pg.evaluate("window.__llena = true")
    await pg.evaluate("p => window.__tgEnviar(p)", puntos_paseo()); await pg.wait_for_timeout(2500)
    await B.salir_de_la_app(pg)
    mem = await B.en_memoria(pg); guard = await B.guardado(pg); av = await B.avisos(pg)
    fallidos = await pg.evaluate("window.__guardadosFallidos")
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2); tras = await B.guardado(pg2)
    await ctx.close()
    nuevos = mem['hexagonos'] - antes['hexagonos']
    return [
        comprobacion('Avisa al usuario de que no se ha podido guardar', 'Un aviso visible tipo «No se ha podido guardar tu progreso»',
                     f"{fallidos} guardados fallidos; " + describe_avisos(av, AVISO_GUARDADO),
                     any(AVISO_GUARDADO.search(a) for a in av)),
        comprobacion('El paseo queda guardado o, si no, se conserva para reintentar', f'Los {nuevos} hexágonos nuevos del paseo siguen ahí tras reabrir',
                     f"en memoria {mem['hexagonos']}, guardados {guard['hexagonos']}, tras reabrir {tras['hexagonos']}: se pierden {mem['hexagonos'] - tras['hexagonos']}",
                     tras['hexagonos'] >= mem['hexagonos']),
    ], {'guardado_antes': antes, 'en_memoria': mem, 'guardado_despues': guard, 'tras_reabrir': tras, 'avisos': av, 'guardados_fallidos': fallidos}

async def p2_danado_o_vacio(B):
    """youmap-v1 dañado (JSON cortado) o vacío."""
    res, det = [], {}
    # a) dañado
    cortado = B.semilla[: int(len(B.semilla) * 0.6)]
    ctx, pg = await B.contexto(datos={CLAVE: cortado})
    await B.abrir(pg)
    al_abrir = await pg.evaluate("window.__getItemOriginal.call(localStorage, 'youmap-v1')") == cortado
    mem = await B.en_memoria(pg); av = await B.avisos(pg)
    await B.salir_de_la_app(pg)
    raw = await pg.evaluate("window.__getItemOriginal.call(localStorage, 'youmap-v1')")
    await ctx.close()
    det['dañado'] = {'original_intacto_nada_mas_abrir': al_abrir, 'hexagonos_en_memoria': mem.get('hexagonos'), 'avisos': av, 'original_conservado': raw == cortado, 'guardado_ahora': (raw or '')[:80] + '…'}
    res.append(comprobacion('Dañado: avisa de que no se ha podido leer', 'Aviso o pantalla de recuperación',
                            f"en memoria {mem.get('hexagonos')} hexágonos; " + describe_avisos(av, AVISO_LECTURA), any(AVISO_LECTURA.search(a) for a in av)))
    res.append(comprobacion('Dañado: conserva los datos originales', 'El texto original sigue en localStorage para poder recuperarlo',
                            'conservado' if raw == cortado else f"sustituido por un progreso vacío ({len(raw or '')} caracteres; antes {len(cortado)}); {'ya al abrir la app' if not al_abrir else 'al salir de la app'}", raw == cortado))
    # b) vacío, con la copia antigua youmap-v1-hex10 presente
    hex10 = json.dumps(B.hex10)
    ctx, pg = await B.contexto(datos={CLAVE: '', CLAVE + '-hex10': hex10})
    await B.abrir(pg); mem = await B.en_memoria(pg); av = await B.avisos(pg)
    await B.salir_de_la_app(pg)
    h10 = await pg.evaluate("window.__getItemOriginal.call(localStorage, 'youmap-v1-hex10')")
    await ctx.close()
    det['vacío'] = {'hexagonos_en_memoria': mem.get('hexagonos'), 'avisos': av, 'copia_hex10_intacta': h10 == hex10}
    res.append(comprobacion('Vacío: avisa y ofrece recuperar la copia youmap-v1-hex10', 'Aviso u oferta de recuperar',
                            f"en memoria {mem.get('hexagonos')} hexágonos; {describe_avisos(av, AVISO_LECTURA)}; la copia hex10 ({len(json.loads(hex10))} hexágonos) {'sigue ahí pero no se usa' if h10 == hex10 else 'ha cambiado'}",
                            any(AVISO_LECTURA.search(a) for a in av)))
    return res, det

async def p3_importacion_interrumpida(B, archivo):
    """Una importación que falla a mitad (error interno simulado tras ~200 puntos)."""
    # Control: la misma importación sin fallos
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla})
    await B.abrir(pg); await B.importar(pg, archivo); await B.salir_de_la_app(pg); control = await B.guardado(pg); await ctx.close()
    # Con fallo a mitad
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla})
    await B.abrir(pg); antes = await B.guardado(pg)
    await pg.evaluate("""() => { const orig = h3.latLngToCell; let n = 0; window.__fallarImport = true;
        h3.latLngToCell = function () { if (window.__fallarImport && ++n === 600) throw new Error('Simulación: fallo a mitad de la importación'); return orig.apply(this, arguments); }; }""")
    msg1 = await B.importar(pg, archivo)
    await B.salir_de_la_app(pg); tras_fallo = await B.guardado(pg)
    await pg.evaluate("window.__fallarImport = false")
    msg2 = await B.importar(pg, archivo); await B.salir_de_la_app(pg); final = await B.guardado(pg)
    await ctx.close()
    return [
        comprobacion('Una importación fallida no cambia el progreso guardado', f"Siguen {antes['hexagonos']} hexágonos guardados",
                     f"mensaje «{msg1[:60]}…»; guardados {tras_fallo['hexagonos']} (+{tras_fallo['hexagonos'] - antes['hexagonos']} de una importación a medias)",
                     tras_fallo['hexagonos'] == antes['hexagonos']),
        comprobacion('Repetirla después deja el mismo resultado que importarla una vez', f"visitas {control['visitas']}, XP {control['xp']} (importación limpia)",
                     f"visitas {final['visitas']} (+{final['visitas'] - control['visitas']} contadas dos veces), XP {final['xp']} ({final['xp'] - control['xp']:+d})",
                     final['visitas'] == control['visitas'] and final['xp'] == control['xp']),
    ], {'control': control, 'antes': antes, 'tras_fallo': tras_fallo, 'mensaje_fallo': msg1, 'mensaje_reintento': msg2[:90], 'final': final}

async def p4_gps(B):
    """Error mientras llegan puntos del GPS (TraceGeo simulado con la misma regla que TraceGeo.swift)."""
    pts = puntos_paseo()
    # Control: sin fallos
    ctx, pg = await B.contexto(tg=True)
    await B.abrir(pg); await pg.wait_for_timeout(1500)
    await pg.evaluate("p => window.__tgEnviar(p)", pts); await pg.wait_for_timeout(2500)
    control = await B.guardado(pg); await ctx.close()
    # a) error a mitad del lote
    ctx, pg = await B.contexto(tg=True)
    await B.abrir(pg); await pg.wait_for_timeout(1500)
    await pg.evaluate("""() => { const orig = h3.latLngToCell; let n = 0;
        h3.latLngToCell = function () { if (++n === 10) throw new Error('Simulación: error al procesar un punto'); return orig.apply(this, arguments); }; }""")
    await pg.evaluate("p => window.__tgEnviar(p)", pts); await pg.wait_for_timeout(2500)
    a_guard = await B.guardado(pg); a_buf = await pg.evaluate("window.__tgBuf.length"); a_ent = await pg.evaluate("window.__tgEntregados"); a_av = await B.avisos(pg)
    await ctx.close()
    # b) la app se cierra de golpe justo después de recibir los puntos (antes de los 0,8 s del guardado)
    ctx, pg = await B.contexto(tg=True)
    await B.abrir(pg); await pg.wait_for_timeout(1500)
    await pg.evaluate("p => window.__tgEnviar(p)", pts); await pg.wait_for_timeout(250)
    b_buf = await pg.evaluate("window.__tgBuf.length")
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2); await pg2.wait_for_timeout(1500)
    b_guard = await B.guardado(pg2); b_buf2 = await pg2.evaluate("window.__tgBuf.length")
    await ctx.close()
    return [
        comprobacion('Error con un punto: los demás no se pierden', f"Se aplican o quedan pendientes los {len(pts)} puntos ({control['hexagonos']} hexágonos en la prueba sin fallo)",
                     f"el plugin entregó y borró {a_ent}; quedan pendientes {a_buf}; guardados {a_guard['hexagonos']} hexágonos; " + describe_avisos(a_av, AVISO_ERROR),
                     a_buf > 0 or a_guard['hexagonos'] >= control['hexagonos']),
        comprobacion('Cierre brusco tras recibir los puntos: se recuperan al reabrir', f"{control['hexagonos']} hexágonos tras reabrir, o los puntos siguen pendientes",
                     f"pendientes en el plugin: {b_buf} antes del cierre y {b_buf2} después; guardados tras reabrir: {b_guard['hexagonos']}",
                     b_guard['hexagonos'] >= control['hexagonos'] or b_buf2 > 0),
    ], {'control': control, 'error': {'entregados_y_borrados': a_ent, 'pendientes': a_buf, 'guardado': a_guard, 'avisos': a_av},
        'cierre': {'pendientes_antes': b_buf, 'pendientes_despues': b_buf2, 'guardado': b_guard},
        'nota': 'TraceGeo simulado en el navegador con la regla de TraceGeo.swift (drain vacía la lista al entregarla). El plugin real está pendiente de probar en un iPhone.'}

async def p5_importacion_sin_guardar(B, archivo):
    """Una importación que no se puede guardar (sin espacio) no debe anunciarse como completada."""
    ctx, pg = await B.contexto(sin_espacio=True, datos={CLAVE: B.semilla})
    await B.abrir(pg); antes = await B.guardado(pg)
    await pg.evaluate("window.__llena = true")
    msg = await B.importar(pg, archivo)
    mem = await B.en_memoria(pg); guard = await B.guardado(pg); av = await B.avisos(pg)
    await pg.evaluate("window.__llena = false")   # vuelve el espacio, pero el progreso de la importación ya solo está en memoria
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2); tras = await B.guardado(pg2)
    await ctx.close()
    anunciada = '¡Tu vida, pintada!' in msg
    return [
        comprobacion('No se anuncia como completada', 'Un mensaje de error en lugar de «¡Tu vida, pintada!»', f"«{msg[:110]}…»", not anunciada),
        comprobacion('Lo anunciado está guardado', f"Los {mem['hexagonos'] - antes['hexagonos']} hexágonos nuevos siguen tras reabrir",
                     f"guardados {guard['hexagonos']} (antes {antes['hexagonos']}); tras reabrir {tras['hexagonos']}; la marca de «ya importado» {'estaba en memoria' if mem['importados'] else 'no estaba'} pero no se guardó",
                     tras['hexagonos'] >= mem['hexagonos']),
    ], {'antes': antes, 'en_memoria': mem, 'guardado': guard, 'tras_reabrir': tras, 'mensaje': msg, 'avisos': av}

async def p6_no_pisar_con_vacio(B):
    """Los datos que ya existen no se sobrescriben con un estado vacío si al arrancar no se han podido leer."""
    ctx, pg = await B.contexto(lectura_nula=True, datos={CLAVE: B.semilla})
    await B.abrir(pg)
    antes = await pg.evaluate("window.__getItemOriginal.call(localStorage, 'youmap-v1') === null ? 0 : Object.keys(JSON.parse(window.__getItemOriginal.call(localStorage, 'youmap-v1')).hex || {}).length")
    mem = await B.en_memoria(pg); av = await B.avisos(pg)
    await B.salir_de_la_app(pg); despues = await B.guardado(pg)
    await ctx.close()
    return [
        comprobacion('No guarda un progreso vacío encima de datos que no ha leído', f"Siguen los {B.n_semilla} hexágonos guardados",
                     f"al arrancar la lectura falló una vez; nada más abrir quedan {antes} guardados; en memoria {mem['hexagonos']}; al salir de la app {despues['hexagonos']}",
                     despues['hexagonos'] == B.n_semilla),
        comprobacion('Avisa de que no ha podido leer los datos', 'Aviso o pantalla de recuperación', describe_avisos(av, AVISO_LECTURA), any(AVISO_LECTURA.search(a) for a in av)),
    ], {'hexagonos_guardados_al_abrir_la_app': antes, 'en_memoria': mem, 'guardado_tras_salir': despues, 'avisos': av}

PRUEBAS = {
    'P1': ('localStorage sin espacio durante un guardado', p1_sin_espacio),
    'P2': ('youmap-v1 dañado o vacío', p2_danado_o_vacio),
    'P3': ('Importación interrumpida a mitad', p3_importacion_interrumpida),
    'P4': ('Error mientras llegan puntos GPS de TraceGeo', p4_gps),
    'P5': ('Importación sin guardar anunciada como completada', p5_importacion_sin_guardar),
    'P6': ('No sobrescribir datos con un estado vacío', p6_no_pisar_con_vacio),
}

PENDIENTES_IPHONE = [
    'Límite real de localStorage dentro de la app (WebKit en iPhone); aquí se simula con un error de cuota.',
    'TraceGeo.swift real: que drain() borra los puntos antes de que la web los guarde (aquí se imita su regla en el navegador).',
    'Cierre forzoso de la app por iOS durante un guardado o justo después de recibir puntos (aquí se simula cerrando la página de golpe).',
    'Que iOS vacíe localStorage por falta de espacio, y qué ve el usuario al volver.',
    'Importar un historial real grande (Records.json o .zip de Takeout de cientos de MB) sin que la app se cierre.',
    'Actualizar la app desde TestFlight, reiniciar el iPhone y restaurar una copia de iCloud en otro iPhone.',
]

async def main():
    args = [a for a in sys.argv[1:]]
    informe = None
    if '--informe' in args:
        i = args.index('--informe'); informe = args[i + 1]; del args[i:i + 2]
    exigir = '--exigir-correcto' in args
    elegidas = [a.upper() for a in args if not a.startswith('--')] or list(PRUEBAS)
    httpd, base = servidor()
    tmp = tempfile.mkdtemp(prefix='tm-pruebas-')
    archivo = os.path.join(tmp, 'location-history.json'); open(archivo, 'w').write(historial_google())
    resultados = {}
    async with async_playwright() as p:
        nav = await p.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        B = Banco(base, nav, tmp); await B.preparar_semilla()
        for k in elegidas:
            titulo, fn = PRUEBAS[k]; t0 = time.time()
            try:
                comp, det = await (fn(B, archivo) if k in ('P3', 'P5') else fn(B))
            except Exception as e:
                comp, det = [{'comprobacion': titulo, 'esperado': '-', 'obtenido': f'{type(e).__name__}: {e}'[:300], 'estado': 'ERROR DE PRUEBA'}], {}
            resultados[k] = {'titulo': titulo, 'segundos': round(time.time() - t0, 1), 'comprobaciones': comp, 'detalle': det}
            print(f"\n{k}. {titulo}  ({resultados[k]['segundos']} s)")
            for c in comp:
                print(f"   [{c['estado']}] {c['comprobacion']}\n      esperado: {c['esperado']}\n      obtenido: {c['obtenido']}")
        await nav.close()
    httpd.shutdown()
    todas = [c for r in resultados.values() for c in r['comprobaciones']]
    resumen = {e: sum(1 for c in todas if c['estado'] == e) for e in ['CORRECTO', 'FALLO REPRODUCIDO', 'ERROR DE PRUEBA']}
    print(f"\nResumen: {resumen}")
    print("Pendiente de probar en un iPhone real:\n" + "\n".join(f"  - {x}" for x in PENDIENTES_IPHONE))
    if informe:
        commit = os.popen(f'git -C "{RAIZ}" rev-parse --short HEAD').read().strip()
        L = [f"# Resultados del banco de pruebas del guardado", "",
             f"Ejecutado el {datetime.datetime.now().strftime('%d/%m/%Y %H:%M')} sobre el commit `{commit}`, en Chromium (Playwright) con la app servida en local y sin internet.", "",
             f"Resumen: {resumen['FALLO REPRODUCIDO']} fallos reproducidos, {resumen['CORRECTO']} comprobaciones correctas, {resumen['ERROR DE PRUEBA']} errores de prueba.", ""]
        for k, r in resultados.items():
            L += [f"## {k}. {r['titulo']}", "", "| Comprobación | Esperado | Obtenido | Estado |", "| --- | --- | --- | --- |"]
            L += [f"| {c['comprobacion']} | {c['esperado']} | {c['obtenido']} | {c['estado']} |".replace('\n', ' ') for c in r['comprobaciones']]
            L += ["", "<details><summary>Datos medidos</summary>", "", "```json", json.dumps(r['detalle'], ensure_ascii=False, indent=1), "```", "", "</details>", ""]
        L += ["## Pendiente de probar en un iPhone real", ""] + [f"- {x}" for x in PENDIENTES_IPHONE]
        open(informe, 'w').write("\n".join(L) + "\n")
    if resumen['ERROR DE PRUEBA']: sys.exit(2)
    if exigir and resumen['FALLO REPRODUCIDO']: sys.exit(1)

if __name__ == '__main__':
    asyncio.run(main())
