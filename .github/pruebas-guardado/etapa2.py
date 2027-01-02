#!/usr/bin/env python3
"""
Pruebas de la ETAPA 2 (almacén seguro: copias A/B con comprobación, diario de cambios y migración desde youmap-v1).

Motores probados:
  - IndexedDB (web), el real de Chromium.
  - Archivos del iPhone, con una imitación del plugin TraceStore que sigue sus mismas reglas
    (escribir en .tmp y sustituir de golpe, añadir al final, leer por trozos sin partir caracteres UTF-8).
    El plugin nativo de verdad (TraceStore.swift) solo se puede probar en un iPhone.

Además vuelve a pasar, sin cambiarlas, las pruebas de las etapas 0 y 1 en «modo antiguo» (sin IndexedDB),
que es el camino que siguen usando la app antes de migrar o donde no hay almacén nuevo.

Uso (desde la raíz del repositorio):
    python3 .github/pruebas-guardado/etapa2.py                      # todas (unos 15 minutos)
    python3 .github/pruebas-guardado/etapa2.py M1 C2                # solo algunas
    python3 .github/pruebas-guardado/etapa2.py --sin-anteriores     # sin repetir las etapas 0 y 1
    python3 .github/pruebas-guardado/etapa2.py --informe RESULTADOS-ETAPA2.md
"""
import asyncio, json, os, sys, time, tempfile, datetime, re, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import banco as b
import etapa1 as e1
from banco import CLAVE

# --------------------------------------------------------------------------------------------------------------
# Ayudas dentro de la página
# --------------------------------------------------------------------------------------------------------------
JS_AYUDA = r"""
window.__motor = async function () {
  const T = TMStore._probar;
  const nat = window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.TraceStore && window.Capacitor.Plugins.TraceStore.__mock;
  const m = nat ? T.motorNativo(window.Capacitor.Plugins.TraceStore) : T.motorIDB(); await m.abrir(); return m;
};
window.__almacen = async function () {
  const T = TMStore._probar, m = await window.__motor();
  const o = { motor: m.nombre, meta: await m.leerMeta(), copias: {}, diario: {} };
  for (const L of 'AB') {
    const r = await m.leerCopia(L);
    o.copias[L] = r === null ? null : (r.roto !== undefined ? { err: 'roto' } : { err: T.valida(r), gen: r.hdr.gen, n: r.hdr.n, m: r.hdr.m, mig: r.hdr.mig || 0 });
    o.diario[L] = (await m.leerDiario(L)).length;
  }
  const r = await T.leerAlmacen(m);
  o.lectura = r.S ? { cur: r.cur, gen: r.gen, seq: r.seq, respaldo: r.respaldo, diario: r.diario, recuentos: TMStore.recuentos(r.S) } : { vacio: !!r.vacio, danado: !!r.danado, nueva: !!r.nueva };
  return o;
};
window.__almacenTexto = async function () { const r = await TMStore._probar.leerAlmacen(await window.__motor()); return r.S ? JSON.stringify(r.S) : null; };
window.__danar = async function (L, como) {
  const m = await window.__motor(), r = await m.leerCopia(L);
  if (como === 'core') r.core = r.core.slice(0, -8) + 'XXXXXXXX';
  else if (como === 'hex') r.hex = r.hex.replace(/:1,/, ':7,');
  else if (como === 'cabecera') r.hdr = { roto: 1 };
  else if (como === 'nueva') r.hdr.fmt = 2;
  await m.escribirCopia(L, r);
};
window.__rescates = async function () {
  const nat = window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.TraceStore && window.Capacitor.Plugins.TraceStore.__mock;
  // (correcciones) solo las copias de rescate: la copia de referencia base-… (para versiones antiguas, H3) no es un rescate
  if (nat) return Object.keys(window.__fsMem).filter(k => k.startsWith('rescate-') && !k.endsWith('.tmp'));
  const db = await new Promise((ok, ko) => { const r = indexedDB.open('tracemap-almacen'); r.onsuccess = () => ok(r.result); r.onerror = () => ko(r.error); });
  return await new Promise(ok => { const q = db.transaction('rescate').objectStore('rescate').getAllKeys(); q.onsuccess = () => ok(q.result.filter(k => String(k).startsWith('rescate-'))); });
};
"""
# Fallos inyectados en IndexedDB (solo en las pruebas)
JS_FALLOS_IDB = r"""
window.__fallar = {};   // {copias: 'QuotaExceededError'|..., diario: ..., meta: ...}
const __put = IDBObjectStore.prototype.put;
IDBObjectStore.prototype.put = function (v, k) {
  const f = window.__fallar && window.__fallar[this.name];
  if (f) throw new DOMException('Simulación: ' + f, f);
  return __put.call(this, v, k);
};
// (correcciones) el diario se escribe con add(): falla igual que put()
const __add = IDBObjectStore.prototype.add;
IDBObjectStore.prototype.add = function (v, k) {
  const f = window.__fallar && window.__fallar[this.name];
  if (f) throw new DOMException('Simulación: ' + f, f);
  return __add.call(this, v, k);
};
"""
# Imitación del plugin nativo TraceStore (mismas reglas que TraceStore.swift), guardada en una IndexedDB aparte
JS_FS = r"""
(() => {
  const enc = new TextEncoder(), dec = new TextDecoder('utf-8', { fatal: true }), TROZO = 100000;
  window.__fsMem = {};
  let db = null;
  const abrirDB = () => db ? Promise.resolve(db) : new Promise((ok, ko) => { const r = indexedDB.open('mock-fs-iphone', 1); r.onupgradeneeded = () => r.result.createObjectStore('f'); r.onsuccess = () => { db = r.result; ok(db); }; r.onerror = () => ko(r.error); });
  const persistir = (k, v) => abrirDB().then(d => new Promise((ok, ko) => { const t = d.transaction('f', 'readwrite'); if (v === undefined) t.objectStore('f').delete(k); else t.objectStore('f').put(v, k); t.oncomplete = ok; t.onerror = () => ko(t.error); }));
  const cargar = abrirDB().then(d => new Promise(ok => { const t = d.transaction('f'); const s = t.objectStore('f'); const q = s.getAllKeys(); q.onsuccess = () => { const ks = q.result; const q2 = s.getAll(); q2.onsuccess = () => { ks.forEach((k, i) => window.__fsMem[k] = q2.result[i]); ok(); }; }; }));
  window.__fsCortar = false;     // la próxima línea del diario se escribe a medias y la app «muere»
  window.__fsMuerto = false;
  const vivo = () => { if (window.__fsMuerto) throw new Error('Simulación: la app ya no responde'); };
  window.__fsFallarRenombrar = false;
  const P = {
    __mock: true,
    async info() { await cargar; return { dir: '/simulado/Application Support/TraceMap', files: Object.keys(window.__fsMem).map(n => ({ name: n, size: enc.encode(window.__fsMem[n]).length })) }; },
    async put({ name, data, mode }) {
      await cargar; vivo(); const tmp = name + '.tmp';
      if (mode === 'all' || mode === 'begin') window.__fsMem[tmp] = data; else if (mode === 'more' || mode === 'commit') { if (!(tmp in window.__fsMem)) throw new Error('falta el temporal'); window.__fsMem[tmp] += data; } else throw new Error('modo');
      await persistir(tmp, window.__fsMem[tmp]);
      if (mode === 'all' || mode === 'commit') {
        if (window.__fsFallarRenombrar) throw new Error('Simulación: no se ha podido sustituir el archivo');
        window.__fsMem[name] = window.__fsMem[tmp]; delete window.__fsMem[tmp];
        await persistir(name, window.__fsMem[name]); await persistir(tmp, undefined);
      }
      return { size: -1 };
    },
    async append({ name, data }) {
      await cargar; vivo();
      if (window.__fsCortar) { window.__fsMuerto = true; window.__fsMem[name] = (window.__fsMem[name] || '') + data.slice(0, Math.floor(data.length / 2)); await persistir(name, window.__fsMem[name]); throw new Error('Simulación: escritura cortada'); }
      window.__fsMem[name] = (window.__fsMem[name] || '') + data; await persistir(name, window.__fsMem[name]); return { size: -1 };
    },
    // (correcciones) como TraceStore.swift: solo se pueden borrar copias de rescate
    async remove({ name }) { await cargar; vivo(); if (!/^rescate-[A-Za-z0-9._-]*\.tm$/.test(name)) throw new Error('solo copias de rescate'); delete window.__fsMem[name]; await persistir(name, undefined); return {}; },
    async get({ name, offset }) {
      await cargar;
      if (!(name in window.__fsMem)) return { exists: false };
      const bytes = enc.encode(window.__fsMem[name]); let end = Math.min(bytes.length, offset + TROZO);
      if (end < bytes.length) { let cut = end; while (cut > offset && (bytes[cut] & 0xC0) === 0x80) cut--; end = cut; }   // como en Swift: no partir un carácter
      return { exists: true, data: dec.decode(bytes.subarray(offset, end)), next: end >= bytes.length ? -1 : end, size: bytes.length };
    },
  };
  const prev = window.Capacitor;
  window.Capacitor = Object.assign({}, prev, { isNativePlatform: () => true, getPlatform: () => 'ios', Plugins: Object.assign({}, prev && prev.Plugins, { TraceStore: P }), registerPlugin: n => n === 'TraceStore' ? P : prev.registerPlugin(n) });
})();
"""
SIN_IDB = "Object.defineProperty(window, 'indexedDB', { value: undefined, configurable: true });"

# Campos que la propia app cambia al arrancar o al ver que no hay GPS, igual que antes de esta etapa
# (no los cambia la migración: M2 comprueba que la copia migrada es idéntica al original)
AJUSTES_APP = {'ov', 'lf', 'clean', 'cst', 'sky', 'skyk', 'ctry', 'ci', 'gpsOff', 'gm', 'hr', 'gps', 'frv', 'cer', 'av'}   # frv: repaso de fronteras hecho; cer y av: explicación vista y aviso al cerrar

def C(nombre, esperado, obtenido, ok):
    return {'comprobacion': nombre, 'esperado': esperado, 'obtenido': obtenido, 'estado': 'CORRECTO' if ok else 'FALLA'}

def estado_rico(base):
    """Un progreso con todos los campos que usa la app, incluidos los antiguos y textos con emoji y acentos."""
    o = json.loads(base)
    t = int(time.time() * 1000) - 5 * 86400000
    o.update({
        'name': 'Gaspar 🌍 Señor', 'color': '#ff8800', 'xp': 12345.5, 'km': 987.654321, 'flights': 3, 'streak': 4, 'best': 9, 'seen': 1,
        'mons': {'Q1': t, 'Q2': t + 1, 'sagradafamilia': t + 2}, 'ci': {'ES': t, 'FR': t + 5, 'PT': t + 9},
        'ach': {'k1': t, 'h100': t + 3}, 'claimed': {'2026-12-20': ['m1', 'm2'], '2026-12-21': ['m3']}, 'chests': {list(o['hex'])[0]: t},
        'days': {'2026-12-19': {'h': 10, 'km': 3.2, 'ch': 1, 'rv': 2, 'm': 1, 'v': 12}, '2026-12-20': {'h': 5, 'km': 1.1, 'ch': 0, 'rv': 0, 'm': 0, 'v': 5}},
        'friends': {'abc123': {'n': 'Ana ñ', 'c': '#14b8a6', 'xp': 500, 'e': '', 'hm': 'ES', 'ci': ['ES', 'IT'], 'm': ['Q1'], 'h': 40, 'km': 12, 'cc': None, 'pr': None, 't': 0, 'at': 0}},
        'imp': {'1200~1700000000000~1700500000000': t}, 'wish': {'c': {'JP': 1}, 'p': {'Q9': 1}, 'r': {'ES-B': 1}}, 'man': {'c': {'IT': t}, 'r': {'ES-M': t}},
        'pf': {'em': '🦊', 'home': 'ES', 'av': 'data:image/png;base64,' + 'iVBORw0KGgo' * 400},
        'ms': 'sat', 'gm': 'places', 'skyk': 'atardecer', 'ov': 'region', 'gps': 1, 'gpsNo': 1, 'air': 0, 'pos': [40.42, -3.70],
        'ctry': {'Andorra': t}, 'sky': 2, 'cst': 'neon', 'gpsOff': 0, 'campoDesconocido': {'a': [1, 2, {'b': 'ü'}]},
    })
    return o

class B2(e1.B1):
    extra_base = ()
    async def contexto(self, *, extra=(), nativo=False, **kw):
        ex = [JS_AYUDA, JS_FALLOS_IDB, *self.extra_base, *extra]
        if nativo: kw['tg'] = True; ex.append(JS_FS)
        return await super().contexto(extra=ex, **kw)

    async def S(self, pg):
        """El estado completo que tiene la app en memoria (con su botón «Copiar»)."""
        await self.pestana(pg, 'me')
        await pg.evaluate("document.querySelector('[data-a=copy]').click()"); await pg.wait_for_timeout(300)
        t = await pg.evaluate("(document.querySelector('#bk') || {}).value || ''")
        await self.pestana(pg, 'map')
        return json.loads(t)

    async def tm(self, pg, expr):
        return await pg.evaluate(f"(() => {{ const T = window.TMStore; return {expr}; }})()")

    async def almacen(self, pg):
        return await pg.evaluate("window.__almacen()")

    async def texto_almacen(self, pg):
        t = await pg.evaluate("window.__almacenTexto()")
        return json.loads(t) if t else None

    async def cargar_estado(self, pg, estado_json, js=False):
        """Sustituye el progreso con «Cargar» (como haría el usuario con una copia)."""
        await self.pestana(pg, 'me')
        await pg.evaluate("t => { document.querySelector('#bk').value = t; document.querySelector('[data-a=load]').click() }", estado_json)
        await pg.wait_for_timeout(300)
        if js:   # con estados enormes la página está muy ocupada: se pulsa sin esperar a que se quede quieta
            await pg.evaluate("[...document.querySelectorAll('#modal.open #mbox button')].find(b => b.textContent === 'Cargar').click()")
        else: await self.boton(pg, 'Cargar')

    async def esperar_gen(self, pg, gen, tope=120):
        t0 = time.time()
        while time.time() - t0 < tope:
            if await self.tm(pg, 'T._gen') >= gen and not await self.tm(pg, '!!T._pend'): return time.time() - t0
            await pg.wait_for_timeout(200)
        return None

    async def guardar_ya(self, pg):
        """Como al salir de la app: guarda lo pendiente y espera a que el almacén termine."""
        await self.salir_de_la_app(pg)
        for _ in range(100):
            if not await self.tm(pg, '!!T._pend'): break
            await pg.wait_for_timeout(100)
        await pg.wait_for_timeout(300)

    async def paseo(self, pg, n=40, ln=-3.655):
        await pg.evaluate("p => window.__tgEnviar(p)", b.puntos_paseo(n=n, ln=ln)); await pg.wait_for_timeout(2500)

def dif_campos(a, b_):
    return sorted(k for k in set(a) | set(b_) if json.dumps(a.get(k), sort_keys=True) != json.dumps(b_.get(k), sort_keys=True))

# --------------------------------------------------------------------------------------------------------------
async def m1_migracion_campos(B):
    """Migración de un progreso con todos los campos: se copia tal cual, se comprueba campo a campo y por recuentos."""
    rico = estado_rico(B.semilla); txt = json.dumps(rico, ensure_ascii=False); h10 = json.dumps(B.hex10)
    ctx, pg = await B.contexto(datos={CLAVE: txt, CLAVE + '-hex10': h10})
    await B.abrir(pg)
    modo = await B.tm(pg, '[T.modo, T.motor, T.info.migracion || ""]')
    al = await B.almacen(pg)
    guardado = await B.texto_almacen(pg)
    # lo guardado en el almacén justo tras migrar es el objeto original tal cual (luego la app guarda sus ajustes de siempre)
    meta = al['meta'] or {}
    dif = dif_campos(rico, json.loads(json.dumps(guardado))) if guardado else ['(nada)']
    v1 = await B.raw(pg); v10 = await B.raw(pg, CLAVE + '-hex10')
    rec_orig = await pg.evaluate("o => TMStore.recuentos(o)", rico)
    mem = await B.S(pg)
    await ctx.close()
    # campos que la app cambia en memoria al arrancar, igual que antes de esta etapa (no los cambia la migración)
    dif_mem = dif_campos(rico, mem)
    return [
        C('Pasa al almacén nuevo', 'modo «nuevo» con IndexedDB y sin error de migración', str(modo), modo[0] == 'nuevo' and modo[1] == 'idb' and not modo[2]),
        C('Recuentos guardados en la migración = recuentos del original', json.dumps(rec_orig, ensure_ascii=False)[:120] + '…', 'iguales' if meta.get('recuentos') == rec_orig else f"distintos: {meta.get('recuentos')}", meta.get('recuentos') == rec_orig),
        C('Todos los campos se conservan, incluidos antiguos y desconocidos', f'{len(rico)} campos; solo cambian los ajustes que la app toca al arrancar', f"{len(rico)} campos; distintos: {dif}",
          set(dif) <= AJUSTES_APP),
        C('youmap-v1 y youmap-v1-hex10 intactos', 'Idénticos', f"youmap-v1 {'idéntico' if v1 == txt else 'cambiado'}; hex10 {'idéntica' if v10 == h10 else 'cambiada'}", v1 == txt and v10 == h10),
        C('Los cambios en memoria son solo los de siempre de la app', f'Solo ajustes de arranque ({", ".join(sorted(AJUSTES_APP))})', str(dif_mem), set(dif_mem) <= AJUSTES_APP),
    ], {'diferencias_almacen': dif, 'diferencias_memoria': dif_mem, 'meta': meta}

async def m2_migracion_exacta(B):
    """Comprobación estricta: lo que escribe la migración es idéntico campo a campo al texto de youmap-v1."""
    rico = estado_rico(B.semilla); txt = json.dumps(rico, ensure_ascii=False)
    # se lee la copia A tal como la dejó la migración, antes de cualquier guardado de la app
    ctx, pg = await B.contexto(datos={CLAVE: txt}, extra=["window.__fallar = {diario: 'Bloqueo', copias: ''};"])
    await pg.goto(B.base + 'index.html'); await pg.wait_for_function("window.TMStore && TMStore.modo === 'nuevo'", timeout=20000)
    await pg.evaluate("window.__fallar = {copias: 'Bloqueo', diario: 'Bloqueo', meta: 'Bloqueo'}")   # nada más se escribe
    copiaA = await pg.evaluate("""(async () => { const m = await window.__motor(); const r = await m.leerCopia('A'); return {hdr: r.hdr, o: TMStore.unir(r.core, r.hex)}; })()""")
    await ctx.close()
    o = copiaA['o']
    dif = dif_campos(rico, o)
    return [C('La copia migrada es exacta', '0 campos distintos y misma suma del texto original', f"{len(dif)} distintos {dif}; generación {copiaA['hdr']['gen']}, marca de migración {copiaA['hdr'].get('mig')}",
              not dif and copiaA['hdr']['gen'] == 1 and copiaA['hdr'].get('mig') == 1)], {}

async def m3_migracion_interrumpida(B):
    """Migración que falla al final (no se puede escribir el estado): la app sigue con youmap-v1; al reintentar, migra sin duplicar."""
    rico = estado_rico(B.semilla); rico['gm'] = 'paint'; txt = json.dumps(rico, ensure_ascii=False)
    ctx, pg = await B.contexto(tg=True, datos={CLAVE: txt}, extra=["window.__fallar = {meta: 'AbortError'};"])
    await B.abrir(pg); await pg.wait_for_timeout(1000)
    modo1 = await B.tm(pg, '[T.modo, T.info.migracion || ""]')
    await B.paseo(pg)     # se sigue usando youmap-v1
    await B.salir_de_la_app(pg)
    v1_tras = json.loads(await B.raw(pg)); hex_v1 = len(v1_tras['hex'])
    pg2 = await B.cierre_forzoso(ctx, pg)
    await pg2.add_init_script("window.__fallar = {};")
    await pg2.evaluate("1"); await B.abrir(pg2); await pg2.wait_for_timeout(800)
    modo2 = await B.tm(pg2, '[T.modo, T.info.migracion || ""]')
    al = await B.almacen(pg2); mem = await B.S(pg2)
    await ctx.close()
    rec = al['lectura'].get('recuentos', {})
    return [
        C('Si la migración falla, se sigue con youmap-v1', 'modo «antiguo», con el motivo', str(modo1), modo1[0] == 'antiguo' and 'Simulación' in modo1[1]),
        C('Mientras tanto se guarda en youmap-v1 como antes', f'Los hexágonos del paseo en youmap-v1 (> {len(rico["hex"])})', f'{hex_v1}', hex_v1 > len(rico['hex'])),
        C('Al volver a abrir, migra con los datos más recientes', f'modo «nuevo», {hex_v1} hexágonos', f"{modo2}; almacén {rec.get('hexagonos')}; memoria {len(mem['hex'])}", modo2[0] == 'nuevo' and rec.get('hexagonos') == hex_v1 == len(mem['hex'])),
        C('Sin duplicar al reintentar', f"visitas = las de youmap-v1 ({sum(v1_tras['hex'].values())}); XP igual", f"visitas {rec.get('visitas')}; XP {rec.get('xp')} (youmap-v1 {v1_tras['xp']})", rec.get('visitas') == sum(v1_tras['hex'].values()) and rec.get('xp') == v1_tras['xp']),
    ], {'al': al['lectura']}

async def m4_migracion_cortes(B):
    """Cierres bruscos en distintos momentos de una migración grande (200.000 hexágonos): nunca se pierde nada."""
    # se genera con h3 dentro de la app
    ctx, pg = await B.contexto(); await pg.goto(B.base + 'index.html'); await pg.wait_for_function('window.h3')
    grande = await pg.evaluate("""s => { const o = JSON.parse(s); o.hex = {}; for (const c of h3.gridDisk(h3.latLngToCell(41.39, 2.17, 9), 258)) o.hex[c] = 1 + (c.charCodeAt(9) % 5); return JSON.stringify(o); }""", B.semilla)
    await ctx.close()
    n = len(json.loads(grande)['hex']); filas = []; ok = True
    for retraso in [150, 400, 800, 1500, 3000]:
        ctx, pg = await B.contexto(datos={CLAVE: grande})
        pg.goto_task = asyncio.ensure_future(pg.goto(B.base + 'index.html'))
        await asyncio.sleep(retraso / 1000)
        pg2 = await B.cierre_forzoso(ctx, pg)
        try: await pg.goto_task
        except Exception: pass
        await B.abrir(pg2)
        modo = await B.tm(pg2, 'T.modo'); al = await B.almacen(pg2); v1 = await B.raw(pg2)
        rec = al['lectura'].get('recuentos', {})
        mem_n = await pg2.evaluate("(async()=>{const t=await window.__almacenTexto();return t?Object.keys(JSON.parse(t).hex).length:null})()")
        bien = modo == 'nuevo' and rec.get('hexagonos') == n and v1 == grande
        ok &= bien; filas.append(f"{retraso} ms: {modo}, {rec.get('hexagonos')} hexágonos, youmap-v1 {'intacto' if v1 == grande else 'cambiado'}")
        await ctx.close()
    return [C(f'Cierre brusco en 5 momentos de la migración ({n} hexágonos)', 'Siempre acaba migrado completo y youmap-v1 intacto', ' · '.join(filas), ok)], {}

async def a1_copias_ab(B):
    """Guardado y lectura de copias A/B: se alternan, las dos son válidas y la lectura es igual a lo que hay en memoria."""
    ctx, pg = await B.contexto(tg=True, datos={CLAVE: B.semilla})
    await B.abrir(pg); await pg.wait_for_timeout(800)
    gens = []
    for i in range(3):
        otro = json.loads(B.semilla); otro['hex'] = {k: i + 1 for k in otro['hex']}; otro['name'] = f'Ronda {i}'
        await B.cargar_estado(pg, json.dumps(otro)); await B.esperar_gen(pg, 2 + i)
        gens.append(await B.tm(pg, '[T._cur, T._gen]'))
    await B.paseo(pg); await B.guardar_ya(pg)
    al = await B.almacen(pg); mem = await B.S(pg); alm = await B.texto_almacen(pg)
    await ctx.close()
    dif = dif_campos(mem, alm)
    return [
        C('Las copias se alternan entre A y B', 'A→B→A→B', str(gens), [g[0] for g in gens] == ['B', 'A', 'B']),
        C('Las dos copias son válidas', 'Sin errores en A ni en B', json.dumps(al['copias']), all(al['copias'][L] and not al['copias'][L]['err'] for L in 'AB')),
        C('Lo leído (copia + diario) es igual a lo que hay en la app', '0 campos distintos', f"{dif}; diario {al['diario']}", not dif),
    ], {}

async def a2_una_copia_danada(B):
    """La copia más nueva se daña: se recupera todo con la anterior y los dos diarios, y se rehace la dañada."""
    res = []
    for como in ['core', 'hex', 'cabecera']:
        ctx, pg = await B.contexto(tg=True, datos={CLAVE: B.semilla})
        await B.abrir(pg); await pg.wait_for_timeout(800)
        otro = json.loads(B.semilla); otro['name'] = 'Antes'; await B.cargar_estado(pg, json.dumps(otro)); await B.esperar_gen(pg, 2)
        await B.paseo(pg); await B.guardar_ya(pg)   # cambios en el diario de la copia nueva, ya guardados
        mem = await B.S(pg); cur = await B.tm(pg, 'T._cur')
        await pg.evaluate("([L, c]) => window.__danar(L, c)", [cur, como])
        recup = await B.texto_almacen(pg)           # lo que se lee con la copia nueva dañada
        exacto = dif_campos(mem, recup) if recup else ['(nada)']
        pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2, cerrar_ventanas=False)
        av = await pg2.evaluate("window.__avisos"); await B.cerrar_ventanas(pg2)
        mem2 = await B.S(pg2); await pg2.wait_for_timeout(1500)
        await B.salir_de_la_app(pg2); await pg2.wait_for_timeout(800)
        al = await B.almacen(pg2)
        await ctx.close()
        dif = dif_campos(mem, mem2)
        res.append(C(f'Copia nueva dañada ({como}): se recupera todo', 'Lo recuperado = lo guardado (0 campos distintos); al reabrir, aviso «recuperado» y copia rehecha',
                     f"recuperado vs guardado: {exacto}; tras reabrir solo ajustes de la app {dif}; aviso: {[a for a in av if 'recuperado' in a]}; copias {json.dumps(al['copias'])}",
                     not exacto and set(dif) <= AJUSTES_APP and any('recuperado' in a for a in av) and all(al['copias'][L] and not al['copias'][L]['err'] for L in 'AB')))
    return res, {}

async def a3_dos_copias_danadas(B):
    """Las dos copias dañadas: no se empieza vacío; se ofrece la copia de antes del cambio, rescatar hexágonos o guardar lo dañado."""
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla})
    await B.abrir(pg); await pg.wait_for_timeout(800)
    for i, nombre in enumerate(['Antes', 'Después']):
        otro = json.loads(B.semilla); otro['name'] = nombre; await B.cargar_estado(pg, json.dumps(otro)); await B.esperar_gen(pg, 2 + i)
    await B.guardar_ya(pg)
    await pg.evaluate("(async () => { await window.__danar('A', 'core'); await window.__danar('B', 'hex'); })()")
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2, cerrar_ventanas=False)
    vent = await B.ventana(pg2); av = await pg2.evaluate("window.__avisos")
    await B.salir_de_la_app(pg2)
    al1 = await B.almacen(pg2)
    nombre, txt = await B.descarga(pg2, lambda: B.boton(pg2, 'Guardar los datos dañados'))
    await B.cerrar_ventanas(pg2)             # «Sin tu ubicación» (el navegador de pruebas no tiene GPS) tapa la barra
    await pg2.click('#savebar [data-sv=opts]'); await pg2.wait_for_timeout(500)
    await B.boton(pg2, f'Usar la copia de antes del cambio ({len(json.loads(B.semilla)["hex"])} hexágonos)')
    await B.boton(pg2, 'Usar esa copia'); await pg2.wait_for_timeout(1500)
    resc = await pg2.evaluate("window.__rescates()")
    mem2 = await B.S(pg2); al2 = await B.almacen(pg2); v1 = await B.raw(pg2)
    await ctx.close()
    return [
        C('No empieza vacío ni como usuario nuevo', 'Ventana «No hemos podido leer tus datos» y sin bienvenida', vent[:90], 'No hemos podido leer tus datos' in vent and not any('Pinta el mundo' in a for a in av)),
        C('Ofrece las opciones seguras', 'Copia de antes del cambio, rescatar hexágonos, guardar lo dañado', vent[90:400],
          all(x in vent for x in ['Usar la copia de antes del cambio', 'hexágonos', 'Guardar los datos dañados', 'Seguir sin guardar'])),
        C('Mientras decide no se escribe nada', 'Copias dañadas sin tocar tras salir de la app', json.dumps(al1['copias']), all(al1['copias'][L]['err'] for L in 'AB')),
        C('«Guardar los datos dañados» descarga todo lo que había', 'Archivo con las dos copias y los diarios', f"«{nombre}», {len(txt)} caracteres", '"copias"' in txt and '"diario"' in txt and len(txt) > 1000),
        C('Usar la copia de antes guarda aparte lo dañado y sigue con youmap-v1', 'Rescate guardado, progreso de youmap-v1, almacén válido, youmap-v1 intacto',
          f"rescates {resc}; hexágonos {len(mem2['hex'])}; lectura {al2['lectura'].get('gen')}; youmap-v1 {'intacto' if v1 == B.semilla else 'cambiado'}",
          len(resc) == 1 and len(mem2['hex']) == B.n_semilla and al2['lectura'].get('recuentos', {}).get('hexagonos') == B.n_semilla and v1 == B.semilla),
    ], {}

async def a4_fallo_escritura(B):
    """Sin espacio al escribir en el almacén: aviso, barra, la copia vigente intacta y «Reintentar» cuando vuelve el espacio."""
    ctx, pg = await B.contexto(tg=True, datos={CLAVE: B.semilla})
    await B.abrir(pg); await pg.wait_for_timeout(800)
    antes = await B.almacen(pg)
    await pg.evaluate("window.__fallar = {diario: 'QuotaExceededError', copias: 'QuotaExceededError'}")
    await B.paseo(pg); vent = await B.ventana(pg); await B.cerrar_ventanas(pg)
    barra = await B.barra(pg); durante = await B.almacen(pg)
    await pg.evaluate("window.__fallar = {}")
    await pg.click('#savebar [data-sv=retry]'); await pg.wait_for_timeout(1200)
    mem = await B.S(pg); barra2 = await B.barra(pg)
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2); mem2 = await B.S(pg2)
    await ctx.close()
    return [
        C('Avisa del fallo', '«No se ha podido guardar tu progreso» por falta de espacio', vent[:100], 'No se ha podido guardar tu progreso' in vent and 'No queda espacio' in vent),
        C('La copia vigente no se toca', 'Igual que antes del fallo', 'igual' if durante['lectura'] == antes['lectura'] else 'cambiada', durante['lectura'] == antes['lectura']),
        C('«Reintentar» guarda y quita la barra; lo guardado sigue tras un cierre brusco', f"{len(mem['hex'])} hexágonos tras reabrir", f"barra antes «{barra[:25]}», después «{barra2 or 'quitada'}»; tras reabrir {len(mem2['hex'])}",
          'No se ha podido guardar' in barra and not barra2 and len(mem2['hex']) == len(mem['hex']) > B.n_semilla),
    ], {}

async def a5_corte_en_copia(B):
    """Cierre brusco mientras se escribe una copia completa grande: siempre queda una copia válida y coherente."""
    ctx, pg = await B.contexto(); await pg.goto(B.base + 'index.html'); await pg.wait_for_function('window.h3')
    grande = await pg.evaluate("""s => { const o = JSON.parse(s); o.hex = {}; for (const c of h3.gridDisk(h3.latLngToCell(41.39, 2.17, 9), 300)) o.hex[c] = 2; o.name = 'Grande'; return JSON.stringify(o); }""", B.semilla)
    await ctx.close()
    n = len(json.loads(grande)['hex']); filas = []; ok = True
    for retraso in [50, 300, 700, 1500]:
        ctx, pg = await B.contexto(datos={CLAVE: B.semilla})
        await B.abrir(pg)
        await B.pestana(pg, 'me')
        await pg.evaluate("t => { document.querySelector('#bk').value = t; document.querySelector('[data-a=load]').click() }", grande); await pg.wait_for_timeout(300)
        await pg.click('#mbox button:text-is("Cargar")')
        await asyncio.sleep(retraso / 1000)
        pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2)
        al = await B.almacen(pg2); lock = await pg2.evaluate("document.querySelector('#savebar') ? document.querySelector('#savebar').innerText : ''")
        h = al['lectura'].get('recuentos', {}).get('hexagonos')
        bien = h in (B.n_semilla, n) and not lock
        ok &= bien; filas.append(f"{retraso} ms: {h} hexágonos ({'antes' if h == B.n_semilla else 'después' if h == n else '¿?'}), copias {[(L, (al['copias'][L] or {}).get('err', '-') or 'ok') for L in 'AB']}")
        await ctx.close()
    return [C(f'Cierre brusco escribiendo {n} hexágonos, en 4 momentos', 'Siempre el estado de antes o el de después, completo, sin bloqueo', ' · '.join(filas), ok)], {}

async def a6_un_millon(B):
    """Un millón de hexágonos en el almacén: copia completa, 40 guardados de un paseo (diario), cierre brusco, volver a leer,
    y la app abriendo ese millón. El paseo se hace con el almacén directamente: en este navegador sin tarjeta gráfica,
    la app se cae al pintar y dibujar el mapa con un millón de hexágonos también con el guardado desactivado
    (comprobado aparte), así que esa parte no mide el almacén."""
    ctx, pg = await B.contexto(tg=True)
    async def pagina_almacen():
        q = await ctx.new_page(); q.errores = []
        await q.goto(B.base + 'licenses/fflate.txt')
        await q.add_script_tag(url=B.base + 'lib/h3-js.umd.js'); await q.add_script_tag(url=B.base + 'lib/almacen.js?v=1')
        return q
    await pg.close(); pg = await pagina_almacen()
    prep = await pg.evaluate("""async s => { const o = JSON.parse(s); o.hex = {}; for (const c of h3.gridDisk(h3.latLngToCell(40.0, -4.0, 9), 577)) o.hex[c] = 1; o.name = 'Millón';
        await TMStore.abrir(); let t0 = performance.now(); const ok = await TMStore.guardar(o, new Set()); const msCopia = performance.now() - t0;
        const extra = h3.gridDisk(h3.latLngToCell(40.0, -1.0, 9), 4).slice(0, 40), tiempos = []; const dirty = new Set();
        for (const c of extra) { o.hex[c] = 1; dirty.add(c); o.xp = (o.xp || 0) + 5; t0 = performance.now(); const r = await TMStore.guardar(o, dirty); tiempos.push(performance.now() - t0); if (!r) return { fallo: TMStore.motivo }; }
        tiempos.sort((a, b) => a - b);
        return { ok, msCopia: Math.round(msCopia), n0: 1000000, n: Object.keys(o.hex).length, gen: TMStore._gen, seq: TMStore._seq, jb: TMStore._jb,
                 msGuardadoMediana: Math.round(tiempos[20]), msGuardadoMax: Math.round(tiempos[39]), xp: o.xp }; }""", B.semilla)
    pg2 = await B.cierre_forzoso(ctx, pg); await pg2.close()
    q = await pagina_almacen()
    t0 = time.time()
    leido = await q.evaluate("""async () => { const t0 = performance.now(); const r = await TMStore.abrir(); return { modo: r.modo, n: r.S ? Object.keys(r.S.hex).length : null, xp: r.S && r.S.xp, ms: Math.round(performance.now() - t0) }; }""")
    await q.close()
    app = await ctx.new_page(); app.errores = []
    t0 = time.time(); await app.goto(B.base + 'index.html'); await app.wait_for_function("window.TMStore && TMStore._cur", timeout=120000); t_app = time.time() - t0
    lect = await B.tm(app, '[T.modo, T.soloLectura, T._gen]')
    await ctx.close()
    return [
        C('Copia completa de un millón de hexágonos, escrita y comprobada', 'Guardada', f"{prep.get('ok')} en {prep.get('msCopia')} ms ({prep.get('n')} hexágonos al final)", prep.get('ok') is True),
        C('40 guardados de un paseo: solo el diario, sin copia completa', 'Generación 1; diario pequeño; guardados rápidos', f"generación {prep.get('gen')}, {prep.get('seq')} entradas, {prep.get('jb')} bytes; mediana {prep.get('msGuardadoMediana')} ms, máximo {prep.get('msGuardadoMax')} ms",
          prep.get('gen') == 1 and prep.get('seq') == 40 and prep.get('jb', 1e9) < 200000),
        C('Tras un cierre brusco se lee todo', f"{prep.get('n')} hexágonos y XP {prep.get('xp')}", f"{leido['n']} hexágonos, XP {leido['xp']}, en {leido['ms']} ms", leido['n'] == prep.get('n') and leido['xp'] == prep.get('xp')),
        C('La app abre ese millón desde el almacén', 'Modo «nuevo», con escritura', f"{lect}; leer y arrancar {t_app:.1f} s", lect[0] == 'nuevo' and not lect[1]),
    ], {'almacen': prep, 'lectura': leido, 'segundos_app': round(t_app, 1)}

async def a7_formato_nuevo(B):
    """Datos guardados por una versión más nueva (formato 2): esta versión no escribe nada y avisa."""
    ctx, pg = await B.contexto(tg=True, datos={CLAVE: B.semilla})
    await B.abrir(pg); await pg.wait_for_timeout(800)
    await pg.evaluate("window.__danar('A', 'nueva')")
    antes = await pg.evaluate("(async () => { const m = await window.__motor(); return JSON.stringify([await m.leerCopia('A'), await m.leerCopia('B'), await m.leerDiario('A'), await m.leerDiario('B')]); })()")
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2, cerrar_ventanas=False)
    vent = await B.ventana(pg2); await B.cerrar_ventanas(pg2)
    await B.paseo(pg2); await B.salir_de_la_app(pg2); await pg2.wait_for_timeout(500)
    despues = await pg2.evaluate("(async () => { const m = await window.__motor(); return JSON.stringify([await m.leerCopia('A'), await m.leerCopia('B'), await m.leerDiario('A'), await m.leerDiario('B')]); })()")
    barra = await B.barra(pg2)
    await ctx.close()
    return [C('Formato más nuevo: aviso y nada escrito', '«Datos de una versión más nueva»; almacén idéntico tras caminar y salir', f"{vent[:50]}; almacén {'idéntico' if antes == despues else 'cambiado'}; barra «{barra[:30]}»",
              'versión más nueva' in vent and antes == despues)], {}

async def a8_pestanas(B):
    """La web abierta en dos pestañas: la segunda no guarda (no se pisan)."""
    ctx, pg = await B.contexto(tg=True, datos={CLAVE: B.semilla})
    await B.abrir(pg); await pg.wait_for_timeout(500)
    pg2 = await ctx.new_page(); pg2.errores = []
    await pg2.goto(B.base + 'index.html'); await pg2.wait_for_timeout(9000)
    vent = await B.ventana(pg2); g2 = await B.tm(pg2, '[T.soloLectura, T.modo]')
    antes = await B.almacen(pg)
    await B.cerrar_ventanas(pg2); await B.salir_de_la_app(pg2); await pg2.wait_for_timeout(500)
    despues = await B.almacen(pg)
    await ctx.close()
    return [C('La segunda pestaña avisa y no escribe', '«Ya está abierto en otra pestaña»; almacén sin cambios', f"{vent[:50]}; {g2}; almacén {'igual' if antes == despues else 'cambiado'}",
              'otra pestaña' in vent and g2[0] and antes == despues)], {}

async def a9_usuario_nuevo_y_lectura_nula(B):
    """Usuario nuevo va directo al almacén; y si youmap-v1 no se leyó al abrir (P6), no se escribe nada encima."""
    ctx, pg = await B.contexto()
    await B.abrir(pg, cerrar_ventanas=False); vent = await B.ventana(pg); await pg.wait_for_timeout(1000)
    al = await B.almacen(pg); v1 = await B.raw(pg)
    await ctx.close()
    ctx, pg = await B.contexto(extra=[e1.JS_LECTURA_NULA_UNA_VEZ], datos={CLAVE: B.semilla})
    await B.abrir(pg, cerrar_ventanas=False); vent2 = await B.ventana(pg)
    al2 = await B.almacen(pg); v1b = await B.raw(pg)
    await B.boton(pg, 'Volver a abrir la app'); await pg.wait_for_timeout(6000); await B.cerrar_ventanas(pg)
    al3 = await B.almacen(pg)
    await ctx.close()
    return [
        C('Usuario nuevo: bienvenida y datos en el almacén nuevo', '«Pinta el mundo caminando»; almacén activo; youmap-v1 sin crear', f"{vent[:28]}; meta {bool((al['meta'] or {}).get('activo'))}; youmap-v1 {v1 is not None}",
          'Pinta el mundo' in vent and (al['meta'] or {}).get('activo') and v1 is None),
        C('Lectura nula al abrir: no se pisa youmap-v1 ni se activa el almacén', 'Aviso; youmap-v1 intacto; almacén sin activar', f"{vent2[:40]}; youmap-v1 {'intacto' if v1b == B.semilla else 'cambiado'}; meta {al2['meta']}",
          'No hemos podido leer' in vent2 and v1b == B.semilla and not al2['meta']),
        C('Al volver a abrir, migra los datos', f'{B.n_semilla} hexágonos en el almacén', str(al3['lectura'].get('recuentos', {}).get('hexagonos')), al3['lectura'].get('recuentos', {}).get('hexagonos') == B.n_semilla),
    ], {}

async def a10_importacion(B, archivo):
    """Importación con el almacén nuevo: con fallo no se anuncia; sin fallo se anuncia y queda guardada."""
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla})
    await B.abrir(pg)
    await pg.evaluate("window.__fallar = {diario: 'QuotaExceededError', copias: 'QuotaExceededError'}")
    msg = await e1.importar_sin_cerrar(B, pg, archivo)
    await pg.evaluate("window.__fallar = {}")
    await B.boton(pg, 'Reintentar'); msg2 = await B.ventana(pg); await B.cerrar_ventanas(pg)
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2); al = await B.almacen(pg2)
    await ctx.close()
    h = al['lectura'].get('recuentos', {}).get('hexagonos', 0)
    return [
        C('Con fallo: «Tu historial no se ha guardado»', 'Sin «¡Tu vida, pintada!»', msg[:60], 'no se ha guardado' in msg and '¡Tu vida, pintada!' not in msg),
        C('Reintentar: se guarda, se anuncia y sigue tras un cierre brusco', '«¡Tu vida, pintada!» y más hexágonos', f"«{msg2[:30]}»; {h} hexágonos", msg2.startswith('¡Tu vida, pintada!') and h > B.n_semilla),
    ], {}

async def n1_iphone(B):
    """Motor de archivos del iPhone (imitación del plugin): migración, diario, trozos grandes con emoji y línea de diario cortada."""
    rico = estado_rico(B.semilla)
    ctx, pg = await B.contexto(); await pg.goto(B.base + 'index.html'); await pg.wait_for_function('window.h3')
    rico['hex'] = await pg.evaluate("() => { const o = {}; for (const c of h3.gridDisk(h3.latLngToCell(40.4, -3.7, 9), 150)) o[c] = 1; return o; }")
    await ctx.close()
    txt = json.dumps(rico, ensure_ascii=False)
    ctx, pg = await B.contexto(nativo=True, datos={CLAVE: txt})
    await B.abrir(pg); await pg.wait_for_timeout(800)
    modo = await B.tm(pg, '[T.modo, T.motor, T.info.migracion || ""]')
    alm = await B.texto_almacen(pg); dif = dif_campos(rico, alm) if alm else ['(nada)']
    await B.paseo(pg); mem = await B.S(pg)
    archivos = await pg.evaluate("window.Capacitor.Plugins.TraceStore.info()")
    await pg.evaluate("window.__fsCortar = true")
    await B.paseo(pg, ln=-3.60)            # esta tanda se queda a medias (línea del diario cortada)
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2)
    mem2 = await B.S(pg2); al = await B.almacen(pg2)
    await ctx.close()
    tam = {f['name']: f['size'] for f in archivos['files']}
    return [
        C('Migra a archivos del iPhone', 'modo «nuevo», motor «nativo»', str(modo), modo[:2] == ['nuevo', 'nativo'] and not modo[2]),
        C('Copia grande en trozos con emoji y acentos', f"{len(rico['hex'])} hexágonos; copia de más de 1 M de caracteres; 0 campos distintos", f"copia-A {tam.get('copia-A.tm')} bytes; distintos {dif}", not set(dif) - AJUSTES_APP and tam.get('copia-A.tm', 0) > 1_000_000),
        C('Archivos esperados y ningún temporal a medias', 'copia-A, diario-A, estado; sin .tmp', str(sorted(tam)), {'copia-A.tm', 'diario-A.tm', 'estado.tm'} <= set(tam) and not any(k.endswith('.tmp') for k in tam)),
        C('Línea de diario cortada: se descarta y lo confirmado sigue', f"{len(mem['hex'])} hexágonos (lo guardado antes del corte)", f"{len(mem2['hex'])}; entradas malas {al['lectura'].get('diario')}",
          len(mem2['hex']) >= len(mem['hex']) and al['lectura'].get('diario', {}).get('malas', 0) >= 1),
    ], {'archivos': tam}

async def n2_iphone_copia_danada(B):
    """iPhone: falla la copia completa pero el diario no (los cambios están a salvo); falla todo (aviso); copia vigente dañada."""
    ctx, pg = await B.contexto(nativo=True, datos={CLAVE: B.semilla})
    await B.abrir(pg); await pg.wait_for_timeout(800)
    otro = json.loads(B.semilla); otro['name'] = 'iPhone'
    await B.cargar_estado(pg, json.dumps(otro)); await B.esperar_gen(pg, 2)
    await B.paseo(pg); await B.guardar_ya(pg)
    # 1) no se puede sustituir el archivo de la copia nueva: los cambios ya están en el diario
    await pg.evaluate("window.__fsFallarRenombrar = true")
    otro2 = dict(otro); otro2['name'] = 'Cargado sin copia completa'
    await B.cargar_estado(pg, json.dumps(otro2)); await pg.wait_for_timeout(1500)
    vent1 = await B.ventana(pg); await B.cerrar_ventanas(pg); pend = await B.tm(pg, '[T._forzar, T.info.copiaPendiente || ""]')
    await B.guardar_ya(pg); mem = await B.S(pg)
    # 2) falla todo (ni diario ni copia): aviso
    await pg.evaluate("window.__fsMuerto = true")
    await B.paseo(pg, ln=-3.62); await pg.wait_for_timeout(1500)
    await B.cerrar_ventanas(pg); await B.cerrar_ventanas(pg)      # el aviso va en cola detrás de los lugares sellados del paseo
    av_fallo = [a for a in await pg.evaluate('window.__avisos') if 'No se ha podido guardar' in a]; barra2 = await B.barra(pg)
    vent2 = f"ventanas: {av_fallo}; barra: {barra2[:24]}"; await B.cerrar_ventanas(pg)
    # 3) se daña la copia vigente y se vuelve a abrir
    cur = await B.tm(pg, 'T._cur')
    await pg.evaluate("L => { window.__fsMem['copia-' + L + '.tm'] = window.__fsMem['copia-' + L + '.tm'].slice(0, -20) + 'xxxxxxxxxxxxxxxxxxxx'; }", cur)
    await pg.evaluate("(async () => { const d = await new Promise(ok => { const r = indexedDB.open('mock-fs-iphone', 1); r.onsuccess = () => ok(r.result); }); await new Promise(ok => { const t = d.transaction('f', 'readwrite'); for (const k in window.__fsMem) t.objectStore('f').put(window.__fsMem[k], k); t.oncomplete = ok; }); })()")
    pg2 = await B.cierre_forzoso(ctx, pg); await B.abrir(pg2, cerrar_ventanas=False)
    av = await pg2.evaluate("window.__avisos"); await B.cerrar_ventanas(pg2)
    mem2 = await B.S(pg2)
    await ctx.close()
    dif = [k for k in dif_campos(mem, mem2) if k not in AJUSTES_APP]
    return [
        C('Falla la copia completa pero no el diario: guardado, sin falsa alarma, y copia pendiente', 'Sin aviso de fallo; copia completa marcada para reintentar', f"ventana «{vent1[:40]}»; pendiente {pend}", 'No se ha podido guardar' not in vent1 and pend[0] and 'Simulación' in pend[1]),
        C('Si falla todo, avisa', 'Ventana «No se ha podido guardar tu progreso» y barra', vent2, bool(av_fallo) and 'No se ha podido guardar' in barra2),
        C('Copia vigente dañada: se recupera lo último guardado', f"«{mem.get('name')}» y {len(mem['hex'])} hexágonos", f"«{mem2.get('name')}», {len(mem2['hex'])}; distintos {dif}; aviso {[a for a in av if 'recuperado' in a]}",
          mem2.get('name') == mem.get('name') and not dif and any('recuperado' in a for a in av)),
    ], {}

async def g1_sitios_hex(B):
    """Todos los sitios del código que cambian un hexágono lo apuntan para el diario (HEXD.add)."""
    src = open(os.path.join(b.RAIZ, 'index.html'), encoding='utf-8').read()
    sitios = [m.start() for m in re.finditer(r'S\.hex\[[^\]]+\]\s*(=(?!=)|\+\+|\+=|--|-=)', src)]
    sin = [src.count('\n', 0, i) + 1 for i in sitios if 'HEXD.add(' not in src[i:i + 60]]
    borrados = len(re.findall(r'delete S\.hex\[', src))
    return [C('Cada cambio de un hexágono queda apuntado', f'{len(sitios)} sitios, todos con HEXD.add; 0 borrados sueltos', f'sin apuntar en líneas {sin}; borrados sueltos {borrados}', not sin and not borrados and len(sitios) >= 2)], {}

PRUEBAS = {
    'M1': ('Migración: todos los campos y recuentos', m1_migracion_campos),
    'M2': ('Migración: copia exacta del original', m2_migracion_exacta),
    'M3': ('Migración interrumpida y reintento sin duplicar', m3_migracion_interrumpida),
    'M4': ('Cierres bruscos durante una migración grande', m4_migracion_cortes),
    'A1': ('Copias A/B: guardar y leer', a1_copias_ab),
    'A2': ('Una copia dañada', a2_una_copia_danada),
    'A3': ('Las dos copias dañadas', a3_dos_copias_danadas),
    'A4': ('Fallo al escribir en el almacén', a4_fallo_escritura),
    'A5': ('Cierre brusco durante una copia completa', a5_corte_en_copia),
    'A6': ('Un millón de hexágonos', a6_un_millon),
    'A7': ('Datos de un formato más nuevo', a7_formato_nuevo),
    'A8': ('Dos pestañas abiertas', a8_pestanas),
    'A9': ('Usuario nuevo y lectura fallida al abrir', a9_usuario_nuevo_y_lectura_nula),
    'A10': ('Importación con el almacén nuevo', a10_importacion),
    'N1': ('iPhone (imitación): migración, trozos y diario cortado', n1_iphone),
    'N2': ('iPhone (imitación): copia dañada y fallo al sustituir', n2_iphone_copia_danada),
    'G1': ('Código: cambios de hexágonos apuntados', g1_sitios_hex),
}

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

class Antiguo0(b.Banco):
    async def contexto(self, **kw):
        ctx, pg = await super().contexto(**kw); await ctx.add_init_script(SIN_IDB); return ctx, pg
class Antiguo1(e1.B1):
    async def contexto(self, *, extra=(), **kw):
        return await super().contexto(extra=(SIN_IDB, *extra), **kw)

def adaptar0(pruebas):
    """Las pruebas de banco.py esperan (B) o (B, archivo) según su nombre; se envuelven sin cambiarlas."""
    out = {}
    for k, (t, fn) in pruebas.items():
        if k in ('P3', 'P5'): out[k] = (t, (lambda f: (lambda B, archivo: f(B, archivo)))(fn))
        else: out[k] = (t, fn)
    return out

async def main():
    args = sys.argv[1:]; informe = None
    if '--informe' in args: i = args.index('--informe'); informe = args[i + 1]; del args[i:i + 2]
    anteriores = '--sin-anteriores' not in args
    elegidas = [a for a in args if not a.startswith('--')]
    httpd, base = b.servidor(); tmp = tempfile.mkdtemp(prefix='tm-etapa2-')
    archivo = os.path.join(tmp, 'location-history.json'); open(archivo, 'w').write(b.historial_google())
    resultados = {}
    async with b.async_playwright() as p:
        nav = await p.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        sel = {k: v for k, v in PRUEBAS.items() if not elegidas or k in elegidas}
        resultados.update(await correr(B2, sel, archivo, base, nav, tmp))
        if anteriores and not elegidas:
            print('\n===== Etapa 0 en modo antiguo (sin IndexedDB), sin cambiar las pruebas =====', flush=True)
            r0 = await correr(Antiguo0, adaptar0(b.PRUEBAS), archivo, base, nav, tmp, 'antiguo-')
            print('\n===== Etapa 1 en modo antiguo (sin IndexedDB), sin cambiar las pruebas =====', flush=True)
            r1 = await correr(Antiguo1, e1.PRUEBAS, archivo, base, nav, tmp, 'antiguo-')
            resultados.update({k.replace('antiguo-', 'antiguo-etapa0-'): v for k, v in r0.items()})
            resultados.update({k.replace('antiguo-', 'antiguo-etapa1-'): v for k, v in r1.items()})
        await nav.close()
    httpd.shutdown()
    def resumen(filtro):
        todas = [c for k, r in resultados.items() if filtro(k) for c in r['comprobaciones']]
        return {e: sum(1 for c in todas if c['estado'] == e) for e in ['CORRECTO', 'FALLA', 'FALLO REPRODUCIDO', 'ERROR DE PRUEBA']}
    r2 = resumen(lambda k: not k.startswith('antiguo-')); ra0 = resumen(lambda k: k.startswith('antiguo-etapa0-')); ra1 = resumen(lambda k: k.startswith('antiguo-etapa1-'))
    print(f"\nEtapa 2: {r2}\nEtapa 0 en modo antiguo: {ra0}\nEtapa 1 en modo antiguo: {ra1}")
    if informe:
        commit = os.popen(f'git -C "{b.RAIZ}" rev-parse --short HEAD').read().strip()
        dirty = ' (con cambios sin guardar en git)' if os.popen(f'git -C "{b.RAIZ}" status --porcelain -- index.html lib app').read().strip() else ''
        L = ['# Resultados de las pruebas de la etapa 2', '', f"Ejecutado el {datetime.datetime.now().strftime('%d/%m/%Y %H:%M')} sobre `{commit}`{dirty}, en Chromium (Playwright), app en local y sin internet.", '',
             f"- Etapa 2: {r2['CORRECTO']} correctas, {r2['FALLA']} fallan, {r2['ERROR DE PRUEBA']} errores de prueba.",
             f"- Etapa 0 en modo antiguo (sin IndexedDB): {ra0['CORRECTO']} correctas, {ra0['FALLO REPRODUCIDO']} fallos que siguen, {ra0['ERROR DE PRUEBA']} errores de prueba.",
             f"- Etapa 1 en modo antiguo (sin IndexedDB): {ra1['CORRECTO']} correctas, {ra1['FALLA']} fallan, {ra1['ERROR DE PRUEBA']} errores de prueba.", '']
        for k, r in resultados.items():
            L += [f"## {k}. {r['titulo']}", '', '| Comprobación | Esperado | Obtenido | Estado |', '| --- | --- | --- | --- |']
            L += [f"| {c['comprobacion']} | {c['esperado']} | {str(c['obtenido']).replace('|', '/')} | {c['estado']} |".replace('\n', ' ') for c in r['comprobaciones']]
            if r.get('detalle'): L += ['', '<details><summary>Datos medidos</summary>', '', '```json', json.dumps(r['detalle'], ensure_ascii=False, indent=1, default=str)[:4000], '```', '', '</details>']
            L += ['']
        open(informe, 'w').write('\n'.join(L) + '\n')
    if r2['ERROR DE PRUEBA'] or ra0['ERROR DE PRUEBA'] or ra1['ERROR DE PRUEBA']: sys.exit(2)
    if r2['FALLA'] or ra1['FALLA']: sys.exit(1)

if __name__ == '__main__':
    asyncio.run(main())
