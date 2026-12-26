#!/usr/bin/env python3
"""
Revisión nocturna (rama fase1-noche-revision, creada desde 4194fb0).

U1  Mensaje «Sin tu ubicación»: qué permiso hay que mirar, según el aparato.
U2  La barra amarilla no debe tapar el botón de capas.
F1  Franja negra del iPhone: alto que calcula la regla (Chromium no reproduce el fallo).
G1  Cambio de copia A → B → A con hexágonos y visitas, y cierre brusco tras cada cambio.
G2  Varios días de uso con GPS simulado, dos salidas al día y cierres distintos.
G3  Versión nueva → antigua (main) → nueva → antigua → nueva, caminando en todas.
G4  H24: ¿se recuerda la capa elegida (Provincias) al volver a abrir?
R1  H18: tamaño de cada apunte del diario con usuarios veteranos.
R2  H23: un millón de hexágonos (tiempos y tamaño).

Todo es Chromium con GPS simulado: NO es una prueba en un iPhone.

    python3 .github/pruebas-guardado/noche.py            # todo
    python3 .github/pruebas-guardado/noche.py U1 G2      # solo algunas
"""
import asyncio, json, os, sys, tempfile, time, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import banco as b
import correcciones as k
from banco import CLAVE
C = k.C

# GPS y reloj simulados. __dias: días que se adelanta el reloj; __gpsNo: el iPhone deniega la ubicación.
JS_GPS = r"""
(() => {
  const lee = c => { try { return localStorage.getItem(c); } catch (e) { return null; } };
  const mas = (+lee('__dias') || 0) * 86400000, D = Date;
  if (mas) { window.Date = class extends D { constructor(...a) { if (a.length) super(...a); else super(D.now() + mas); } static now() { return D.now() + mas; } }; }
  const oyentes = new Map(); let id = 0; window.__pedidas = 0;
  Object.defineProperty(navigator, 'geolocation', { configurable: true, value: {
    watchPosition(ok, no) { window.__pedidas++; const n = ++id; if (lee('__gpsNo') === '1') setTimeout(() => no && no({ code: 1, message: 'denegado' }), 20); else oyentes.set(n, ok); return n; },
    clearWatch(n) { oyentes.delete(n); }, getCurrentPosition(ok, no) { no && no({ code: 2 }); } } });
  window.__gps = pts => { for (const p of pts) for (const f of [...oyentes.values()]) f({ coords: { latitude: p[0], longitude: p[1], accuracy: 8, altitude: null, speed: null }, timestamp: Date.now() - (pts.length - 1 - p[2]) * 30000 }); return oyentes.size; };
  /* cuenta aparte, sin usar el código de la app: hexágonos por los que pasa la ruta (tramos de 15 m como mucho) */
  window.__ruta = pts => { const out = []; const mete = (a, o) => { const c = h3.latLngToCell(a, o, 9); if (out[out.length - 1] !== c) out.push(c); }; mete(pts[0][0], pts[0][1]);
    const R = 6371000, r = x => x * Math.PI / 180;
    for (let i = 1; i < pts.length; i++) { const [a, o] = pts[i - 1], [a2, o2] = pts[i]; const d = 2 * R * Math.asin(Math.sqrt(Math.sin(r(a2 - a) / 2) ** 2 + Math.cos(r(a)) * Math.cos(r(a2)) * Math.sin(r(o2 - o) / 2) ** 2)); const n = Math.max(1, Math.ceil(d / 15)); for (let j = 1; j <= n; j++) mete(a + (a2 - a) * j / n, o + (o2 - o) * j / n); }
    return out; };
})();
"""

def ruta(la, ln, n=25, m=50, vuelta=False):
    pts = [[la, ln + i * m / (111320 * 0.7612)] for i in range(n)]
    if vuelta: pts.reverse()
    return [[p[0], p[1], i] for i, p in enumerate(pts)]

def visitas(o): return sum(o['hex'].values())
def dias_v(o): return sum(d.get('v', 0) for d in o['days'].values())
def dias_h(o): return sum(d.get('h', 0) for d in o['days'].values())
def dias_km(o): return sum(d.get('km', 0) for d in o['days'].values())

async def andar(B, pg, pts):
    """Una salida: devuelve los hexágonos esperados, contados aparte."""
    await B.esperar(pg, "window.__pedidas > 0", 15)
    n = await pg.evaluate("p => window.__gps(p)", pts); assert n == 1, f'oyentes del GPS: {n}'
    await pg.wait_for_timeout(1700); await B.cerrar_ventanas(pg); await pg.wait_for_timeout(300)
    return await pg.evaluate("p => window.__ruta(p)", pts)

def sumar(modelo, celdas):
    for c in celdas: modelo[c] = modelo.get(c, 0) + 1

async def nuevo_ctx(B, ua=None, ancho=390, alto=844, datos=None, extra=()):
    kw = {'user_agent': ua} if ua else {}
    ctx = await B.b.new_context(viewport={'width': ancho, 'height': alto}, **kw); await ctx.route('**/*', B._solo_local)
    for js in (b.JS_AVISOS, *extra): await ctx.add_init_script(js)
    pg = await ctx.new_page(); pg.errores = []
    if datos:
        await pg.goto(B.base + 'licenses/fflate.txt'); await pg.evaluate("d => { for (const c in d) localStorage.setItem(c, d[c]); }", datos)
    return ctx, pg

IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Mobile/15E148 Safari/604.1'
CHROME_IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/143.0.0.0 Mobile/15E148 Safari/604.1'
ANDROID = 'Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Mobile Safari/537.36'

async def u1_ubicacion(B):
    out = []
    async def texto(ua):
        ctx, pg = await nuevo_ctx(B, ua, datos={CLAVE: B.semilla, '__gpsNo': '1'}, extra=(JS_GPS,)); await B.abrir(pg)
        await pg.evaluate("document.querySelector('#loc').click()"); await pg.wait_for_timeout(1500)
        t = await pg.evaluate("(document.querySelector('#modal.open #mbox') || {innerText: ''}).innerText.replace(/\\s+/g, ' ')")
        alto = await pg.evaluate("(() => { const m = document.querySelector('#modal.open #mbox'); if (!m) return null; const r = m.getBoundingClientRect(); return [Math.round(r.top), Math.round(r.bottom), innerHeight]; })()")
        o = await B.texto_guardado(pg); await ctx.close(); return t, alto, o
    t, alto, o = await texto(IPHONE)
    out.append(C('iPhone: dice exactamente qué permiso mirar', 'Localización › Sitios web de Safari › Cuando se use la app', t[:330], 'Sin tu ubicación' in t and 'Sitios web de Safari' in t and 'Cuando se use la app' in t))
    out.append(C('iPhone: la ventana cabe en la pantalla', 'Entera', str(alto), bool(alto) and alto[0] >= 0 and alto[1] <= alto[2]))
    out.append(C('No cambia el progreso', f'{B.n_semilla} hexágonos', str(o), o == B.n_semilla))
    t, _, _ = await texto(CHROME_IPHONE)
    out.append(C('Chrome de iPhone: no manda a «Sitios web de Safari»', 'Habla del navegador', t[:260], 'Sin tu ubicación' in t and 'Sitios web de Safari' not in t and 'navegador' in t))
    t, _, _ = await texto(ANDROID)
    out.append(C('Android: no habla de ajustes del iPhone', 'Habla del navegador', t[:260], 'Sin tu ubicación' in t and 'iPhone' not in t and 'navegador' in t))
    return out, {}

async def u2_barra(B):
    out = []
    JS_LAY = "(() => { const q = document.querySelector('#lay'), r = q.getBoundingClientRect(), e = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2), s = document.querySelector('#savebar'), a = s && s.getBoundingClientRect(); return { libre: !!e && (e === q || q.contains(e)), lay: [r.top, r.bottom], barra: a && [Math.round(a.top), Math.round(a.bottom)], dentro: r.left >= 0 && r.right <= innerWidth }; })()"
    for ancho, alto in [(320, 568), (375, 667), (402, 874), (430, 932)]:
        ctx, pg = await nuevo_ctx(B, ancho=ancho, alto=alto, datos={CLAVE: B.semilla, '__migFalla': '1', '__gpsNo': '0'}, extra=(JS_GPS, k.JS_MIG_FALLA))
        await B.abrir(pg, cerrar_ventanas=False); await B.esperar(pg, "document.querySelector('#savebar')", 15)
        await pg.evaluate("[...document.querySelectorAll('#modal.open [data-m]')].find(x => /Guardar una copia/.test(x.textContent)) && document.querySelector('#modal').click()"); await pg.wait_for_timeout(400)
        for _ in range(6):   # se cierran las ventanas sin pulsar «Entendido» del aviso, que quitaría la barra
            if not await pg.evaluate("!!document.querySelector('#modal.open')"): break
            await pg.evaluate("document.querySelector('#modal').click()"); await pg.wait_for_timeout(250)
        v = await pg.evaluate(JS_LAY)
        out.append(C(f'{ancho}×{alto}, aviso de migración: el botón de capas se puede tocar', 'Libre y dentro de la pantalla', str(v), v['libre'] and v['dentro'] and bool(v['barra'])))
        await pg.evaluate("document.querySelector('#lay').click()"); await pg.wait_for_timeout(300)
        p = await pg.evaluate("(() => { const p = document.querySelector('#layp'), s = document.querySelector('#savebar'), r = p.getBoundingClientRect(), a = s.getBoundingClientRect(), n = document.querySelector('#nav').getBoundingClientRect(); return { abierto: !p.hidden, arriba: Math.round(r.top), barraAbajo: Math.round(a.bottom), abajo: Math.round(r.bottom), alto: innerHeight, nav: Math.round(n.top) }; })()")
        out.append(C(f'{ancho}×{alto}: el panel de capas no queda debajo de la barra', 'Empieza después de la barra y cabe', str(p), p['abierto'] and p['arriba'] >= p['barraAbajo'] and p['abajo'] <= p['alto']))
        await pg.evaluate("document.body.click()")
        # la barra con más texto (dos botones): no se ha podido guardar
        await pg.evaluate("(() => { const p = Storage.prototype.setItem; Storage.prototype.setItem = function (c, v) { if (c === 'youmap-v1') throw new DOMException('x', 'QuotaExceededError'); return p.call(this, c, v); }; dispatchEvent(new Event('pagehide')); })()"); await pg.wait_for_timeout(900)
        for _ in range(6):
            if not await pg.evaluate("!!document.querySelector('#modal.open')"): break
            await pg.evaluate("document.querySelector('#modal').click()"); await pg.wait_for_timeout(250)
        v = await pg.evaluate(JS_LAY); out.append(C(f'{ancho}×{alto}, «No se ha podido guardar»: el botón de capas se puede tocar', 'Libre', str(v), v['libre'] and v['dentro'] and bool(v['barra'])))
        await ctx.close()
    ctx, pg = await nuevo_ctx(B, datos={CLAVE: B.semilla}, extra=(JS_GPS,)); await B.abrir(pg); v = await pg.evaluate(JS_LAY); await ctx.close()
    out.append(C('Sin barra, el botón de capas sigue donde estaba', 'Arriba a 14 px', str(v), round(v['lay'][0]) == 14 and not v['barra']))
    return out, {}

async def g1_copias(B):
    out = []
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla}, extra=(JS_GPS,)); await B.abrir(pg)
    est = "(async () => { const v = await window.__almacen(); return { cur: TMStore._cur, gen: TMStore._gen, jn: TMStore._jn }; })()"
    vistos, mal = [], []
    for vuelta in range(3):
        r = await pg.evaluate("""async v => { const S = TMStore._S, cs = Object.keys(S.hex), T = TMStore, d0 = T._cur; let i = 0, fallos = 0;
          while (T._cur === d0 && i < 600) { const c = i % 7 === 0 ? h3.gridDisk(h3.latLngToCell(41 + v + i / 900, 1, 9), 0)[0] : cs[i % cs.length];
            S.hex[c] = (S.hex[c] || 0) + 1; S.xp += 5; S.days['2026-01-0' + (v + 1)] = { h: 0, km: 0, ch: 0, rv: 0, m: 0, v: i }; if (!await T.guardar(S, new Set([c]))) fallos++; i++; }
          return { de: d0, a: T._cur, gen: T._gen, guardados: i, fallos }; }""", vuelta)
        vistos.append(r); mem = await pg.evaluate("JSON.stringify(TMStore._S)")
        dos = await pg.evaluate("""(async () => { const db = await new Promise((ok, ko) => { const r = indexedDB.open('tracemap-almacen'); r.onsuccess = () => ok(r.result); r.onerror = () => ko(r.error); }); const g = k => new Promise(ok => { db.transaction('copias').objectStore('copias').get(k).onsuccess = e => ok(e.target.result); }); const A = await g('A'), B = await g('B'); db.close(); const f = x => x ? [x.hdr.gen, TMStore._probar.valida(x)] : null; return { A: f(A), B: f(B) }; })()""")
        pg = await B.cierre_forzoso(ctx, pg); await B.abrir(pg)
        tras = json.loads(await pg.evaluate("TMStore.leerGuardado()")); m = json.loads(mem); bt = await B.boot(pg)
        d = [x for x in m if json.dumps(m[x], sort_keys=True) != json.dumps(tras.get(x), sort_keys=True) and x not in ('pos', 'gpsNo', 'seen', 'gps')]
        ok = r['de'] != r['a'] and not r['fallos'] and not d and not bt['lock'] and not bt['recuperado'] and dos['A'] and dos['B'] and not dos['A'][1] and not dos['B'][1]
        out.append(C(f"Cambio {r['de']} → {r['a']} y cierre brusco: no se pierde nada", 'Las dos copias válidas; mismos hexágonos, visitas, XP y días; sin avisos', f"{r}; copias {dos}; {len(tras['hex'])} hex, {visitas(tras)} visitas, {tras['xp']} XP; distintos {d}; {bt}", bool(ok)))
    out.append(C('Se alternan las dos copias', 'A→B→A→B', ' '.join(f"{x['de']}→{x['a']}" for x in vistos), [x['a'] for x in vistos] == ['B', 'A', 'B']))
    # la copia recién estrenada se daña: se usa la otra con sus apuntes
    mem = await pg.evaluate("(async () => { const S = TMStore._S, c = Object.keys(S.hex)[3]; S.hex[c]++; S.xp += 5; await TMStore.guardar(S, new Set([c])); return JSON.stringify(S); })()")
    await pg.evaluate("""(async () => { const db = await new Promise(ok => { const r = indexedDB.open('tracemap-almacen'); r.onsuccess = () => ok(r.result); }); await new Promise(ok => { const t = db.transaction('copias', 'readwrite'), s = t.objectStore('copias'); s.get(TMStore._cur).onsuccess = e => { const x = e.target.result; x.hex = x.hex.slice(0, -5) + '9}'; s.put(x, TMStore._cur); }; t.oncomplete = ok; }); db.close(); })()""")
    pg = await B.cierre_forzoso(ctx, pg); await B.abrir(pg, cerrar_ventanas=False); bt = await B.boot(pg); await B.cerrar_ventanas(pg)
    tras = json.loads(await pg.evaluate("JSON.stringify(TMStore._S)")); m = json.loads(mem)
    out.append(C('Si se daña la copia nueva, se recupera todo con la otra', f"{len(m['hex'])} hex, {visitas(m)} visitas, {m['xp']} XP", f"{len(tras['hex'])} hex, {visitas(tras)} visitas, {tras['xp']} XP; {bt}", m['hex'] == tras['hex'] and m['xp'] == tras['xp']))
    await ctx.close(); return out, {'cambios': vistos}

async def g2_dias(B):
    out = []; seed = json.loads(B.semilla); modelo = dict(seed['hex'])
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla, '__dias': '1'}, extra=(JS_GPS,)); err = []; saltos = []; previo = None; n = 0
    for dia in range(1, 11):
        for salida in (0, 1):
            await B.abrir(pg); err += pg.errores
            if previo is not None:
                S0 = json.loads(await pg.evaluate("TMStore.leerGuardado()"))
                dif = [x for x in previo if json.dumps(previo[x], sort_keys=True) != json.dumps(S0.get(x), sort_keys=True) and x not in ('pos', 'gpsNo', 'seen', 'gps')]
                if dif: saltos.append((dia, salida, dif))
            pts = ruta(40.4168 + 0.004 * (dia % 6), -3.655, vuelta=bool(salida)); sumar(modelo, await andar(B, pg, pts)); n += 1
            previo = json.loads(await pg.evaluate("JSON.stringify(TMStore._S)"))
            sig = dia + (1 if salida else 0); await B.poner(pg, '__dias', str(sig))
            if (dia + salida) % 3 == 0: pg = await B.cierre_forzoso(ctx, pg)       # cierre brusco
            elif (dia + salida) % 3 == 1: await B.guardar_ya(pg); await pg.close(); pg = await ctx.new_page(); pg.errores = []   # salir de la app
            else: await pg.wait_for_timeout(200)                                                                               # sigue abierta y se recarga
    await B.abrir(pg); T = json.loads(await pg.evaluate("TMStore.leerGuardado()")); g = await B.tm(pg, '[T._gen, T._jn, T.modo]')
    dif = [c for c in set(T['hex']) | set(modelo) if T['hex'].get(c, 0) != modelo.get(c, 0)]
    out.append(C('Ningún cambio se pierde entre una apertura y la siguiente', '20 aperturas, 0 diferencias', f'{n} salidas; diferencias {saltos}', not saltos))
    out.append(C('Visitas: igual que la cuenta hecha aparte, hexágono a hexágono', f"{len(modelo)} hexágonos, {sum(modelo.values())} visitas", f"{len(T['hex'])} hexágonos, {visitas(T)} visitas; {len(dif)} distintos", not dif))
    out.append(C('Los días suman lo mismo que el total', f"visitas {visitas(T)}, hexágonos {len(T['hex'])}, km {T['km']:.3f}", f"visitas {dias_v(T)}, hexágonos {dias_h(T)}, km {dias_km(T):.3f}", dias_v(T) == visitas(T) and dias_h(T) == len(T['hex']) and abs(dias_km(T) - T['km']) < 1e-6))
    out.append(C('Un apunte por día y racha seguida', '11 días; racha 11', f"{len(T['days'])} días; racha {T['streak']}", len(T['days']) == 11 and T['streak'] == 11))
    out.append(C('Los datos antiguos no se tocan y no hay errores', 'youmap-v1 idéntico; 0 errores', f"{'idéntico' if await B.raw(pg) == B.semilla else 'cambiado'}; {err}; {g}", await B.raw(pg) == B.semilla and not err))
    # abrir y cerrar sin moverse
    a = visitas(T); await andar(B, pg, ruta(40.4168, -3.655, n=1)); await B.guardar_ya(pg)
    for _ in range(3): await B.abrir(pg); await andar(B, pg, ruta(40.4168, -3.655, n=1)); await B.guardar_ya(pg)
    d = visitas(json.loads(await pg.evaluate("TMStore.leerGuardado()"))) - a
    await ctx.close(); return out, {'abrir_4_veces_en_el_mismo_sitio_suma_visitas': d}

async def g3_antigua(B):
    out = []; seed = json.loads(B.semilla); modelo = dict(seed['hex'])
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla}, extra=(JS_GPS,))
    async def nueva(pts, boton=None):
        p = await ctx.new_page(); p.errores = []; await B.abrir(p, cerrar_ventanas=False); v = ''
        if boton: v = await B.ventana_con(p, 'Progreso de una versión anterior'); await B.boton(p, boton); await p.wait_for_timeout(1500)
        await B.cerrar_ventanas(p)
        if pts: sumar(modelo, await andar(B, p, pts))
        await B.guardar_ya(p); o = json.loads(await p.evaluate("TMStore.leerGuardado()")); await p.close(); return o, v
    async def vieja(pts):
        p = await ctx.new_page(); p.errores = []; await p.goto(B.base + 'old/index.html'); await p.wait_for_timeout(6000); await B.cerrar_ventanas(p)
        ve = json.loads(await B.raw(p)); sumar(modelo, await andar(B, p, pts)); await B.salir_de_la_app(p); await p.wait_for_timeout(500); o = json.loads(await B.raw(p)); await p.close(); return ve, o
    N1, _ = await nueva(ruta(40.4168, -3.655))
    ve1, O1 = await vieja(ruta(40.4168, -3.655, vuelta=True))          # la antigua pasa por los MISMOS hexágonos
    out.append(C('Al volver a la antigua se ve el progreso de antes de migrar, no el nuevo', 'Los hexágonos de la semilla (dato para el plan de vuelta atrás)', f"antigua {len(ve1['hex'])}; nueva {len(N1['hex'])}", len(ve1['hex']) == len(seed['hex']) and len(N1['hex']) > len(seed['hex'])))
    N1b, _ = await nueva(None, 'Decidir más tarde')
    out.append(C('La antigua no pisa lo de la nueva', 'Todo lo de la nueva sigue', f"{len(N1b['hex'])} hex, {visitas(N1b)} visitas, {N1b['xp']} XP", N1b['hex'] == N1['hex'] and N1b['xp'] == N1['xp']))
    N2, v = await nueva(ruta(40.4208, -3.655), 'Añadirlo a mi progreso')
    dif = [c for c in set(N2['hex']) | set(modelo) if N2['hex'].get(c, 0) != modelo.get(c, 0)]
    out.append(C('Al volver a la nueva, avisa y suma lo de la antigua una sola vez', f"{len(modelo)} hex, {sum(modelo.values())} visitas", f"{len(N2['hex'])} hex, {visitas(N2)} visitas; distintos {len(dif)}; aviso {bool(v)}", not dif and bool(v)))
    _, O2 = await vieja(ruta(40.4248, -3.655))
    N3, _ = await nueva(ruta(40.4168, -3.655), 'Añadirlo a mi progreso')
    dif = [c for c in set(N3['hex']) | set(modelo) if N3['hex'].get(c, 0) != modelo.get(c, 0)]
    out.append(C('Segunda ida y vuelta: tampoco pierde ni duplica', f"{len(modelo)} hex, {sum(modelo.values())} visitas", f"{len(N3['hex'])} hex, {visitas(N3)} visitas; distintos {len(dif)}", not dif))
    p = await ctx.new_page(); p.errores = []; await B.abrir(p, cerrar_ventanas=False); av = [a for a in await B.avisos_ventana(p) if 'versión anterior' in a]; await B.cerrar_ventanas(p); F = json.loads(await p.evaluate("TMStore.leerGuardado()"))
    out.append(C('Al abrir otra vez no vuelve a preguntar ni a sumar', 'Igual', f"avisos {len(av)}; {len(F['hex'])} hex, {visitas(F)} visitas, {F['xp']} XP", not av and F['hex'] == N3['hex'] and F['xp'] == N3['xp']))
    out.append(C('Los km y las visitas de los días también cuadran', f"visitas {visitas(F)}; km {F['km']:.3f}", f"visitas {dias_v(F)}; km {dias_km(F):.3f}", dias_v(F) == visitas(F) and abs(dias_km(F) - F['km']) < 1e-6))
    await ctx.close(); return out, {'xp': [N1['xp'], O1['xp'], N2['xp'], O2['xp'], N3['xp']]}

async def g4_capa(B):
    out = []
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla}, extra=(JS_GPS,)); await B.abrir(pg)
    for capa, nombre in [('region', 'Provincias'), ('country', 'Países')]:
        await pg.evaluate("document.querySelector('#lay').click()"); await pg.wait_for_timeout(300)
        op = await pg.evaluate("[...document.querySelectorAll('#layp [data-ov]')].map(x => x.dataset.ov)"); tg = await pg.evaluate("document.querySelectorAll('#layp [data-tg]').length")
        await pg.evaluate("c => document.querySelector('#layp [data-ov=' + c + ']').click()", capa); await pg.wait_for_timeout(1300)
        pg = await B.cierre_forzoso(ctx, pg); await B.abrir(pg); await pg.evaluate("document.querySelector('#lay').click()"); await pg.wait_for_timeout(300)
        on = await pg.evaluate("(document.querySelector('#layp [data-ov].on') || {dataset: {}}).dataset.ov"); await pg.evaluate("document.body.click()")
        out.append(C(f'Se elige «{nombre}», se cierra de golpe y se vuelve a abrir', f'Sigue «{nombre}»', f'capa {on}; opciones {op}; interruptores {tg}', on == capa))
    await ctx.close(); return out, {}

def veterano(seed, anios, hexs):
    o = json.loads(seed); d0 = datetime.date.today()
    for i in range(365 * anios): o['days'][(d0 - datetime.timedelta(days=i)).isoformat()] = {'h': 3, 'km': 4.123456789, 'ch': 1, 'rv': 1, 'm': 0, 'v': 14}
    o['mons'] = {f'm{i}': 1700000000000 + i for i in range(400 * anios)}; o['chests'] = {f'89{i:013x}': 1700000000000 + i for i in range(300 * anios)}
    return o

async def r1_apuntes(B):
    out, med = [], {}
    for anios in (1, 5, 10):
        o = veterano(B.semilla, anios, 0)
        ctx, pg = await B.contexto(datos={CLAVE: json.dumps(o)}, extra=(JS_GPS,)); await B.abrir(pg)
        r = await pg.evaluate("""async () => { const T = TMStore, S = T._S, c = Object.keys(S.hex)[0], k = Object.keys(S.days)[0]; const j0 = T._jb, n0 = T._jn, g0 = T._gen; const t = []; for (let i = 0; i < 40; i++) { S.hex[c]++; S.xp += 5; S.days[k].v++; const a = performance.now(); await T.guardar(S, new Set([c])); t.push(performance.now() - a); } t.sort((a, b) => a - b); return { bytes: Math.round((T._jb - j0) / (T._jn - n0 || 1)), mediana_ms: +t[20].toFixed(1), peor_ms: +t[39].toFixed(1), copias: T._gen - g0 }; }""")
        r['MB_por_400_visitas'] = round(r['bytes'] * 400 / 1e6, 1); r['visitas_por_copia'] = min(400, int(4e6 / max(1, r['bytes']))); med[f'{anios} años'] = r; await ctx.close()
    v = med['10 años']; out.append(C('H18: con 10 años de uso, cada visita se guarda sin parones', 'Menos de 100 ms de mediana', json.dumps(med, ensure_ascii=False), v['mediana_ms'] < 100))
    return out, med

async def r2_millon(B):
    ctx, pg = await B.contexto(datos={CLAVE: B.semilla}, extra=(JS_GPS,)); await B.abrir(pg)
    r = await pg.evaluate("""async () => { const T = TMStore, S = T._S; const t0 = performance.now(); const base = h3.getRes0Cells(), hex = {}; let n = 0;
      /* manchas de hexágonos vecinos repartidas por el mundo, con visitas variadas, como los viajes de una persona */
      for (let i = 0; n < 1e6; i++) { const c = h3.latLngToCell(-55 + (i * 37.7) % 120, -180 + (i * 61.3) % 360, 9); for (const q of h3.gridDisk(c, 40)) if (!(q in hex)) { hex[q] = 1 + (n * 7919) % 30; if (++n >= 1e6) break; } }
      const gen = performance.now() - t0; S.hex = hex; const a = performance.now(); const ok = await T.guardar(S); const copia = performance.now() - a; const c0 = Object.keys(hex)[5]; S.hex[c0]++; const b1 = performance.now(); const ok2 = await T.guardar(S, new Set([c0])); const apunte = performance.now() - b1;
      const e = navigator.storage && navigator.storage.estimate ? (await navigator.storage.estimate()).usage : 0; return { ok, ok2, generar_s: +(gen / 1000).toFixed(1), copia_s: +(copia / 1000).toFixed(1), apunte_ms: +apunte.toFixed(1), uso_MB: Math.round(e / 1e6), memoria_MB: performance.memory ? Math.round(performance.memory.usedJSHeapSize / 1e6) : null, suma: Object.values(S.hex).reduce((x, y) => x + y, 0) }; }""")
    pg = await B.cierre_forzoso(ctx, pg); t0 = time.time(); await pg.goto(B.base + 'index.html')
    listo = await B.esperar(pg, "!!(window.TMStore && TMStore._S && TMStore._S.hex && document.querySelector('#hud, #nav') && window.__TM_BOOT)", 180); seg = time.time() - t0
    q = await pg.evaluate("[Object.keys(TMStore._S.hex).length, Object.values(TMStore._S.hex).reduce((x, y) => x + y, 0), (window.__TM_BOOT || {}).lock || '']") if listo else None
    await ctx.close(); r['arranque_s'] = round(seg, 1)
    return [C('H23: un millón de hexágonos se guardan, sobreviven a un cierre brusco y se vuelven a leer', '1.000.000 y las mismas visitas', f'{q}; {r}', bool(q) and q[0] == 1000000 and q[1] == r['suma'] and not q[2] and r['ok'] and r['ok2'])], r

async def f1_franja(B):
    """La regla de la franja negra, con la app abierta como instalada (display-mode: standalone).
    Chromium no tiene el fallo de iOS: se le da la misma situación (página de 812, pantalla de 874, margen de 62) y se mira el alto que calcula.
    NO demuestra que la franja desaparezca en un iPhone."""
    out = []
    async def medir(alto, margen, lvh, instalada=True):
        kw = dict(viewport={'width': 402, 'height': alto}, args=['--app=' + B.base + 'licenses/fflate.txt'], channel='chromium') if instalada else dict(viewport={'width': 402, 'height': alto})
        ctx = await B.b.browser_type.launch_persistent_context(tempfile.mkdtemp(), service_workers='block', **kw); await asyncio.sleep(1.5)
        async def pagina(rt):   # Chromium no distingue pantalla y página: se le dice cuánto mide la pantalla
            x = await rt.fetch(); await rt.fulfill(response=x, body=(await x.text()).replace('100lvh', f'{lvh}px'))
        await ctx.route('**/*', B._solo_local); await ctx.route('**/index.html', pagina)
        pg = ctx.pages[0]; pg.errores = []; await ctx.add_init_script(b.JS_AVISOS); await ctx.add_init_script(JS_GPS)
        await pg.goto(B.base + 'licenses/fflate.txt'); await pg.evaluate("s => localStorage.setItem('youmap-v1', s)", B.semilla)
        c = await ctx.new_cdp_session(pg); await c.send('Emulation.setSafeAreaInsetsOverride', {'insets': {'top': margen, 'bottom': 34}})
        await B.abrir(pg); POS = "['#map', '#nav', '#lay', '#hud'].map(s => { const e = document.querySelector(s); return e ? Math.round(e.getBoundingClientRect().top) : null; }).join()"
        antes = await pg.evaluate(POS)
        # con el dedo (gesto real) y con la rueda, sobre el menú y sobre el mapa
        for y in (alto - 40, 300):
            await c.send('Input.synthesizeScrollGesture', {'x': 200, 'y': y, 'yDistance': -200, 'gestureSourceType': 'touch', 'speed': 1200}); await pg.mouse.move(200, y); await pg.mouse.wheel(0, 300); await pg.wait_for_timeout(250)
        dedo = await pg.evaluate('scrollY')
        # peor caso: algo la desplaza por código (por ejemplo, al abrir el teclado)
        await pg.evaluate("scrollTo(0, 400)"); await pg.wait_for_timeout(300); forzada = await pg.evaluate(POS)
        v = await pg.evaluate("(() => { const q = s => document.querySelector(s).getBoundingClientRect(); return { instalada: matchMedia('(display-mode:standalone)').matches, pagina: document.documentElement.getBoundingClientRect().height, ventana: innerHeight, mapa: q('#map').height, menu: Math.round(q('#nav').bottom), ancho: document.documentElement.scrollWidth <= innerWidth }; })()")
        v['con_el_dedo'] = dedo; v['se_mueve_algo'] = antes != forzada; await ctx.close(); return v
    casos = [('Como tu iPhone (página 812, pantalla 874, margen 62)', 812, 62, 874, True, 874), ('iPhone sin el fallo (página ya de 874)', 874, 62, 874, True, 874),
             ('Móvil sin margen arriba', 667, 0, 667, True, 667), ('Navegador normal, sin instalar', 812, 62, 874, False, 812)]
    for n, alto, margen, lvh, inst, esp in casos:
        v = await medir(alto, margen, lvh, inst)
        out.append(C(n, f'Página de {esp}; no se desplaza con el dedo ni se mueve nada; menú dentro', str(v), v['instalada'] == inst and round(v['pagina']) == esp and v['con_el_dedo'] == 0 and not v['se_mueve_algo'] and v['mapa'] == alto and v['menu'] <= alto and v['ancho']))
    return out, {}

class BN(k.B3):
    async def texto_guardado(self, pg):
        t = await pg.evaluate("window.TMStore && TMStore.modo === 'nuevo' ? TMStore.leerGuardado() : localStorage.getItem('youmap-v1')"); return len(json.loads(t)['hex'])

PRUEBAS = {
    'U1': ('Mensaje «Sin tu ubicación»', u1_ubicacion), 'U2': ('La barra amarilla y el botón de capas', u2_barra),
    'F1': ('Franja negra: alto de la página como app instalada', f1_franja),
    'G1': ('Cambio de copia A y B', g1_copias), 'G2': ('Diez días de uso, dos salidas al día', g2_dias), 'G3': ('Nueva → antigua → nueva, dos veces', g3_antigua),
    'G4': ('H24: la capa elegida se recuerda', g4_capa), 'R1': ('H18: apuntes de usuarios veteranos', r1_apuntes), 'R2': ('H23: un millón de hexágonos', r2_millon),
}

async def main():
    eleg = [a for a in sys.argv[1:] if not a.startswith('--')]; tmp = tempfile.mkdtemp(prefix='tm-noche-'); d, commit = k.preparar_antigua(tmp); httpd, base = k.servidor_con_antigua(d)
    async with b.async_playwright() as p:
        nav = await p.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        res = await k.correr(BN, {x: y for x, y in PRUEBAS.items() if not eleg or x in eleg}, None, base, nav, tmp); await nav.close()
    httpd.shutdown(); T = [c['estado'] for r in res.values() for c in r['comprobaciones']]
    for x, r in res.items():
        if r['detalle']: print('\nMedido en', x, json.dumps(r['detalle'], ensure_ascii=False)[:1500])
    print('\nNoche:', {e: T.count(e) for e in ['CORRECTO', 'FALLA', 'ERROR DE PRUEBA']}, '· versión antigua:', commit); sys.exit(1 if len(T) != T.count('CORRECTO') else 0)

if __name__ == '__main__': asyncio.run(main())
