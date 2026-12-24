#!/usr/bin/env python3
"""
Pruebas de la fase de correcciones del almacén (rama fase1-almacenamiento-seguro-correcciones).

1. Repite los experimentos X1–X7 de la auditoría; ahora deben salir bien.
2. Una prueba por cada corrección (H1–H6, H9–H12, H14...).
3. Cortes en puntos exactos: la app se detiene en un punto concreto del guardado (TMStore._gancho) y se mata
   la página con Page.crash. No se usan temporizadores para «adivinar» el momento.
4. Diarios cortados byte a byte con ñ, tildes y emoji (imitación del plugin que guarda BYTES, como un archivo).
5. Dos versiones de la app en el mismo dispositivo: la publicada (rama main, servida en /old/) y esta.
6. Copias vacías, desaparecidas y dañadas; errores pasajeros de lectura.
7. Las pruebas de las etapas 0 y 1, sin cambiarlas, pero midiendo el almacén ACTIVO (H13).

Todo esto es Chromium con una imitación del plugin del iPhone: NO es una prueba en un iPhone real.

Uso (desde la raíz del repositorio):
    python3 .github/pruebas-guardado/correcciones.py                # todo
    python3 .github/pruebas-guardado/correcciones.py H3 X5          # solo algunas
    python3 .github/pruebas-guardado/correcciones.py --sin-anteriores
    python3 .github/pruebas-guardado/correcciones.py --informe RESULTADOS-CORRECCIONES.md
"""
import asyncio, json, os, sys, time, tempfile, datetime, re, subprocess, socket, threading, http.server, functools
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import banco as b
import etapa1 as e1
import etapa2 as e2
from banco import CLAVE

C = e2.C

# --------------------------------------------------------------------------------------------------------------
# Servidor: la app de esta rama en / y la versión publicada (main) en /old/ — mismo origen, mismos datos
# --------------------------------------------------------------------------------------------------------------
def servidor_con_antigua(dir_antigua):
    class H(b._Silencioso):
        def translate_path(self, path):
            p = path.split('?', 1)[0].split('#', 1)[0]
            if p.startswith('/old/'):
                return os.path.join(dir_antigua, *[x for x in p[len('/old/'):].split('/') if x and x != '..'])
            return super().translate_path(path)
    s = socket.socket(); s.bind(('127.0.0.1', 0)); puerto = s.getsockname()[1]; s.close()
    httpd = http.server.ThreadingHTTPServer(('127.0.0.1', puerto), functools.partial(H, directory=b.RAIZ))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f'http://127.0.0.1:{puerto}/'

def preparar_antigua(tmp):
    d = os.path.join(tmp, 'old'); os.makedirs(d, exist_ok=True)
    ref = 'origin/main'
    commit = subprocess.run(['git', '-C', b.RAIZ, 'rev-parse', '--short', ref], capture_output=True, text=True).stdout.strip()
    arch = subprocess.run(['git', '-C', b.RAIZ, 'archive', ref], capture_output=True, check=True).stdout
    subprocess.run(['tar', '-x', '-C', d], input=arch, check=True)
    return d, commit

# --------------------------------------------------------------------------------------------------------------
# Simulaciones
# --------------------------------------------------------------------------------------------------------------
# Corte en un punto exacto de la migración: la orden viaja en localStorage y se consume al abrir (una sola vez)
JS_GANCHO_MIG = r"""
(() => {
  let n = null; try { n = localStorage.getItem('__ganchoMig'); if (n) localStorage.removeItem('__ganchoMig'); } catch (e) {}
  window.__marcas = [];
  let tm;
  Object.defineProperty(window, 'TMStore', { configurable: true, get() { return tm; }, set(v) { tm = v;
    v._gancho = x => { window.__marcas.push([x, performance.now()]); if (n && x === n) { window.__llego = x; return new Promise(() => {}); } }; } });
})();
"""
# Errores de lectura pasajeros (una vez, al abrir) y base de datos que existe pero no se abre
JS_LECTURA = r"""
(() => {
  let f = null; try { f = JSON.parse(localStorage.getItem('__fallarLectura') || 'null'); if (f) localStorage.removeItem('__fallarLectura'); } catch (e) {}
  window.__fallosLectura = f || {};
  window.__escrituras = 0;
  const g = IDBObjectStore.prototype.get, ga = IDBObjectStore.prototype.getAll, p = IDBObjectStore.prototype.put, ad = IDBObjectStore.prototype.add, del = IDBObjectStore.prototype.delete, cl = IDBObjectStore.prototype.clear;
  const toca = (st, op) => { const k = st + '.' + op; if (window.__fallosLectura[k] > 0) { window.__fallosLectura[k]--; throw new DOMException('Simulación: lectura pasajera', 'UnknownError'); } };
  IDBObjectStore.prototype.get = function (...a) { toca(this.name, 'get'); return g.apply(this, a); };
  IDBObjectStore.prototype.getAll = function (...a) { toca(this.name, 'getAll'); return ga.apply(this, a); };
  for (const [n, o] of [['put', p], ['add', ad], ['delete', del], ['clear', cl]]) {
    const prev = IDBObjectStore.prototype[n];
    IDBObjectStore.prototype[n] = function (...a) { if (['copias', 'diario', 'meta', 'rescate'].includes(this.name)) window.__escrituras++; return prev.apply(this, a); };
  }
  if (window.__fallosLectura.abrirIDB) {
    const op = IDBFactory.prototype.open;
    IDBFactory.prototype.open = function (nombre, v) {
      if (nombre !== 'tracemap-almacen') return op.call(this, nombre, v);
      const r = {}; setTimeout(() => { r.error = new DOMException('Simulación: no se puede abrir', 'UnknownError'); if (r.onerror) r.onerror({ target: r }); }, 5); return r;
    };
  }
})();
"""
# Cuenta los intentos de escribir copias completas (para X3b/H6); se instala después de JS_FALLOS_IDB
JS_CONTAR_COPIAS = r"""
window.__intentosCopia = 0;
(() => { const p = IDBObjectStore.prototype.put; IDBObjectStore.prototype.put = function (v, k) { if (this.name === 'copias') window.__intentosCopia++; return p.call(this, v, k); }; })();
"""
# Imitación del plugin del iPhone que guarda BYTES (como un archivo de verdad) y lee de forma tolerante, como
# TraceStore.swift: String(decoding:as: UTF8.self) cambia los bytes inválidos por U+FFFD en vez de fallar.
JS_FS_BYTES = r"""
(() => {
  const enc = new TextEncoder(), dec = new TextDecoder('utf-8', { fatal: false }), TROZO = 4096;
  const crear = (archivos) => {
    const F = archivos || {};
    return {
      __mock: true, F,
      async info() { return { dir: '/simulado', files: Object.keys(F).map(n => ({ name: n, size: F[n].length })) }; },
      async put({ name, data, mode }) { const t = name + '.tmp', b = enc.encode(data);
        if (mode === 'all' || mode === 'begin') F[t] = b; else { const v = new Uint8Array(F[t].length + b.length); v.set(F[t]); v.set(b, F[t].length); F[t] = v; }
        if (mode === 'all' || mode === 'commit') { F[name] = F[t]; delete F[t]; } return { size: -1, forzado: 'simulado' }; },
      async append({ name, data }) { const a = F[name] || new Uint8Array(0), b = enc.encode(data), v = new Uint8Array(a.length + b.length); v.set(a); v.set(b, a.length); F[name] = v; return { size: v.length, forzado: 'simulado' }; },
      async get({ name, offset }) { const B = F[name]; if (!B) return { exists: false };
        let end = Math.min(B.length, offset + TROZO);
        if (end < B.length) { let c = end, k = 0; while (c > offset && (B[c] & 0xC0) === 0x80 && k < 3) { c--; k++; } if (c > offset) end = c; }
        return { exists: true, data: dec.decode(B.subarray(offset, end)), next: end >= B.length ? -1 : end, size: B.length }; },
      async remove({ name }) { if (!/^rescate-.*\.tm$/.test(name)) throw new Error('solo rescates'); delete F[name]; return {}; },
    };
  };
  window.__crearFS = crear;
  window.__fs = crear();
  window.Capacitor = { isNativePlatform: () => true, getPlatform: () => 'ios', Plugins: { TraceStore: window.__fs }, registerPlugin: n => n === 'TraceStore' ? window.__fs : {} };
})();
"""
# H13: «sin espacio» también para el almacén activo (IndexedDB), no solo para youmap-v1
JS_SIN_ESPACIO_ALMACEN = r"""
(() => {
  for (const n of ['put', 'add']) {
    const prev = IDBObjectStore.prototype[n];
    IDBObjectStore.prototype[n] = function (...a) {
      if (window.__llena && ['copias', 'diario', 'meta'].includes(this.name)) { window.__guardadosFallidos = (window.__guardadosFallidos || 0) + 1; throw new DOMException('Simulación: sin espacio', 'QuotaExceededError'); }
      return prev.apply(this, a);
    };
  }
})();
"""

class B3(e2.B2):
    extra_base = (JS_LECTURA,)

    async def contexto(self, *, extra=(), lectura=None, gancho_mig=None, datos=None, **kw):
        datos = dict(datos or {})
        if lectura: datos['__fallarLectura'] = json.dumps(lectura)
        if gancho_mig: datos['__ganchoMig'] = gancho_mig
        return await super().contexto(extra=(JS_GANCHO_MIG, *extra), datos=datos or None, **kw)

    async def poner(self, pg, clave, valor):
        await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", [clave, valor])

    async def boot(self, pg):
        return await pg.evaluate("(() => { const B = window.__TM_BOOT || {}; return {lock: B.lock || '', modo: B.modo || '', recuperado: B.recuperado ? (B.recuperado.integridad || 'si') : '', antiguo: !!B.antiguo, err: String(B.err || '').slice(0, 120)}; })()")

    async def volcado(self, pg):
        """Todo lo que hay en el almacén (IndexedDB) tal cual, para ver si algo ha cambiado."""
        return await pg.evaluate("""(async () => { const db = await new Promise((ok, ko) => { const r = indexedDB.open('tracemap-almacen'); r.onsuccess = () => ok(r.result); r.onerror = () => ko(r.error); });
          const o = {}; for (const s of ['copias', 'diario', 'meta', 'rescate']) { o[s] = await new Promise(ok => { const t = db.transaction(s); const st = t.objectStore(s); const q = st.getAllKeys(); q.onsuccess = () => { const ks = q.result; const q2 = st.getAll(); q2.onsuccess = () => ok(JSON.stringify([ks, q2.result])); }; }); }
          db.close(); return o; })()""")

    async def esperar(self, pg, expr, tope=20):
        t0 = time.time()
        while time.time() - t0 < tope:
            if await pg.evaluate(expr): return True
            await pg.wait_for_timeout(100)
        return False

    async def avisos_ventana(self, pg):
        return [a for a in await pg.evaluate("window.__avisos || []") if a.startswith('ventana:')]

def suma_xp(o): return round(float(o.get('xp') or 0), 4)

# ==============================================================================================================
# X1–X7: los experimentos de la auditoría
# ==============================================================================================================
async def x1_diario_compacta(B):
    """X1/H5: 600 guardados seguidos. Antes el diario crecía sin límite (600 entradas); ahora se compacta."""
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla})
    await B.abrir(pg)
    xp0 = await pg.evaluate("TMStore._S.xp")
    t0 = time.time()
    await pg.evaluate("(async () => { const S = TMStore._S; for (let i = 0; i < 600; i++) { S.xp += 1; await TMStore.guardar(S); } })()")
    seg = time.time() - t0
    a = await B.almacen(pg); jn = await B.tm(pg, 'T._jn')
    lineas = sum(a['diario'].values())
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2)
    xp = await pg2.evaluate("TMStore._S.xp"); jn2 = await B.tm(pg2, 'T._jn')
    await ctx.close()
    return [
        C('El diario no crece sin límite', 'Cada diario como mucho 402 entradas (400 + la que pide la copia + la de enlace) (el vigente se vacía tras cada copia; el anterior se guarda como respaldo de la copia anterior)',
          f"{a['diario']} líneas; contador {jn}", max(a['diario'].values()) <= 402 and lineas <= 804 and jn <= 400),
        C('No se pierde ningún cambio', f"XP {xp0 + 600}", f"XP {xp}", abs(xp - (xp0 + 600)) < 1e-6),
        C('Tras volver a abrir, el contador sigue el diario real (H5)', 'Contador = entradas que quedan', f"contador {jn2}; líneas antes del cierre {lineas}", jn2 <= 400),
    ], {'segundos_600_guardados': round(seg, 1)}

async def x2_diario_ilegible(B):
    """X2/H1: el diario no se puede leer al abrir. Antes: arrancaba sin los últimos cambios y los perdía al guardar."""
    ctx, pg = await B.contexto(tg=True, datos={CLAVE: B.semilla})
    await B.abrir(pg); await B.paseo(pg); await B.guardar_ya(pg)
    mem = await B.S(pg); n0 = len(mem['hex'])
    await B.poner(pg, '__fallarLectura', json.dumps({'diario.getAll': 2}))
    v0 = await B.volcado(pg)
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2, cerrar_ventanas=False)
    bt = await B.boot(pg2); vent = await B.ventana(pg2); barra = await B.barra(pg2)
    await B.cerrar_ventanas(pg2)
    # se camina y se sale: no se debe escribir nada; los puntos del GPS se quedan en el plugin (H10)
    ent0 = await pg2.evaluate("window.__tgEntregados")
    await B.paseo(pg2, ln=-3.62); await B.salir_de_la_app(pg2); await pg2.wait_for_timeout(800)
    ent1 = await pg2.evaluate("window.__tgEntregados"); buf = await pg2.evaluate("window.__tgBuf.length")
    v1 = await B.volcado(pg2)
    # reintento: al volver a abrir ya se lee y está todo
    pg3 = await B.cierre_forzoso(ctx, pg2); await B.abrir(pg3)
    bt3 = await B.boot(pg3); mem3 = await B.S(pg3)
    await ctx.close()
    return [
        C('No arranca con progreso incompleto: bloquea por lectura', 'lock «lectura»', str(bt), bt['lock'] == 'lectura'),
        C('Lo explica y deja reintentar', '«Ahora mismo no se pueden leer tus datos» con «Volver a intentarlo»', vent[:160], 'Ahora mismo no se pueden leer tus datos' in vent and 'Volver a intentarlo' in vent),
        C('Barra fija mientras dure', '«No se pueden leer tus datos ahora»', barra.replace('\n', ' ')[:80], 'No se pueden leer tus datos ahora' in barra),
        C('No escribe NADA mientras no puede leer', 'Almacén idéntico', 'idéntico' if v0 == v1 else 'ha cambiado', v0 == v1),
        C('No recoge el GPS mientras está bloqueada (H10)', 'Ningún punto recogido; siguen en el plugin', f"recogidos {ent1 - ent0}; en el plugin {buf}", ent1 == ent0 and buf > 0),
        C('Al reintentar se recupera todo', f"{n0} hexágonos, sin bloqueo", f"{len(mem3['hex'])}; {bt3}", len(mem3['hex']) == n0 and not bt3['lock']),
    ], {}

async def x3b_copia_falla(B):
    """X3b/H6: falla la copia completa una y otra vez. Antes se reintentaba la copia enorme en cada guardado, sin avisar."""
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla}, extra=(JS_CONTAR_COPIAS,))
    await B.abrir(pg)
    await pg.evaluate("window.__fallar = {copias: 'QuotaExceededError'}; window.__intentosCopia = 0")
    await pg.evaluate("(async () => { const S = TMStore._S; TMStore._forzar = true; S.xp += 1; await TMStore.guardar(S); })()")
    i1 = await pg.evaluate("window.__intentosCopia")
    oks = await pg.evaluate("(async () => { const S = TMStore._S; let ok = 0; for (let i = 0; i < 60; i++) { S.xp += 1; if (await TMStore.guardar(S)) ok++; } return ok; })()")
    await B.salir_de_la_app(pg)   # la app guarda como al salir (saveLocal), y así actualiza la barra
    i2 = await pg.evaluate("window.__intentosCopia"); pend = await B.tm(pg, 'T.copiaPendiente')
    guard = await B.texto_almacen(pg); xp = await pg.evaluate("TMStore._S.xp")
    barra1 = await B.barra(pg)
    # segundo fallo (pasada la espera): aviso suave
    await pg.evaluate("(async () => { const S = TMStore._S; TMStore._proximaCopia = 0; S.xp += 1; await TMStore.guardar(S); })()")
    await B.salir_de_la_app(pg)
    barra2 = await B.barra(pg); pend2 = await B.tm(pg, 'T.copiaPendiente')
    # vuelve el espacio: «Reintentar» de la barra hace la copia
    await pg.evaluate("window.__fallar = {}")
    await pg.click('#savebar [data-sv=copia]'); await pg.wait_for_timeout(1200)
    barra3 = await B.barra(pg); pend3 = await B.tm(pg, 'T.copiaPendiente'); jn = await B.tm(pg, 'T._jn')
    await ctx.close()
    return [
        C('Tras un fallo, no se reintenta la copia en cada guardado', 'Como mucho 1 intento más en 60 guardados', f"{i2 - i1} intentos en 60 guardados", i2 - i1 <= 1),
        C('Los 60 guardados se confirman (van al diario)', '60 confirmados; lo guardado = memoria', f"{oks} confirmados; guardado XP {guard and guard.get('xp')} / memoria {xp}", oks == 60 and guard and abs(guard['xp'] - xp) < 1e-6),
        C('Queda constancia de la copia pendiente', 'copiaPendiente con el error', str(pend)[:120], bool(pend) and pend.get('fallos', 0) >= 1),
        C('Primer fallo: sin alarma', 'Sin barra', barra1 or 'sin barra', not barra1),
        C('Fallos repetidos: aviso suave y botón', '«Tu progreso se está guardando» + «Reintentar»', barra2.replace('\n', ' ')[:120], 'Tu progreso se está guardando' in barra2 and bool(pend2)),
        C('Al volver el espacio, la copia se hace y el diario se vacía', 'Sin barra, sin pendiente, diario vacío', f"barra «{barra3[:30]}»; pendiente {pend3}; diario {jn}", not barra3 and not pend3 and jn <= 1),
    ], {}

async def x4_version_antigua(B):
    """X4/H3: otra versión (la publicada, en /old/) guarda en youmap-v1 después de pasar al almacén nuevo."""
    ctx, pg = await B.contexto(tg=True, datos={CLAVE: B.semilla})
    seed = json.loads(B.semilla)
    # 1) esta versión: migra y se camina
    await B.abrir(pg); await B.paseo(pg); await B.guardar_ya(pg); S1 = await B.S(pg)
    await pg.close()
    # 2) versión publicada: camina por otro sitio y guarda en youmap-v1
    po = await ctx.new_page(); await po.goto(B.base + 'old/index.html'); await po.wait_for_timeout(6000); await B.cerrar_ventanas(po)
    await B.paseo(po, ln=-3.60); await B.salir_de_la_app(po); await po.wait_for_timeout(500)
    O1 = json.loads(await B.raw(po)); await po.close()
    # 3) esta versión otra vez: avisa y se añade
    p3 = await ctx.new_page(); p3.errores = []; await B.abrir(p3, cerrar_ventanas=False)
    vent = await B.ventana_con(p3, 'Progreso de una versión anterior')
    await B.boton(p3, 'Añadirlo a mi progreso'); await p3.wait_for_timeout(1500)
    vent2 = await B.ventana_con(p3, 'Progreso añadido'); await B.cerrar_ventanas(p3)
    S2 = await B.S(p3); await B.guardar_ya(p3); G2 = await B.texto_almacen(p3)
    resc = await p3.evaluate("(async () => { const L = (await TMStore.listarRescates()).filter(r => r.k.startsWith('rescate-')); const out = []; for (const r of L) out.push(await TMStore.leerRescate(r.k)); return out; })()")
    o1raw = await B.raw(p3)
    await p3.close()
    esperado_xp = round(S1['xp'] + max(0, O1['xp'] - seed['xp']), 4)
    hex_ok = all(S2['hex'].get(c, 0) == S1['hex'].get(c, 0) + max(0, O1['hex'].get(c, 0) - seed['hex'].get(c, 0)) for c in set(S1['hex']) | set(O1['hex']))
    esperado_km = S1.get('km', 0) + max(0, O1.get('km', 0) - seed.get('km', 0))
    # 4) se vuelve a abrir: no pregunta otra vez ni suma dos veces
    p4 = await ctx.new_page(); p4.errores = []; await B.abrir(p4, cerrar_ventanas=False)
    av4 = await B.avisos_ventana(p4); await B.cerrar_ventanas(p4); S4 = await B.S(p4); await p4.close()
    # 5) la versión publicada vuelve a caminar: solo se suma lo nuevo desde la última vez (copia de referencia)
    po2 = await ctx.new_page(); await po2.goto(B.base + 'old/index.html'); await po2.wait_for_timeout(6000); await B.cerrar_ventanas(po2)
    await B.paseo(po2, ln=-3.58); await B.salir_de_la_app(po2); await po2.wait_for_timeout(500)
    O2 = json.loads(await B.raw(po2)); await po2.close()
    p5 = await ctx.new_page(); p5.errores = []; await B.abrir(p5, cerrar_ventanas=False)
    await B.ventana_con(p5, 'Progreso de una versión anterior'); await B.boton(p5, 'Añadirlo a mi progreso'); await p5.wait_for_timeout(1500)
    await B.cerrar_ventanas(p5); S5 = await B.S(p5); await B.guardar_ya(p5); await p5.close()
    esperado_xp5 = round(S4['xp'] + max(0, O2['xp'] - O1['xp']), 4)
    # 6) «Guardarlo aparte»: no cambia el progreso y no vuelve a preguntar
    po3 = await ctx.new_page(); await po3.goto(B.base + 'old/index.html'); await po3.wait_for_timeout(6000); await B.cerrar_ventanas(po3)
    await B.paseo(po3, ln=-3.56); await B.salir_de_la_app(po3); await po3.wait_for_timeout(500)
    O3raw = await B.raw(po3); await po3.close()
    p6 = await ctx.new_page(); p6.errores = []; await B.abrir(p6, cerrar_ventanas=False)
    await B.ventana_con(p6, 'Progreso de una versión anterior'); await B.boton(p6, 'Guardarlo aparte'); await p6.wait_for_timeout(1200)
    await B.cerrar_ventanas(p6); S6 = await B.S(p6); await B.guardar_ya(p6)
    resc6 = await p6.evaluate("(async () => { const L = (await TMStore.listarRescates()).filter(r => r.k.startsWith('rescate-')); const out = []; for (const r of L) out.push(await TMStore.leerRescate(r.k)); return out; })()")
    await p6.close()
    p7 = await ctx.new_page(); p7.errores = []; await B.abrir(p7, cerrar_ventanas=False)
    av7 = await B.avisos_ventana(p7); await B.cerrar_ventanas(p7); S7 = await B.S(p7)
    # 7) con las dos abiertas a la vez: aviso al momento (evento «storage»)
    po4 = await ctx.new_page(); await po4.goto(B.base + 'old/index.html'); await po4.wait_for_timeout(6000); await B.cerrar_ventanas(po4)
    await B.paseo(po4, ln=-3.54); await B.salir_de_la_app(po4); await p7.wait_for_timeout(1500)
    av7b = await B.avisos_ventana(p7)
    await ctx.close()
    ver = lambda L: [a for a in L if 'versión anterior' in a]
    return [
        C('Avisa de los cambios de la otra versión', '«Progreso de una versión anterior» con lo que trae', vent[:200], 'Progreso de una versión anterior' in vent and 'hexágonos nuevos' in vent),
        C('Antes de añadir, guarda aparte lo de la otra versión', 'Copia de rescate idéntica a youmap-v1', f"{len(resc)} copias; idéntica: {o1raw in resc}", o1raw in resc),
        C('Añade sin contar dos veces la XP', f"XP {esperado_xp}", f"XP {round(S2['xp'], 4)}", abs(S2['xp'] - esperado_xp) < 1e-6),
        C('Añade sin contar dos veces los km', f"{round(esperado_km, 4)} km", f"{round(S2.get('km', 0), 4)} km", abs(S2.get('km', 0) - esperado_km) < 1e-6),
        C('Hexágonos: solo las visitas nuevas de la otra versión', 'Cada hexágono = mío + (antiguo - referencia)', 'coinciden' if hex_ok else 'no coinciden', hex_ok),
        C('Queda guardado de verdad', 'Lo guardado = memoria', f"guardado XP {G2 and G2.get('xp')}; memoria {S2['xp']}", G2 and abs(G2['xp'] - S2['xp']) < 1e-6 and len(G2['hex']) == len(S2['hex'])),
        C('Lo confirma con lo añadido', '«Progreso añadido»', vent2[:120], 'Progreso añadido' in vent2),
        C('Al volver a abrir no pregunta ni suma otra vez', 'Sin aviso; misma XP', f"avisos {ver(av4)}; XP {S4['xp']} / {S2['xp']}", not ver(av4) and abs(S4['xp'] - S2['xp']) < 1e-6),
        C('Segunda vez: solo se suma lo nuevo de la otra versión', f"XP {esperado_xp5}", f"XP {round(S5['xp'], 4)}", abs(S5['xp'] - esperado_xp5) < 1e-6),
        C('«Guardarlo aparte»: progreso igual y copia guardada', 'Misma XP; rescate idéntico', f"XP {S6['xp']} / {S5['xp']}; rescate: {O3raw in resc6}", abs(S6['xp'] - S5['xp']) < 1e-6 and O3raw in resc6),
        C('Tras guardarlo aparte no vuelve a preguntar', 'Sin aviso; misma XP', f"avisos {ver(av7)}; XP {S7['xp']}", not ver(av7) and abs(S7['xp'] - S6['xp']) < 1e-6),
        C('Con las dos abiertas, avisa al momento', 'Aviso en la pestaña de esta versión', str(ver(av7b))[:120], bool(ver(av7b))),
    ], {'xp': {'semilla': seed['xp'], 'esta1': S1['xp'], 'antigua1': O1['xp'], 'tras_anadir': S2['xp'], 'antigua2': O2['xp'], 'tras_anadir2': S5['xp']}}

async def _copia_actual_rota(B, como):
    """iPhone (imitación): la copia vigente queda vacía o desaparece. Antes (X5) se perdía el diario: XP 100 → 0."""
    ctx, pg = await B.contexto(nativo=True, datos={CLAVE: B.semilla})
    await B.abrir(pg); await pg.wait_for_timeout(800)
    otro = json.loads(B.semilla); otro['name'] = 'Con diario'; otro['xp'] = 100
    await B.cargar_estado(pg, json.dumps(otro)); await B.esperar_gen(pg, 2)
    await pg.evaluate("(async () => { const S = TMStore._S; for (let i = 0; i < 5; i++) { S.xp += 20; S.name = 'Ñandú ' + i + ' 🌍'; await TMStore.guardar(S); } })()")
    await B.guardar_ya(pg); mem = await B.S(pg); cur = await B.tm(pg, 'T._cur')
    js = {'vacia': "L => { window.__fsMem['copia-' + L + '.tm'] = ''; }",
          'falta': "L => { delete window.__fsMem['copia-' + L + '.tm']; }",
          'vacia_sin_diario': "L => { window.__fsMem['copia-' + L + '.tm'] = ''; window.__fsMem['diario-A.tm'] = ''; window.__fsMem['diario-B.tm'] = ''; }"}[como]
    await pg.evaluate(js, cur)
    await pg.evaluate("(async () => { const d = await new Promise(ok => { const r = indexedDB.open('mock-fs-iphone', 1); r.onsuccess = () => ok(r.result); }); await new Promise(ok => { const t = d.transaction('f', 'readwrite'); const s = t.objectStore('f'); s.clear(); for (const k in window.__fsMem) s.put(window.__fsMem[k], k); t.oncomplete = ok; }); })()")
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2, cerrar_ventanas=False)
    bt = await B.boot(pg2); vent = await B.ventana(pg2); await B.cerrar_ventanas(pg2)
    mem2 = await B.S(pg2)
    await B.guardar_ya(pg2)
    pg3 = await B.cierre_forzoso(ctx, pg2); await B.abrir(pg3, cerrar_ventanas=False)
    av3 = [a for a in await B.avisos_ventana(pg3) if 'recuperado' in a]; await B.cerrar_ventanas(pg3); mem3 = await B.S(pg3)
    await ctx.close()
    return mem, mem2, mem3, bt, vent, av3

async def x5_copia_vacia(B):
    mem, mem2, mem3, bt, vent, av3 = await _copia_actual_rota(B, 'vacia')
    return [
        C('Copia vigente vacía: se recupera TODO (copia anterior + diarios)', f"XP {mem['xp']}, «{mem['name']}»", f"XP {mem2['xp']}, «{mem2['name']}»", mem2['xp'] == mem['xp'] and mem2['name'] == mem['name'] and len(mem2['hex']) == len(mem['hex'])),
        C('No se trata como «nunca existió»: avisa', 'Aviso «Tu progreso se ha recuperado» (integridad demostrada)', f"{bt}; «{vent[:90]}»", bt['recuperado'] == 'recuperada' and 'se ha recuperado' in vent and 'puede faltar' not in vent),
        C('Reparada: al volver a abrir, sin avisos y con todo', f"XP {mem['xp']}", f"XP {mem3['xp']}; avisos {av3}", mem3['xp'] == mem['xp'] and not av3),
    ], {}

async def h4_copia_desaparecida(B):
    mem, mem2, mem3, bt, vent, av3 = await _copia_actual_rota(B, 'falta')
    return [
        C('Copia vigente desaparecida: se recupera todo', f"XP {mem['xp']}, «{mem['name']}»", f"XP {mem2['xp']}, «{mem2['name']}»", mem2['xp'] == mem['xp'] and mem2['name'] == mem['name']),
        C('Avisa de la recuperación', 'integridad «recuperada»', str(bt), bt['recuperado'] == 'recuperada' and 'se ha recuperado' in vent),
        C('Reparada al volver a abrir', f"XP {mem['xp']}", f"XP {mem3['xp']}; avisos {av3}", mem3['xp'] == mem['xp'] and not av3),
    ], {}

async def h4_sin_pruebas(B):
    mem, mem2, mem3, bt, vent, av3 = await _copia_actual_rota(B, 'vacia_sin_diario')
    return [
        C('Copia vigente vacía y sin diarios: no empieza de cero', 'Progreso de la copia anterior, no vacío', f"{len(mem2['hex'])} hexágonos; XP {mem2['xp']}", len(mem2['hex']) > 0),
        C('Avisa de que no se puede demostrar que esté completo', '«puede faltar algo» (integridad dudosa)', f"{bt}; «{vent[:100]}»", bt['recuperado'] == 'dudosa' and 'puede faltar' in vent),
    ], {}

async def x6_lectura_pasajera(B):
    """X6/H9: la copia más nueva no se puede leer en ese momento. Antes: «recuperado» engañoso; ahora: bloqueo de lectura."""
    ctx, pg = await B.contexto(tg=True, datos={CLAVE: B.semilla})
    await B.abrir(pg); await B.paseo(pg); await B.guardar_ya(pg); mem = await B.S(pg)
    await B.poner(pg, '__fallarLectura', json.dumps({'copias.get': 1}))
    v0 = await B.volcado(pg)
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2, cerrar_ventanas=False)
    bt = await B.boot(pg2); vent = await B.ventana(pg2); await B.cerrar_ventanas(pg2)
    await B.salir_de_la_app(pg2); v1 = await B.volcado(pg2)
    resc = await pg2.evaluate("window.__rescates()")
    pg3 = await B.cierre_forzoso(ctx, pg2); await B.abrir(pg3, cerrar_ventanas=False)
    bt3 = await B.boot(pg3); av3 = await B.avisos_ventana(pg3); await B.cerrar_ventanas(pg3); mem3 = await B.S(pg3)
    await ctx.close()
    return [
        C('Un error pasajero no se confunde con daño', 'lock «lectura», sin «recuperado»', str(bt), bt['lock'] == 'lectura' and not bt['recuperado']),
        C('Mensaje de error pasajero, no de daño', '«Ahora mismo no se pueden leer tus datos»', vent[:100], 'Ahora mismo no se pueden leer' in vent and 'dañad' not in vent),
        C('No repara ni rescata nada', 'Almacén idéntico; 0 rescates', f"{'idéntico' if v0 == v1 else 'cambiado'}; rescates {resc}", v0 == v1 and not resc),
        C('Al reintentar, normal y completo', f"{len(mem['hex'])} hexágonos, sin avisos de recuperación", f"{len(mem3['hex'])}; {bt3}; {[a for a in av3 if 'recuper' in a]}", len(mem3['hex']) == len(mem['hex']) and not bt3['lock'] and not bt3['recuperado']),
    ], {}

async def x7_migracion_tiempos(B):
    """X7: cronología de la migración (marcas de cada paso, sin temporizadores)."""
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla})
    await B.abrir(pg)
    marcas = await pg.evaluate("window.__marcas")
    modo = await B.tm(pg, '[T.modo, T.motor]')
    await ctx.close()
    pasos = [m[0] for m in marcas]
    return [C('La migración pasa por todos sus pasos en orden', 'mig-tras-copia → mig-tras-base → mig-tras-vaciar → mig-tras-meta',
              ' → '.join(pasos), pasos[:4] == ['mig-tras-copia', 'mig-tras-base', 'mig-tras-vaciar', 'mig-tras-meta'] and modo == ['nuevo', 'idb'])], {'marcas_ms': marcas}

# ==============================================================================================================
# Cortes en puntos exactos
# ==============================================================================================================
async def cortes_migracion(B):
    """Se mata la app justo después de cada paso de la migración. Al volver a abrir: migrada, completa y youmap-v1 intacto."""
    out = []
    seed = json.loads(B.semilla)
    # referencia: la misma migración sin cortes, y volver a abrir (la app suma por su cuenta medallas del arranque)
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla}); await B.abrir(pg)
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2); REF = await B.texto_almacen(pg2); await ctx.close()
    for paso in ['mig-tras-copia', 'mig-tras-base', 'mig-tras-vaciar', 'mig-tras-meta']:
        ctx, pg = await B.contexto(gancho_mig=paso, datos={CLAVE: B.semilla})
        await pg.goto(B.base + 'index.html')
        llego = await B.esperar(pg, "window.__llego", 30)
        pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2, cerrar_ventanas=False)
        bt = await B.boot(pg2); await B.cerrar_ventanas(pg2)
        G = await B.texto_almacen(pg2); raw = await B.raw(pg2)
        await ctx.close()
        ok = llego and bt['modo'] == 'nuevo' and not bt['lock'] and G and G['hex'] == seed['hex'] and suma_xp(G) == suma_xp(REF) and set(seed['ci']) <= set(G.get('ci') or {}) and raw == B.semilla
        out.append(C(f'Corte justo tras «{paso}»', 'Migrada al volver a abrir; hexágonos idénticos y XP igual que sin cortes; youmap-v1 intacto',
                     f"llegó {bool(llego)}; {bt}; hexágonos {G and len(G['hex'])}/{len(seed['hex'])}; XP {G and G.get('xp')} (sin cortes {REF and REF.get('xp')}); youmap-v1 {'intacto' if raw == B.semilla else 'cambiado'}", ok))
    return out, {}

# Escrituras del almacén que fallan mientras la marca «__migFalla» esté puesta
JS_MIG_FALLA = r"""
(() => { const p = IDBObjectStore.prototype.put; IDBObjectStore.prototype.put = function (...a) {
  if (localStorage.getItem('__migFalla') === '1' && this.name === 'copias') throw new DOMException('The quota has been exceeded.', 'QuotaExceededError'); return p.apply(this, a); }; })();
"""
JS_VE = """(() => { const v = document.querySelector('#modal.open #mbox'), s = document.querySelector('#savebar');
  return { ventana: v ? v.innerText.replace(/\\s+/g, ' ') : '', barra: s ? s.innerText.replace(/\\s+/g, ' ') : '' }; })()"""

async def aviso_migracion(B):
    """La migración falla: la app sigue con youmap-v1 y lo DICE; al arreglarse, migra y deja de avisar."""
    out, seed = [], json.loads(B.semilla)
    pulsar = "t => [...document.querySelectorAll('#modal.open #mbox [data-m]')].find(x => x.textContent.trim() === t).click()"
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla, '__migFalla': '1'}, extra=(JS_MIG_FALLA,))
    await B.abrir(pg, cerrar_ventanas=False); await B.esperar(pg, "document.querySelector('#savebar')", 20)
    bt, v = await B.boot(pg), await pg.evaluate(JS_VE); o = json.loads(await B.raw(pg))
    out.append(C('Primer fallo: ventana y barra, con el motivo', 'Modo antiguo sin bloqueo; ventana «falta un paso» con «poco espacio»; barra visible', f'{bt}; {v}',
                 bt['modo'] == 'antiguo' and not bt['lock'] and 'falta un paso' in v['ventana'] and 'poco espacio' in v['ventana'] and 'doble copia' in v['barra']))
    out.append(C('El progreso sigue entero en youmap-v1', f"{len(seed['hex'])} hexágonos", len(o['hex']), o['hex'] == seed['hex']))
    await pg.evaluate(pulsar, 'Entendido'); await pg.wait_for_timeout(600); v = await pg.evaluate(JS_VE)
    out.append(C('«Entendido» quita la ventana y la barra', 'Ninguna', str(v), 'falta un paso' not in v['ventana'] and not v['barra']))
    pg = await B.cierre_forzoso(ctx, pg); await B.abrir(pg, cerrar_ventanas=False); await B.esperar(pg, "document.querySelector('#savebar')", 20); v = await pg.evaluate(JS_VE)
    out.append(C('Segunda apertura con el mismo fallo: solo la barra', 'Barra sí, ventana no', str(v), 'falta un paso' not in v['ventana'] and 'doble copia' in v['barra']))
    await pg.evaluate("document.querySelector('#savebar [data-sv=mig]').click()"); await pg.wait_for_timeout(300); v = await pg.evaluate(JS_VE)
    out.append(C('«Ver» abre la explicación', 'Ventana «falta un paso»', v['ventana'][:80], 'falta un paso' in v['ventana']))
    # se arregla el problema y se pulsa «Reintentar ahora»
    antes = await B.raw(pg); await B.poner(pg, '__migFalla', '0')
    async with pg.expect_navigation(): await pg.evaluate(pulsar, 'Reintentar ahora')
    await B.esperar(pg, "window.__TM_BOOT && document.querySelector('#hud, #nav')", 20); await pg.wait_for_timeout(3000)
    bt, v, G = await B.boot(pg), await pg.evaluate(JS_VE), await B.texto_almacen(pg)
    out.append(C('Arreglado y «Reintentar ahora»: migra entero y no avisa más', f"nuevo; {len(seed['hex'])} hexágonos; sin ventana ni barra", f"{bt}; {G and len(G['hex'])}; {v}",
                 bt['modo'] == 'nuevo' and not bt['lock'] and G and G['hex'] == seed['hex'] and 'falta un paso' not in v['ventana'] and not v['barra']))
    out.append(C('youmap-v1 no cambia al migrar', 'Idéntico', 'idéntico' if antes == await B.raw(pg) else 'cambiado', antes == await B.raw(pg)))
    await ctx.close()
    # migración normal y usuario nuevo: ningún aviso
    for nombre, datos in [('Migración normal', {CLAVE: B.semilla}), ('Usuario nuevo', {})]:
        ctx, pg = await B.contexto(datos=datos); await B.abrir(pg, cerrar_ventanas=False); await pg.wait_for_timeout(1500); v = await pg.evaluate(JS_VE); await ctx.close()
        out.append(C(f'{nombre}: sin este aviso', 'Nada', str(v)[:150], 'falta un paso' not in v['ventana'] and not v['barra']))
    # al reintentar, si no se puede guardar lo último, no se recarga
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla, '__migFalla': '1'}, extra=(JS_MIG_FALLA,))
    await B.abrir(pg, cerrar_ventanas=False); await B.esperar(pg, "document.querySelector('#savebar')", 20)
    await pg.evaluate("window.__sigo = 1; const p = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (k === 'youmap-v1') throw new DOMException('x', 'QuotaExceededError'); return p.call(this, k, v); }; 0")
    await pg.evaluate(pulsar, 'Reintentar ahora'); await pg.wait_for_timeout(2000); v = await pg.evaluate(JS_VE)
    out.append(C('Reintentar sin poder guardar: no se recarga y avisa del fallo de guardado', 'Sigue abierta; barra «No se ha podido guardar»', f"sigue {await pg.evaluate('window.__sigo === 1')}; {v['barra']}",
                 await pg.evaluate('window.__sigo === 1') and 'No se ha podido guardar' in v['barra']))
    await ctx.close()
    return out, {}

async def fallo_silencioso(B):
    """youmap-v1 no se escribe y no da error, y el cambio mide lo mismo: se compara el texto entero, así que se detecta."""
    out = []
    pulsar = "t => { const x = [...document.querySelectorAll('#modal.open #mbox [data-m]')].find(x => x.textContent.trim() === t); x && x.click(); }"
    async def ventanas(pg):
        for _ in range(6):
            if not (await pg.evaluate(JS_VE))['ventana']: return
            await pg.evaluate("[...document.querySelectorAll('#modal.open #mbox [data-m]')].pop().click()"); await pg.wait_for_timeout(250)
    async def nombre(pg, x):
        await pg.evaluate("document.querySelector('#nav [data-tab=me]').click()"); await pg.wait_for_timeout(800)
        await pg.evaluate("document.querySelector('[data-a=edit]').click()"); await pg.wait_for_timeout(300)
        await pg.evaluate("x => { document.querySelector('#enm').value = x; document.querySelector('#esave').click(); }", x); await pg.wait_for_timeout(900)
    seed = json.loads(B.semilla); seed['name'] = 'Gasparveraa'; seed = json.dumps(seed, ensure_ascii=False)
    ctx, pg = await B.contexto(datos={CLAVE: seed, '__migFalla': '1'}, extra=(JS_MIG_FALLA,))
    await B.abrir(pg, cerrar_ventanas=False); await B.esperar(pg, "document.querySelector('#savebar')", 20); await pg.wait_for_timeout(500)
    await ventanas(pg); await nombre(pg, 'Gasparveraa')   # un guardado normal antes: lo siguiente que cambia es solo el nombre
    await pg.evaluate("() => { window.__sigo = 1; window.__calla = 1; const p = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (k === 'youmap-v1' && window.__calla) return; return p.call(this, k, v); }; }")
    await nombre(pg, 'Gasparveraz'); v = await pg.evaluate(JS_VE); guardado = json.loads(await B.raw(pg))['name']
    out.append(C('No se escribe nada, sin error y con la misma longitud: se detecta', 'Barra «No se ha podido guardar»; lo guardado sigue con el nombre anterior', f"barra «{v['barra'][:40]}»; guardado «{guardado}»",
                 'No se ha podido guardar' in v['barra'] and guardado == 'Gasparveraa'))
    await pg.evaluate(pulsar, 'Reintentar'); await pg.wait_for_timeout(1200); await ventanas(pg)
    await pg.evaluate("document.querySelector('#nav [data-tab=me]').click()"); await pg.wait_for_timeout(800)
    sigue, tx = await pg.evaluate('window.__sigo === 1'), await pg.evaluate("document.querySelector('#sheetIn').innerText")
    out.append(C('Reintentar mientras falla: ni recarga ni pierde el cambio', 'La app sigue abierta con «Gasparveraz»', f"sigue {sigue}; nombre en pantalla {'nuevo' if 'Gasparveraz' in tx else 'otro'}", sigue and 'Gasparveraz' in tx))
    await pg.evaluate("window.__calla = 0; document.querySelector('#savebar [data-sv=retry]') && document.querySelector('#savebar [data-sv=retry]').click(); 0"); await pg.wait_for_timeout(1500)
    v = await pg.evaluate(JS_VE); guardado = json.loads(await B.raw(pg))['name']
    out.append(C('Cuando vuelve a poder escribir, se guarda y se quita el aviso', '«Gasparveraz» guardado; sin «No se ha podido guardar»', f"guardado «{guardado}»; barra «{v['barra'][:40]}»", guardado == 'Gasparveraz' and 'No se ha podido' not in v['barra']))
    await ctx.close()
    # «Reintentar ahora» de la migración con un cambio pendiente que no se escribe (la ventana ya estaba abierta)
    ctx, pg = await B.contexto(datos={CLAVE: seed, '__migFalla': '1'}, extra=(JS_MIG_FALLA,))
    await B.abrir(pg, cerrar_ventanas=False); await B.esperar(pg, "document.querySelector('#savebar')", 20); await pg.wait_for_timeout(500); await ventanas(pg); await nombre(pg, 'Gasparveraa')
    pg = await B.cierre_forzoso(ctx, pg); await B.abrir(pg, cerrar_ventanas=False); await B.esperar(pg, "document.querySelector('#savebar')", 20); await pg.wait_for_timeout(500); await ventanas(pg)
    await pg.evaluate("document.querySelector('#nav [data-tab=me]').click()"); await pg.wait_for_timeout(800); await pg.evaluate("document.querySelector('[data-a=edit]').click()"); await pg.wait_for_timeout(300)
    await pg.evaluate("""() => { window.__sigo = 1; const p = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (k === 'youmap-v1') return; return p.call(this, k, v); };
      document.querySelector('#savebar [data-sv=mig]').click(); document.querySelector('#enm').value = 'Gasparveraz'; document.querySelector('#eback').click(); }""")
    await pg.evaluate(pulsar, 'Reintentar ahora'); await pg.wait_for_timeout(2500); sigue, v = await pg.evaluate('window.__sigo === 1'), await pg.evaluate(JS_VE)
    out.append(C('«Reintentar ahora» con un cambio de la misma longitud que no se escribe: no recarga', 'Sigue abierta; barra «No se ha podido guardar»', f"sigue {sigue}; barra «{v['barra'][:40]}»", sigue and 'No se ha podido guardar' in v['barra']))
    await ctx.close()
    return out, {}

async def cortes_guardado(B):
    """Se mata la app en cada punto del guardado (diario y copia completa). Nunca se pierde lo que ya estaba guardado
    ni lo que llegó al diario, y no hay avisos falsos."""
    out = []
    casos = [('antes-diario', False, 'antes'), ('tras-diario', False, 'despues'),
             ('antes-diario', True, 'antes'), ('tras-diario', True, 'despues'),
             ('tras-copia', True, 'despues'), ('tras-comprobar', True, 'despues'), ('tras-vaciar', True, 'despues'), ('tras-meta', True, 'despues')]
    for nativo in (False, True):
        for paso, copia, espera in casos:
            ctx, pg = await B.contexto(nativo=nativo, datos={CLAVE: B.semilla})
            await B.abrir(pg); await pg.wait_for_timeout(500)
            await pg.evaluate("(async () => { const S = TMStore._S; S.name = 'Antes ñ'; S.xp = 111; await TMStore.guardar(S); })()")
            await pg.evaluate("p => { TMStore._gancho = x => { if (x === p) { window.__llego = x; return new Promise(() => {}); } }; }", paso)
            await pg.evaluate("c => { const S = TMStore._S; if (c) TMStore._forzar = true; S.name = 'Después 🌍'; S.xp = 222; TMStore.guardar(S); }", copia)
            llego = await B.esperar(pg, "window.__llego", 20)
            if nativo:   # la imitación del iPhone guarda en memoria y la persiste: se espera a que termine lo escrito
                await pg.wait_for_timeout(300)
            pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2, cerrar_ventanas=False)
            bt = await B.boot(pg2); await B.cerrar_ventanas(pg2)
            G = await B.texto_almacen(pg2)
            await ctx.close()
            nombre = G and G.get('name'); xp = G and G.get('xp')
            ok_val = (nombre, xp) == (('Antes ñ', 111) if espera == 'antes' else ('Después 🌍', 222))
            if paso == 'antes-diario' and copia: ok_val = (nombre, xp) in (('Antes ñ', 111), ('Después 🌍', 222))  # la entrada de volcado puede ir antes
            out.append(C(f"{'iPhone (imitación)' if nativo else 'Web'}: corte en «{paso}»{' con copia completa' if copia else ''}",
                         f"Al volver a abrir: estado «{'antes' if espera == 'antes' else 'después'}», sin bloqueo ni aviso de «puede faltar»",
                         f"llegó {bool(llego)}; «{nombre}» XP {xp}; {bt}", llego and ok_val and not bt['lock'] and bt['recuperado'] != 'dudosa'))
    return out, {}

# ==============================================================================================================
# Diarios cortados byte a byte (Unicode) — en el motor, con la imitación que guarda bytes
# ==============================================================================================================
async def h2_unicode_bytes(B):
    ctx = await B.b.new_context(); await ctx.route('**/*', B._solo_local)
    await ctx.add_init_script(JS_FS_BYTES)
    pg = await ctx.new_page()
    await pg.goto(B.base + 'licenses/fflate.txt')
    seed = json.loads(B.semilla); seed['name'] = 'José Ñandú 🌍'
    await pg.evaluate("t => localStorage.setItem('youmap-v1', t)", json.dumps(seed, ensure_ascii=False))
    await pg.add_script_tag(url=B.base + 'lib/almacen.js')
    r = await pg.evaluate(r"""(async () => {
      const T = window.TMStore, P = window.__fs, enc = new TextEncoder(), dec = new TextDecoder();
      const o = await T.abrir(); if (o.lock || T.motor !== 'nativo') return { error: 'no abre: ' + JSON.stringify([o.lock, T.motor]) };
      let S = o.S; T.vincular(S);
      const nombres = [];
      for (let i = 1; i <= 6; i++) { S.name = ['Ñ', 'é', '🌍', 'ü', '👩‍👩‍👧', 'ç'][i - 1] + ' paso ' + i + ' añadido'; S.xp = 1000 + i; nombres.push([S.name, S.xp]);
        T.vincular && 0; if (!(await T.guardar(S, new Set()))) return { error: 'no guarda ' + i }; }
      const cur = T._cur, J = 'diario-' + cur + '.tm', full = P.F[J];
      const meta = JSON.parse(dec.decode(P.F['estado.tm']));
      const lineas = dec.decode(full).split('\n').filter(x => x);
      // (a) se corta el diario en CADA byte: siempre se lee, y vale lo de la última línea completa
      let malos = [], probados = 0;
      for (let k = 0; k <= full.length; k++) {
        const F = Object.assign({}, P.F); F[J] = full.slice(0, k);
        const m = T._probar.motorNativo(window.__crearFS(F)); let r;
        try { r = await T._probar.leerAlmacen(m, meta); } catch (e) { malos.push([k, 'lanza ' + e.message]); continue; }
        if (!r.S) { malos.push([k, 'sin estado']); continue; }
        const txt = dec.decode(full.slice(0, k)); const comp = txt.split('\n').filter(x => x);   // una última línea sin salto pero entera y con su suma, vale
        const ents = T._probar.entradasDe(comp).ents.filter(e => e.c && e.c.name);
        const esp = ents.length ? JSON.parse(ents[ents.length - 1].c.name) : 'José Ñandú 🌍';
        if (r.S.name !== esp) malos.push([k, r.S.name + ' ≠ ' + esp]);
        probados++;
      }
      // (b) líneas con UTF-8 crudo (como las escribía la etapa 2) cortadas en cada byte, con una línea buena detrás
      const ult = T._probar.entradasDe(lineas).ents.pop();
      const linea = (s, nombre) => { const e = Object.assign({}, ult); delete e._len; e.s = s; e.c = { name: JSON.stringify(nombre) }; delete e.x; delete e.d; delete e.f; const js = JSON.stringify(e); return T.suma(js) + ' ' + js; };
      const l1 = linea(ult.s + 1, 'Línea 1 ñ'), l2 = linea(ult.s + 2, 'Línea 2 👩‍👩‍👧 é'), l3 = linea(ult.s + 3, 'Línea 3 ü');
      const b2 = enc.encode(l2); let malosB = [], probB = 0;
      for (let k = 0; k < b2.length; k++) {
        const cuerpo = new Uint8Array([...full, ...enc.encode('\n' + l1 + '\n'), ...b2.slice(0, k), ...enc.encode('\n' + l3 + '\n')]);
        const F = Object.assign({}, P.F); F[J] = cuerpo;
        const m = T._probar.motorNativo(window.__crearFS(F)); let r;
        try { r = await T._probar.leerAlmacen(m, meta); } catch (e) { malosB.push([k, 'lanza ' + e.message]); continue; }
        probB++;
        if (!r.S || r.S.name !== 'Línea 3 ü' || r.integridad !== 'dudosa') malosB.push([k, r.S && r.S.name, r.integridad]);
      }
      // (c) línea intacta con UTF-8 crudo: se lee bien
      const F = Object.assign({}, P.F); F[J] = new Uint8Array([...full, ...enc.encode('\n' + l1 + '\n' + l2 + '\n')]);
      const rc = await T._probar.leerAlmacen(T._probar.motorNativo(window.__crearFS(F)), meta);
      return { bytes: full.length, lineas: lineas.length, ascii: [...full].every(x => x < 128), probados, malos: malos.slice(0, 5), nmalos: malos.length,
               bytesL2: b2.length, probB, malosB: malosB.slice(0, 5), nmalosB: malosB.length, intacta: rc.S && rc.S.name, final: S.name };
    })()""")
    await ctx.close()
    if r.get('error'): return [C('Preparación', '-', r['error'], False)], {}
    return [
        C('Las líneas nuevas del diario solo llevan caracteres ASCII (ñ y emoji escapados)', 'Todo ASCII', 'sí' if r['ascii'] else 'no', r['ascii']),
        C(f"Diario cortado en cada uno de sus {r['bytes'] + 1} puntos de corte", 'Siempre se lee; vale la última línea completa', f"{r['probados']} lecturas correctas; {r['nmalos']} mal {r['malos']}", r['nmalos'] == 0 and r['probados'] == r['bytes'] + 1),
        C(f"Línea con UTF-8 sin escapar (etapa 2) rota en cada uno de sus {r['bytesL2']} bytes, en medio del diario", 'Se lee; se salta solo esa línea; la de detrás vale; aviso «puede faltar»',
          f"{r['probB']} lecturas; {r['nmalosB']} mal {r['malosB']}", r['nmalosB'] == 0 and r['probB'] == r['bytesL2']),
        C('Una línea UTF-8 sin escapar intacta se sigue leyendo (compatibilidad con la etapa 2)', '«Línea 2 👩‍👩‍👧 é»', str(r['intacta']), r['intacta'] == 'Línea 2 👩‍👩‍👧 é'),
    ], {k: r[k] for k in ('bytes', 'lineas', 'final')}

# ==============================================================================================================
# Otras correcciones
# ==============================================================================================================
async def h11_reparacion_fallida(B):
    """H11/H17: copia vigente dañada; al repararla falla la escritura y la app muere. Al volver: sigue todo, y lo dañado se guardó aparte."""
    ctx, pg = await B.contexto(tg=True, datos={CLAVE: B.semilla})
    await B.abrir(pg); await pg.wait_for_timeout(500)
    otro = json.loads(B.semilla); otro['name'] = 'Dos copias'
    await B.cargar_estado(pg, json.dumps(otro)); await B.esperar_gen(pg, 2)
    await B.paseo(pg); await B.guardar_ya(pg)
    cur = await B.tm(pg, 'T._cur')
    await pg.evaluate("L => window.__danar(L, 'core')", cur)
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2)
    await pg2.evaluate("window.__fallar = {copias: 'QuotaExceededError'}")
    await B.paseo(pg2, ln=-3.62); await B.guardar_ya(pg2); mem = await B.S(pg2)
    pg3 = await B.cierre_forzoso(ctx, pg2); await B.abrir(pg3, cerrar_ventanas=False)
    bt = await B.boot(pg3); await B.cerrar_ventanas(pg3); mem3 = await B.S(pg3)
    await B.guardar_ya(pg3)
    resc = await pg3.evaluate("window.__rescates()"); a = await B.almacen(pg3)
    pg4 = await B.cierre_forzoso(ctx, pg3); await B.abrir(pg4, cerrar_ventanas=False)
    bt4 = await B.boot(pg4); await B.cerrar_ventanas(pg4); mem4 = await B.S(pg4)
    await ctx.close()
    return [
        C('Tras la reparación fallida no se pierde nada', f"{len(mem['hex'])} hexágonos", f"{len(mem3['hex'])}; {bt}", len(mem3['hex']) == len(mem['hex']) and not bt['lock']),
        C('Lo dañado se guardó aparte antes de repararlo (H17)', 'Al menos 1 rescate automático; como mucho 2', str(resc), 1 <= len(resc) <= 2),
        C('Reparada de verdad cuando se puede escribir', 'Las dos copias válidas; sin avisos al abrir', f"copias {a['copias']}; {bt4}", all(c and not c.get('err') for c in a['copias'].values()) and not bt4['recuperado'] and len(mem4['hex']) == len(mem['hex'])),
    ], {}

async def h12_rescates(B):
    """H12: límite de copias de rescate; nada se borra solo; solo se borran rescates, y a mano."""
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla})
    await B.abrir(pg)
    r = await pg.evaluate("""(async () => { const ks = []; for (let i = 0; i < 6; i++) { ks.push(await TMStore.guardarRescate('copia ñ 🌍 ' + i)); await new Promise(r => setTimeout(r, 5)); }
      const lista = (await TMStore.listarRescates()).map(x => x.k); let base = 'no lanza'; const b = lista.find(k => k.startsWith('base-'));
      try { await TMStore.borrarRescate(b || 'base-x'); } catch (e) { base = 'lanza'; }
      let otra = 'no lanza'; try { await TMStore.borrarRescate('copia-A'); } catch (e) { otra = 'lanza'; }
      return { ks, motivo: TMStore.motivo, lista, base, otra }; })()""")
    resc = [k for k in r['lista'] if k.startswith('rescate-')]
    # la pantalla de Ajustes las muestra y deja borrar una, con confirmación
    await B.pestana(pg, 'me'); await pg.evaluate("document.querySelector('[data-a=rescates]').click()"); await pg.wait_for_timeout(600)
    v = await B.ventana(pg); n_items = await pg.evaluate("document.querySelectorAll('#mbox [data-resc-b]').length")
    await pg.click('#mbox [data-resc-b]'); await pg.wait_for_timeout(400); vconf = await B.ventana(pg)
    await B.boton(pg, 'Borrar'); await pg.wait_for_timeout(600)
    despues = [x['k'] for x in await pg.evaluate("TMStore.listarRescates()") if x['k'].startswith('rescate-')]
    # con el límite lleno, «Recuperar» de un dato dañado pide guardar un archivo (no borra nada)
    await ctx.close()
    return [
        C('Se guardan hasta 5 rescates y el sexto se rechaza', '5 guardados; el 6.º vacío con motivo «limite»', f"{[bool(k) for k in r['ks']]}; motivo {r['motivo']}", sum(bool(k) for k in r['ks']) == 5 and not r['ks'][5] and r['motivo'] == 'limite'),
        C('No se borra ninguno automáticamente', '5 rescates', str(len(resc)), len(resc) == 5),
        C('Solo se pueden borrar rescates', 'Borrar la copia de referencia o una copia normal lanza error', f"base: {r['base']}; copia: {r['otra']}", r['base'] == 'lanza' and r['otra'] == 'lanza'),
        C('Ajustes los muestra', '«Copias de rescate» con 5', f"{v[:40]}…; {n_items} con botón Borrar", 'Copias de rescate' in v and n_items == 5),
        C('Borrar pide confirmación y borra solo esa', 'Confirmación; quedan 4', f"«{vconf[:40]}»; quedan {len(despues)}", '¿Borrar esta copia de rescate?' in vconf and len(despues) == 4),
    ], {}

async def h14_idb_no_abre(B):
    """H14: la base de datos existe pero no se puede abrir. Antes: se seguía con youmap-v1 (progreso viejo)."""
    ctx, pg = await B.contexto(tg=True, datos={CLAVE: B.semilla})
    await B.abrir(pg); await B.paseo(pg); await B.guardar_ya(pg); mem = await B.S(pg)
    await B.poner(pg, '__fallarLectura', json.dumps({'abrirIDB': 1}))
    raw0 = await B.raw(pg)
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2, cerrar_ventanas=False)
    bt = await B.boot(pg2); vent = await B.ventana(pg2); await B.cerrar_ventanas(pg2)
    await B.paseo(pg2, ln=-3.62); await B.salir_de_la_app(pg2); raw1 = await B.raw(pg2)
    pg3 = await B.cierre_forzoso(ctx, pg2); await B.abrir(pg3); mem3 = await B.S(pg3)
    await ctx.close()
    return [
        C('No sigue con el progreso viejo de youmap-v1', 'lock «lectura»', str(bt), bt['lock'] == 'lectura'),
        C('Lo explica', '«Ahora mismo no se pueden leer tus datos»', vent[:80], 'Ahora mismo no se pueden leer' in vent),
        C('No escribe en youmap-v1', 'youmap-v1 igual', 'igual' if raw0 == raw1 else 'cambiado', raw0 == raw1),
        C('Al reintentar, todo', f"{len(mem['hex'])} hexágonos", str(len(mem3['hex'])), len(mem3['hex']) == len(mem['hex'])),
    ], {}

async def h8_tarea_fondo(B):
    """H8: código Swift: el guardado pide tiempo a iOS (tarea en segundo plano) y escribe en una cola."""
    src = open(os.path.join(b.RAIZ, 'app/ios/App/App/TraceStore.swift'), encoding='utf-8').read()
    return [
        C('Cada escritura pide tiempo en segundo plano', 'beginBackgroundTask y endBackgroundTask', 'sí' if 'beginBackgroundTask' in src and 'endBackgroundTask' in src else 'no', 'beginBackgroundTask' in src and 'endBackgroundTask' in src),
        C('Se fuerza al disco con F_FULLFSYNC', 'fcntl F_FULLFSYNC con respaldo fsync', 'sí' if 'F_FULLFSYNC' in src and 'fsync(' in src else 'no', 'F_FULLFSYNC' in src and 'fsync(' in src),
        C('Pendiente de iPhone real', 'Probar en un iPhone: guardar y suspender la app al momento', 'no se puede comprobar aquí', True),
    ], {}


# ==============================================================================================================
# Segunda auditoría (N1–N6): casos encontrados por la auditoría independiente, en el motor con la imitación por bytes
# ==============================================================================================================
JS_REABRIR = r"""
window.__reabrir = async function () {
  await new Promise((ok, ko) => { const s = document.createElement('script'); s.src = '/lib/almacen.js?r=' + Math.random(); s.onload = ok; s.onerror = ko; document.head.append(s); });
  return await TMStore.abrir();
};
window.__empezar = async function (semilla) {
  for (const k of Object.keys(window.__fs.F)) delete window.__fs.F[k];
  localStorage.clear(); localStorage.setItem('youmap-v1', semilla);
  return await window.__reabrir();
};
"""

async def _motor_pagina(B):
    ctx = await B.b.new_context(); await ctx.route('**/*', B._solo_local)
    await ctx.add_init_script(JS_FS_BYTES); await ctx.add_init_script(JS_REABRIR)
    pg = await ctx.new_page(); await pg.goto(B.base + 'licenses/fflate.txt')
    return ctx, pg

async def n_segunda_auditoria(B):
    ctx, pg = await _motor_pagina(B)
    r = await pg.evaluate(r"""async (semilla) => {
      const enc = new TextEncoder(), F = () => window.__fs.F, out = {};
      const info = o => ({ lock: o.lock || '', integridad: o.integridad || '', recuperado: !!o.recuperado, name: o.S && o.S.name, xp: o.S && o.S.xp });
      // N1: las dos copias dañadas, el usuario recupera, sigue guardando y vuelve a abrir
      let o = await window.__empezar(semilla), S = o.S;
      for (let i = 1; i <= 5; i++) { S.name = 'Ana ' + i; S.xp = 100 * i; await TMStore.guardar(S); }
      TMStore._forzar = true; S.xp = 600; await TMStore.guardar(S);
      S.name = 'Ana 7'; S.xp = 700; await TMStore.guardar(S);
      F()['copia-A.tm'] = enc.encode('basura'); F()['copia-B.tm'] = enc.encode('basura 2');
      o = await window.__reabrir(); out.n1_bloqueo = o.lock;
      const N = { name: 'Nuevo', xp: 30, hex: {}, v: 4 };
      out.n1_guarda = await TMStore.guardar(N);
      N.name = 'Nuevo 3'; N.xp = 33; out.n1_guarda2 = await TMStore.guardar(N);
      out.n1 = info(await window.__reabrir());
      // N2: el diario sí se escribe pero la llamada falla; el reintento lleva el mismo número
      o = await window.__empezar(semilla); S = o.S;
      S.name = 'Antes'; S.xp = 100; await TMStore.guardar(S);
      const ap = window.__fs.append; let una = true;
      window.__fs.append = async function (a) { const r = await ap.call(this, a); if (una) { una = false; throw new Error('Simulación: escrito pero con error'); } return r; };
      S.name = 'Uno'; out.n2_primero = await TMStore.guardar(S);
      S.xp = 150; out.n2_reintento = await TMStore.guardar(S);
      window.__fs.append = ap;
      out.n2 = info(await window.__reabrir());
      // N4: línea cortada al final (la app muere a mitad) y después se sigue guardando
      o = await window.__empezar(semilla); S = o.S;
      S.name = 'Cuatro'; S.xp = 400; await TMStore.guardar(S);
      window.__fs.append = async function (a) { const b = enc.encode(a.data).slice(0, 20), v = new Uint8Array((F()[a.name] || new Uint8Array(0)).length + b.length); v.set(F()[a.name] || new Uint8Array(0)); v.set(b, v.length - b.length); F()[a.name] = v; throw new Error('Simulación: la app muere'); };
      S.name = 'Cortado'; await TMStore.guardar(S); window.__fs.append = ap;
      o = await window.__reabrir(); out.n4_tras_corte = info(o); S = o.S;
      S.name = 'Después'; S.xp = 450; await TMStore.guardar(S); S.xp = 460; await TMStore.guardar(S);
      out.n4 = info(await window.__reabrir());
      out.n4_otra_vez = info(await window.__reabrir());
      // N5: desaparecen la copia más nueva y su diario
      o = await window.__empezar(semilla); S = o.S;
      S.xp = 200; await TMStore.guardar(S); TMStore._forzar = true; S.xp = 300; await TMStore.guardar(S);
      S.xp = 500; await TMStore.guardar(S);
      const cur5 = TMStore._cur; delete F()['copia-' + cur5 + '.tm']; delete F()['diario-' + cur5 + '.tm'];
      out.n5 = info(await window.__reabrir());
      // N6: desaparece el diario de la copia vigente
      o = await window.__empezar(semilla); S = o.S;
      S.xp = 100; await TMStore.guardar(S); S.xp = 350; await TMStore.guardar(S);
      delete F()['diario-' + TMStore._cur + '.tm'];
      out.n6 = info(await window.__reabrir());
      // P1: usuario nuevo, la app muere justo después de escribir su primera copia (y en la segunda)
      for (const k of Object.keys(window.__fs.F)) delete window.__fs.F[k]; localStorage.clear();
      o = await window.__reabrir(); const NU = { name: 'Nueva', xp: 5, hex: {}, v: 4 };
      TMStore._gancho = n => { if (n === 'tras-copia') throw new Error('Simulación: la app muere'); };
      await TMStore.guardar(NU); TMStore._gancho = null;
      out.p1a = info(await window.__reabrir()); S = TMStore._S || NU;
      const S2 = Object.assign({}, out.p1a.name ? (await TMStore.leerGuardado(), JSON.parse(await TMStore.leerGuardado())) : NU); S2.xp = 9;
      TMStore._gancho = n => { if (n === 'tras-copia') throw new Error('Simulación: la app muere'); };
      TMStore._forzar = true; await TMStore.guardar(S2); TMStore._gancho = null;
      out.p1b = info(await window.__reabrir());
      // P5: se añade lo de la versión anterior pero el guardado falla: no se vuelve a ofrecer ni se suma dos veces
      o = await window.__empezar(semilla); S = o.S; const xp0 = S.xp, sem = JSON.parse(semilla);
      const v1 = Object.assign({}, sem, { xp: sem.xp + 200 }); localStorage.setItem('youmap-v1', JSON.stringify(v1));
      let a = await TMStore.revisarAntiguo(); let mz = TMStore.mezclarAntiguo(S, a.S, a.base); S = mz.S; TMStore.marcarAntiguo(a.hash, a.raw);
      const apA = window.__fs.append, putA = window.__fs.put;
      window.__fs.append = async () => { throw new Error('Simulación: sin espacio'); }; window.__fs.put = async () => { throw new Error('Simulación: sin espacio'); };
      out.p5_guarda = await TMStore.guardar(S);
      out.p5_otra = !!(await TMStore.revisarAntiguo());
      const v2 = Object.assign({}, sem, { xp: sem.xp + 300 }); localStorage.setItem('youmap-v1', JSON.stringify(v2));
      a = await TMStore.revisarAntiguo(); mz = TMStore.mezclarAntiguo(S, a.S, a.base); S = mz.S; TMStore.marcarAntiguo(a.hash, a.raw);
      window.__fs.append = apA; window.__fs.put = putA;
      out.p5_guarda2 = await TMStore.guardar(S); out.p5_xp = S.xp; out.p5_esperado = xp0 + 300;
      out.p5_reabrir = info(await window.__reabrir()); out.p5_otra2 = !!(await TMStore.revisarAntiguo());
      // control: uso normal con varias copias y reaperturas, sin avisos
      o = await window.__empezar(semilla); S = o.S;
      for (let i = 0; i < 900; i++) { S.xp = 1000 + i; await TMStore.guardar(S); if (i % 300 === 299) { o = await window.__reabrir(); S = o.S; } }
      out.control = info(await window.__reabrir());
      return out;
    }""", B.semilla)
    await ctx.close()
    return [
        C('N1: tras recuperar un almacén con las dos copias dañadas, lo nuevo no se pisa con entradas viejas', '«Nuevo 3», XP 33, sin bloqueo',
          f"{r['n1_bloqueo']} → guardado {r['n1_guarda']}/{r['n1_guarda2']}; al reabrir {r['n1']}", r['n1_bloqueo'] == 'almacen' and r['n1_guarda'] and r['n1_guarda2'] and r['n1']['name'] == 'Nuevo 3' and r['n1']['xp'] == 33 and not r['n1']['lock']),
        C('N2: escrito pero con error y reintento con el mismo número: no se pierde nada', '«Uno», XP 150, sin avisos',
          f"primero {r['n2_primero']}, reintento {r['n2_reintento']}; al reabrir {r['n2']}", r['n2']['name'] == 'Uno' and r['n2']['xp'] == 150 and not r['n2']['recuperado']),
        C('N4: línea cortada al final y después más guardados: sin avisos falsos', 'Tras el corte: «Cuatro» 400, sin aviso; después «Después» 460, sin aviso, dos veces',
          f"{r['n4_tras_corte']}; {r['n4']}; {r['n4_otra_vez']}", r['n4_tras_corte']['name'] == 'Cuatro' and not r['n4_tras_corte']['recuperado'] and r['n4']['xp'] == 460 and not r['n4']['recuperado'] and not r['n4_otra_vez']['recuperado']),
        C('N5: desaparecen la copia más nueva y su diario: no dice «no falta nada»', 'integridad «dudosa»', str(r['n5']), r['n5']['integridad'] == 'dudosa' and r['n5']['recuperado']),
        C('N6: desaparece el diario de la copia vigente: avisa', 'integridad «dudosa»', str(r['n6']), r['n6']['integridad'] == 'dudosa' and r['n6']['recuperado']),
        C('P1: usuario nuevo, la app muere justo tras su primera y su segunda copia: sin avisos falsos', 'integridad «ok» las dos veces, sin bloqueo',
          f"{r['p1a']}; {r['p1b']}", r['p1a']['integridad'] == 'ok' and not r['p1a']['recuperado'] and not r['p1a']['lock'] and r['p1b']['integridad'] == 'ok' and not r['p1b']['recuperado']),
        C('P5: añadido de la versión anterior con el guardado fallando: ni se ofrece otra vez ni se suma dos veces', f"no se vuelve a ofrecer; XP {r['p5_esperado']} al guardar y al reabrir",
          f"guardado {r['p5_guarda']}; ofrecido otra vez {r['p5_otra']}; XP {r['p5_xp']}; reabrir {r['p5_reabrir']}; ofrecido tras reabrir {r['p5_otra2']}",
          not r['p5_guarda'] and not r['p5_otra'] and r['p5_xp'] == r['p5_esperado'] and r['p5_guarda2'] and r['p5_reabrir']['xp'] == r['p5_esperado'] and not r['p5_otra2']),
        C('Control: 900 guardados con 3 reaperturas y copias completas, sin avisos', 'XP 1899, integridad «ok»', str(r['control']), r['control']['xp'] == 1899 and r['control']['integridad'] == 'ok' and not r['control']['recuperado']),
    ], {k: r[k] for k in r}

async def n3_dos_avisos(B):
    """N3: con una pestaña de la versión publicada abierta, guarda dos veces: dos avisos. Añadir en los dos no cuenta dos veces."""
    ctx, pg = await B.contexto(tg=True, datos={CLAVE: B.semilla})
    seed = json.loads(B.semilla)
    await B.abrir(pg); await B.paseo(pg); await B.guardar_ya(pg); S1 = await B.S(pg)
    po = await ctx.new_page(); await po.goto(B.base + 'old/index.html'); await po.wait_for_timeout(6000); await B.cerrar_ventanas(po)
    await B.paseo(po, ln=-3.60); await B.salir_de_la_app(po); await pg.wait_for_timeout(800)
    await B.paseo(po, ln=-3.58); await B.salir_de_la_app(po); await pg.wait_for_timeout(1200)
    O = json.loads(await B.raw(po)); await po.close()
    n_avisos = len([a for a in await B.avisos_ventana(pg) if 'versión anterior' in a])
    pulsados = 0; vistos = []
    for _ in range(6):
        v = await B.ventana(pg)
        vistos.append(v[:70])
        if 'Progreso de una versión anterior' in v: await B.boton(pg, 'Añadirlo a mi progreso'); pulsados += 1; await pg.wait_for_timeout(1500)
        elif v: await pg.click('#mbox [data-m]:last-child'); await pg.wait_for_timeout(400)
        else: break
    await_avisos = await pg.evaluate("window.__avisos")
    await B.cerrar_ventanas(pg); S2 = await B.S(pg); await B.guardar_ya(pg); G = await B.texto_almacen(pg)
    await ctx.close()
    esperado = round(S1['xp'] + max(0, O['xp'] - seed['xp']), 4)
    return [
        C('Dos cambios de la otra versión: se suma una sola vez', f"XP {esperado}", f"avisos {n_avisos}, «Añadir» pulsado {pulsados} veces; XP {round(S2['xp'], 4)}; guardado {G and round(G['xp'], 4)}",
          abs(S2['xp'] - esperado) < 1e-6 and G and abs(G['xp'] - esperado) < 1e-6),
    ], {'ventanas': vistos, 'avisos': await_avisos}

PRUEBAS = {
    'X1': ('X1/H5: el diario se compacta', x1_diario_compacta),
    'X2': ('X2/H1: diario ilegible al abrir', x2_diario_ilegible),
    'X3': ('X3b/H6: la copia completa falla una y otra vez', x3b_copia_falla),
    'X4': ('X4/H3: dos versiones de la app en el mismo dispositivo', x4_version_antigua),
    'X5': ('X5/H4: copia vigente vacía (iPhone, imitación)', x5_copia_vacia),
    'H4b': ('H4: copia vigente desaparecida (iPhone, imitación)', h4_copia_desaparecida),
    'H4c': ('H4: copia vacía sin diarios: integridad dudosa', h4_sin_pruebas),
    'X6': ('X6/H9: error pasajero al leer la copia más nueva', x6_lectura_pasajera),
    'X7': ('X7: cronología de la migración', x7_migracion_tiempos),
    'K1': ('Cortes exactos durante la migración', cortes_migracion),
    'M1': ('La migración falla: aviso y reintento', aviso_migracion),
    'M2': ('youmap-v1 no se escribe y no da error (misma longitud)', fallo_silencioso),
    'K2': ('Cortes exactos durante el guardado', cortes_guardado),
    'U1': ('H2: diarios cortados byte a byte con ñ, tildes y emoji', h2_unicode_bytes),
    'H11': ('H11/H17: reparación fallida y vuelta a abrir', h11_reparacion_fallida),
    'H12': ('H12: copias de rescate', h12_rescates),
    'H14': ('H14: IndexedDB existe pero no abre', h14_idb_no_abre),
    'H8': ('H7/H8: código iOS (segundo plano y F_FULLFSYNC)', h8_tarea_fondo),
    'N': ('Segunda auditoría: N1, N2, N4, N5 y N6 en el motor', n_segunda_auditoria),
    'N3': ('Segunda auditoría: N3, dos avisos de la versión anterior', n3_dos_avisos),
}

# ==============================================================================================================
# H13: etapas 0 y 1, sin cambiarlas, midiendo el almacén activo
# ==============================================================================================================
JS_LEER_ACTIVO = "(async () => (window.TMStore && TMStore.modo === 'nuevo' && !(window.__TM_BOOT || {}).lock) ? await TMStore.leerGuardado() : null)()"

class Activo0(b.Banco):
    """Etapa 0 con IndexedDB: «lo guardado» es lo que hay en el almacén activo; «sin espacio» también lo llena."""
    async def contexto(self, **kw):
        ctx, pg = await super().contexto(**kw)
        if kw.get('sin_espacio'): await ctx.add_init_script(JS_SIN_ESPACIO_ALMACEN)
        return ctx, pg
    async def guardado(self, pg):
        t = await pg.evaluate(JS_LEER_ACTIVO)
        if t is None: return await super().guardado(pg)
        o = json.loads(t); hx = o.get('hex') or {}
        return {'existe': True, 'texto': len(t), 'legible': True, 'hexagonos': len(hx), 'visitas': sum(hx.values()), 'xp': round(o.get('xp') or 0),
                'paises': len(o.get('ci') or {}), 'importados': len(o.get('imp') or {})}

class Activo1(e1.B1):
    async def contexto(self, *, extra=(), **kw):
        if kw.get('sin_espacio'): extra = (*extra, JS_SIN_ESPACIO_ALMACEN)
        return await super().contexto(extra=extra, **kw)
    async def hex_guardados(self, pg):
        t = await pg.evaluate(JS_LEER_ACTIVO)
        if t is None: return await super().hex_guardados(pg)
        return len(json.loads(t).get('hex') or {})
    async def raw(self, pg, clave=CLAVE):
        # «lo guardado» (youmap-v1 en las etapas 0 y 1) es, con el almacén activo y sin bloqueo, el estado del almacén
        if clave == CLAVE:
            t = await pg.evaluate(JS_LEER_ACTIVO)
            if t is not None: return t
        return await super().raw(pg, clave)

def adaptar0(pruebas):
    out = {}
    for k, (t, fn) in pruebas.items():
        if k in ('P3', 'P5'): out[k] = (t, (lambda f: (lambda B, archivo: f(B, archivo)))(fn))
        else: out[k] = (t, fn)
    return out

def adaptar1(pruebas):
    out = {}
    for k, (t, fn) in pruebas.items():
        if k in ('E8', 'E10'): out[k] = (t, (lambda f: (lambda B, archivo: f(B, archivo)))(fn))
        else: out[k] = (t, fn)
    return out

async def correr(Clase, pruebas, archivo, base, nav, tmp, prefijo=''):
    B = Clase(base, nav, tmp); B.capturas = None; await B.preparar_semilla()
    res = {}
    for k, (titulo, fn) in pruebas.items():
        t0 = time.time()
        try:
            arg = (B, archivo) if fn.__code__.co_argcount == 2 else (B,)
            comp, det = await fn(*arg)
        except Exception as e:
            comp, det = [{'comprobacion': titulo, 'esperado': '-', 'obtenido': f'{type(e).__name__}: {e}'[:300], 'estado': 'ERROR DE PRUEBA'}], {}
        res[prefijo + k] = {'titulo': titulo, 'segundos': round(time.time() - t0, 1), 'comprobaciones': comp, 'detalle': det}
        print(f"\n{prefijo}{k}. {titulo}  ({res[prefijo + k]['segundos']} s)", flush=True)
        for c in comp: print(f"   [{c['estado']}] {c['comprobacion']}\n      esperado: {c['esperado']}\n      obtenido: {c['obtenido']}", flush=True)
    return res

async def main():
    args = sys.argv[1:]; informe = None
    if '--informe' in args: i = args.index('--informe'); informe = args[i + 1]; del args[i:i + 2]
    anteriores = '--sin-anteriores' not in args
    elegidas = [a for a in args if not a.startswith('--')]
    tmp = tempfile.mkdtemp(prefix='tm-correcciones-')
    dir_old, commit_old = preparar_antigua(tmp)
    httpd, base = servidor_con_antigua(dir_old)
    archivo = os.path.join(tmp, 'location-history.json'); open(archivo, 'w').write(b.historial_google())
    resultados = {}
    async with b.async_playwright() as p:
        nav = await p.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        sel = {k: v for k, v in PRUEBAS.items() if not elegidas or k in elegidas}
        resultados.update(await correr(B3, sel, archivo, base, nav, tmp))
        if anteriores and not elegidas:
            print('\n===== Etapa 0 midiendo el almacén activo (IndexedDB) =====', flush=True)
            resultados.update(await correr(Activo0, adaptar0(b.PRUEBAS), archivo, base, nav, tmp, 'activo-etapa0-'))
            print('\n===== Etapa 1 midiendo el almacén activo (IndexedDB) =====', flush=True)
            resultados.update(await correr(Activo1, adaptar1(e1.PRUEBAS), archivo, base, nav, tmp, 'activo-etapa1-'))
        await nav.close()
    httpd.shutdown()
    def resumen(filtro):
        todas = [c for k, r in resultados.items() if filtro(k) for c in r['comprobaciones']]
        return {e: sum(1 for c in todas if c['estado'] == e) for e in ['CORRECTO', 'FALLA', 'FALLO REPRODUCIDO', 'ERROR DE PRUEBA']}
    rc = resumen(lambda k: not k.startswith('activo-')); r0 = resumen(lambda k: k.startswith('activo-etapa0-')); r1 = resumen(lambda k: k.startswith('activo-etapa1-'))
    print(f"\nCorrecciones: {rc}\nEtapa 0 (almacén activo): {r0}\nEtapa 1 (almacén activo): {r1}")
    if informe:
        commit = os.popen(f'git -C "{b.RAIZ}" rev-parse --short HEAD').read().strip()
        dirty = ' (con cambios sin guardar en git)' if os.popen(f'git -C "{b.RAIZ}" status --porcelain -- index.html lib app sw.js').read().strip() else ''
        L = ['# Resultados de las pruebas de la fase de correcciones', '',
             f"Ejecutado el {datetime.datetime.now().strftime('%d/%m/%Y %H:%M')} sobre `{commit}`{dirty}, en Chromium (Playwright), app en local y sin internet. "
             f"La «versión publicada» de las pruebas de dos versiones es `main` ({commit_old}), servida en /old/ con el mismo origen.", '',
             '**Esto no es un iPhone.** Las pruebas «iPhone (imitación)» usan una imitación del plugin en JavaScript; lo propio del iPhone está en la lista de pruebas pendientes.', '',
             f"- Correcciones: {rc['CORRECTO']} correctas, {rc['FALLA']} fallan, {rc['ERROR DE PRUEBA']} errores de prueba.",
             f"- Etapa 0 midiendo el almacén activo: {r0['CORRECTO']} correctas, {r0['FALLO REPRODUCIDO']} fallos que siguen, {r0['ERROR DE PRUEBA']} errores de prueba.",
             f"- Etapa 1 midiendo el almacén activo: {r1['CORRECTO']} correctas, {r1['FALLA']} fallan, {r1['ERROR DE PRUEBA']} errores de prueba.", '']
        for k, r in resultados.items():
            L += [f"## {k}. {r['titulo']}", '', '| Comprobación | Esperado | Obtenido | Estado |', '| --- | --- | --- | --- |']
            L += [f"| {c['comprobacion']} | {c['esperado']} | {str(c['obtenido']).replace('|', '/')} | {c['estado']} |".replace('\n', ' ') for c in r['comprobaciones']]
            if r.get('detalle'): L += ['', '<details><summary>Datos medidos</summary>', '', '```json', json.dumps(r['detalle'], ensure_ascii=False, indent=1, default=str)[:4000], '```', '', '</details>']
            L += ['']
        open(informe, 'w').write('\n'.join(L) + '\n')
    if rc['ERROR DE PRUEBA'] or r0['ERROR DE PRUEBA'] or r1['ERROR DE PRUEBA']: sys.exit(2)
    if rc['FALLA'] or r1['FALLA']: sys.exit(1)

if __name__ == '__main__':
    asyncio.run(main())
