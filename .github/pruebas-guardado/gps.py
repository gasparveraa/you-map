#!/usr/bin/env python3
"""
Etapa 3: el GPS nativo no pierde puntos ni los cuenta dos veces.

El plugin se IMITA en el navegador con la regla nueva de TraceGeo.swift: take() entrega los puntos sin borrarlos y ack() borra
los que la app ya ha guardado. La lista sobrevive a cerrar la app (aquí, en localStorage). NO es un iPhone ni el código Swift.

    python3 .github/pruebas-guardado/gps.py [prueba...]
    --antes: con el plugin que borra al entregar; se usa con el index.html anterior para ver que las pruebas detectan el problema
"""
import asyncio, datetime, json, os, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import banco as b, correcciones as k, noche as n
C = k.C
JS_TG = r"""
(() => {
  const K = '__tgLista', lee = () => JSON.parse(localStorage.getItem(K) || '{"b":"lista-1","s":0,"a":0,"p":[]}'), pon = l => localStorage.setItem(K, JSON.stringify(l));
  const L = {}; window.__tg = { tomas: 0, acks: 0 };
  const tg = {
    start: async () => ({ auth: 'always' }), stop: async () => {}, status: async () => ({ auth: 'always', mode: 'paint', still: false }), setPlaces: async () => {}, openSettings: async () => {}, avisoPoner: async o => { window.__aviso = o.on; return { on: o.on && !window.__sinNotis }; },
    take: async o => { window.__tg.tomas++; const l = lee(), d = o.b === l.b ? o.after : 0, q = l.p.filter(p => p.n > d); if (window.__tgTarda) await new Promise(r => setTimeout(r, window.__tgTarda)); return { b: l.b, ack: l.a, points: q.slice(0, o.max), more: q.length > o.max }; },
    ack: async o => { if (window.__tgSinAck) throw new Error('corte antes del ack'); const l = lee(); if (o.b !== l.b) return; l.p = l.p.filter(p => p.n > o.n); l.a = Math.max(l.a, o.n); pon(l); window.__tg.acks++; },
    drain: async () => { if (!window.__tgAntes) throw new Error('no se debe usar'); window.__tg.tomas++; const l = lee(), q = l.p; l.p = []; pon(l); return { points: q }; },
    addListener: (e, f) => { (L[e] = L[e] || []).push(f); return Promise.resolve({ remove() {} }); },
  };
  window.Capacitor = { isNativePlatform: () => true, getPlatform: () => 'ios', registerPlugin: () => tg, Plugins: { TraceGeo: tg } };
  /* lo que hace el iPhone al recibir posiciones, con la app abierta o cerrada */
  window.__tgMeter = (pts, avisa) => { const l = lee(); for (const p of pts) l.p.push({ ...p, n: ++l.s }); pon(l); if (avisa) (L.points || []).forEach(f => f({})); };
  window.__tgQuedan = () => lee().p.length;
})();
"""

DIA = 86400000
def paseo(la, ln, n_=40, m=60, t0=None, cada=20, vuelta=False):
    t0 = t0 if t0 is not None else time.time() * 1000 - n_ * cada * 1000
    xs = [ln + i * m / (111320 * 0.7612) for i in range(n_)]
    if vuelta: xs.reverse()
    return [{'la': la, 'ln': x, 'ac': 8, 't': t0 + i * cada * 1000} for i, x in enumerate(xs)]
def hora(dias, h=12): return datetime.datetime.combine(datetime.date.today() - datetime.timedelta(days=dias), datetime.time(h)).timestamp() * 1000
def clave(dias): return (datetime.date.today() - datetime.timedelta(days=dias)).isoformat()
def ruta(pts): return [[p['la'], p['ln']] for p in pts]

async def ctx_tg(B, lista=None, datos=None, extra=()):
    d = {'youmap-v1': B.semilla}; d.update(datos or {}); s = json.loads(d['youmap-v1']); s['gps'] = 1; d['youmap-v1'] = json.dumps(s)
    if lista is not None: d['__tgLista'] = json.dumps({'b': 'lista-1', 's': len(lista), 'a': 0, 'p': [{**p, 'n': i + 1} for i, p in enumerate(lista)]})
    ctx, pg = await B.contexto(datos=d, extra=(n.JS_GPS, *(['window.__tgAntes = true;'] if '--antes' in sys.argv else []), JS_TG, *extra)); return ctx, pg
async def listo(B, pg, quedan=0, seg=25):
    ok = await B.esperar(pg, f"window.__tgQuedan() <= {quedan} && window.__tg.tomas > 0", seg); await pg.wait_for_timeout(1000); await B.cerrar_ventanas(pg); return ok
async def estado(pg): return json.loads(await pg.evaluate("window.TMStore.leerGuardado()"))
async def esperado(B, pg, tramos):
    """Cuenta aparte: visitas por hexágono de cada tramo, sin usar el código de la app."""
    m = dict(json.loads(B.semilla)['hex'])
    for t in tramos: n.sumar(m, await pg.evaluate("p => window.__ruta(p)", ruta(t)))
    return m
def igual(o, m): return [c for c in set(o['hex']) | set(m) if o['hex'].get(c, 0) != m.get(c, 0)]

async def e1_cerrada(B):
    out = []; pts = paseo(40.4168, -3.655, 60)
    ctx, pg = await ctx_tg(B, pts); await B.abrir(pg); await listo(B, pg); o = await estado(pg); m = await esperado(B, pg, [pts]); d = igual(o, m)
    out.append(C('Paseo con la app cerrada: al abrir se pinta entero', f'{len(m)} hexágonos, {sum(m.values())} visitas; lista vacía', f"{len(o['hex'])} hexágonos, {n.visitas(o)} visitas; quedan {await pg.evaluate('window.__tgQuedan()')}; distintos {len(d)}", not d and await pg.evaluate('window.__tgQuedan()') == 0))
    mas = paseo(40.4168, pts[-1]['ln'], 20, t0=time.time() * 1000)
    await pg.evaluate("p => { for (const x of p) window.__tgMeter([x], true); }", mas); await listo(B, pg); o2 = await estado(pg)
    m2 = await esperado(B, pg, [pts + mas[1:]]); d = igual(o2, m2)
    out.append(C('Sigue andando con la app abierta, puntos muy seguidos: ninguno se queda sin recoger', f'{sum(m2.values())} visitas', f"{n.visitas(o2)} visitas; quedan {await pg.evaluate('window.__tgQuedan()')}; distintos {len(d)}", not d))
    await ctx.close(); return out, {}

JS_CORTE = {
 'al recibir los puntos, antes de usarlos': "window.__tgTarda = localStorage.getItem('__corte') === '1' ? 15000 : 0;",
 'con los puntos usados, sin guardar': "addEventListener('DOMContentLoaded', () => {}); let tm; Object.defineProperty(window, 'TMStore', { configurable: true, get: () => tm, set(v) { tm = v; const g = v.guardar; v.guardar = function (S, d) { if (localStorage.getItem('__corte') === '1' && S.gq && S.gq.n) { window.__cortado = 1; return new Promise(() => {}); } return g.apply(this, arguments); }; } });",
 'guardado, antes de avisar al iPhone': "window.__tgSinAck = localStorage.getItem('__corte') === '1';",
}
async def e2_cortes(B):
    out = []; pts = paseo(40.4168, -3.655, 60)
    for nombre, js in JS_CORTE.items():
        ctx, pg = await ctx_tg(B, pts, {'__corte': '1'}, (js,)); await B.abrir(pg)
        if 'recibir' in nombre: await B.esperar(pg, 'window.__tg.tomas > 0', 20)
        else: await B.esperar(pg, 'window.__cortado || window.__tg.tomas > 0', 20); await pg.wait_for_timeout(1500)
        q = await pg.evaluate('window.__tgQuedan()'); await B.poner(pg, '__corte', '0'); pg = await B.cierre_forzoso(ctx, pg); await B.abrir(pg); await listo(B, pg)
        o = await estado(pg); m = await esperado(B, pg, [pts]); d = igual(o, m)
        out.append(C(f'Cierre brusco {nombre}', f'{len(m)} hexágonos y {sum(m.values())} visitas: ni falta ni se repite', f"quedaban {q}; {len(o['hex'])} hexágonos, {n.visitas(o)} visitas; distintos {len(d)}; quedan {await pg.evaluate('window.__tgQuedan()')}", not d and q == 60))
        await ctx.close()
    # sin espacio: no se borra nada del móvil y al arreglarse se guarda todo
    ctx, pg = await ctx_tg(B, [], {'__sinSitio': '0'}, ("(() => { const p = IDBObjectStore.prototype, f = { put: p.put, add: p.add }; for (const k in f) p[k] = function () { if (localStorage.getItem('__sinSitio') === '1') throw new DOMException('lleno', 'QuotaExceededError'); return f[k].apply(this, arguments); }; })();",))
    await B.abrir(pg); await pg.wait_for_timeout(2500); await B.poner(pg, '__sinSitio', '1'); await pg.evaluate("p => window.__tgMeter(p, true)", pts); await pg.wait_for_timeout(3000); q = await pg.evaluate('window.__tgQuedan()')
    pg = await B.cierre_forzoso(ctx, pg); await pg.goto(B.base + 'licenses/fflate.txt'); await B.poner(pg, '__sinSitio', '0'); await B.abrir(pg); await listo(B, pg); o = await estado(pg); d = igual(o, await esperado(B, pg, [pts]))
    out.append(C('Sin espacio para guardar: los puntos siguen en el iPhone y se usan al arreglarse', 'Quedan 60; después, ninguno distinto', f'quedaban {q}; distintos {len(d)}', q == 60 and not d)); await ctx.close()
    # un punto que da error no se lleva a los demás
    ctx, pg = await ctx_tg(B, []); await B.abrir(pg); await pg.wait_for_timeout(2500)
    await pg.evaluate("() => { const f = h3.latLngToCell; let i = 0; h3.latLngToCell = function () { if (++i === 30) throw new Error('simulado'); return f.apply(this, arguments); }; }"); await pg.evaluate("p => window.__tgMeter(p, true)", pts); await listo(B, pg); o = await estado(pg); m = await esperado(B, pg, [pts])
    out.append(C('Error con un punto: el resto se pinta y la lista avanza', f'Al menos {len(m) - 1} hexágonos; quedan 0', f"{len(o['hex'])}; quedan {await pg.evaluate('window.__tgQuedan()')}", len(o['hex']) >= len(m) - 1 and await pg.evaluate('window.__tgQuedan()') == 0)); await ctx.close()
    return out, {}

async def e3_dias(B):
    out = []; tr = [paseo(40.4168 + .004 * i, -3.655, 100, 60, hora(4 - i)) for i in range(4)]; todos = [p for t in tr for p in t]; s0 = json.loads(B.semilla)
    s0['last'] = clave(5); s0['streak'] = 3; s0['best'] = 3; s0['days'] = {clave(5): {'h': 1, 'km': 1, 'ch': 0, 'rv': 0, 'm': 0, 'v': 1}}
    ctx, pg = await ctx_tg(B, todos, {'youmap-v1': json.dumps(s0)}); await B.abrir(pg); await listo(B, pg); o = await estado(pg); m = await esperado(B, pg, tr); d = igual(o, m)
    dd = {i: o['days'].get(clave(i), {}).get('v', 0) for i in range(5)}; esp = {4 - i: len(await pg.evaluate("p => window.__ruta(p)", ruta(t))) for i, t in enumerate(tr)}
    out.append(C('Cuatro días sin abrir la app: cada paseo cuenta en su día', f'visitas por día {esp}; hoy 0', str(dd), all(dd[i] == esp[i] for i in esp) and dd[0] == 0))
    out.append(C('La racha sigue (3 + 4 días)', 'racha 7', f"racha {o['streak']}, mejor {o['best']}, último {o['last']}", o['streak'] == 7 and o['last'] == clave(1)))
    km = [round(o['days'].get(clave(i), {}).get('km', 0), 2) for i in range(1, 5)]
    out.append(C('Km en su día y sin hexágonos distintos', '5,94 km cada día; 0 distintos', f'{km}; distintos {len(d)}', all(abs(x - 5.94) < .05 for x in km) and not d))
    cob = {i: len(o['claimed'].get(clave(i), [])) for i in range(1, 5)}; out.append(C('Se cobran las misiones de esos días', 'Al menos una cada día', str(cob), all(v >= 1 for v in cob.values())))
    v0 = n.visitas(o)
    for _ in range(3): await B.abrir(pg); await pg.wait_for_timeout(2500)
    o = await estado(pg); out.append(C('Abrir tres veces sin moverse no cambia nada', f'{v0} visitas', str(n.visitas(o)), n.visitas(o) == v0)); await ctx.close()
    # un lugar por el que se pasó hace dos días, con la app cerrada
    ctx, pg = await ctx_tg(B, paseo(40.4168, -3.7060, 12, 40, hora(2)));  await B.abrir(pg); await listo(B, pg); o = await estado(pg); nuevos = {i: t for i, t in o['mons'].items() if i not in s0['mons']}
    fechas = {datetime.datetime.fromtimestamp(t / 1000).date().isoformat() for t in nuevos.values()}; out.append(C('Lugares por los que pasó con la app cerrada: se sellan con su fecha', f'Alguno, todos del {clave(2)}', f'{len(nuevos)} lugares; {fechas}', len(nuevos) > 0 and fechas == {clave(2)})); await ctx.close()
    return out, {}

async def e4_lista(B):
    out = []; pts = paseo(40.4168, -3.655, 60); s = json.loads(B.semilla); s['gq'] = {'b': 'otro-movil', 'n': 99999, 'p': [41.38, 2.17], 't': time.time() * 1000}
    ctx, pg = await ctx_tg(B, pts, {'youmap-v1': json.dumps(s)}); await B.abrir(pg); await listo(B, pg); o = await estado(pg); d = igual(o, await esperado(B, pg, [pts]))
    out.append(C('Progreso traído de otro móvil: no se saltan los puntos de este', '0 distintos', f"distintos {len(d)}; gq {o['gq']['b']} {o['gq']['n']}", not d and o['gq']['n'] == 60)); await ctx.close()
    # posición antigua que iOS repite al encender el GPS
    viejo = {**pts[0], 't': pts[0]['t'] - 60000}; ctx, pg = await ctx_tg(B, pts + [viejo] + paseo(40.4168, pts[-1]['ln'], 10, t0=pts[-1]['t'] + 20000)[1:]); await B.abrir(pg); await listo(B, pg); o = await estado(pg); m = await esperado(B, pg, [pts + paseo(40.4168, pts[-1]['ln'], 10)[1:]]); d = igual(o, m)
    out.append(C('Una posición antigua repetida no dibuja una línea hacia atrás', '0 distintos', f"distintos {len(d)}; km {o['km'] - json.loads(B.semilla)['km']:.2f}", not d)); await ctx.close()
    # el último punto del paseo tenía mala señal, y al día siguiente se sigue desde el último bueno
    malo = {'la': 40.4300, 'ln': pts[-1]['ln'], 'ac': 95, 't': pts[-1]['t'] + 20000}; sigue = paseo(40.4168, pts[-1]['ln'], 10, t0=pts[-1]['t'] + 40000)
    ctx, pg = await ctx_tg(B, pts + [malo]); await B.abrir(pg); await listo(B, pg); pg = await B.cierre_forzoso(ctx, pg); await B.abrir(pg); await pg.wait_for_timeout(2500); await pg.evaluate("p => window.__tgMeter(p, true)", sigue); await listo(B, pg); o = await estado(pg); d = igual(o, await esperado(B, pg, [pts + sigue[1:]]))
    out.append(C('Último punto con mala señal y se cierra la app: al volver no se pinta un desvío', '0 distintos', f'distintos {len(d)}', not d)); await ctx.close()
    # el reloj del móvil estuvo un día adelantado
    futuro = [{**p, 't': p['t'] + DIA} for p in pts]; ctx, pg = await ctx_tg(B, futuro); await B.abrir(pg); await listo(B, pg); await pg.evaluate("p => window.__tgMeter(p, true)", paseo(40.4168, pts[-1]['ln'], 20, t0=time.time() * 1000)); await listo(B, pg); o = await estado(pg)
    m = await esperado(B, pg, [pts + paseo(40.4168, pts[-1]['ln'], 20)[1:]]); falta = [c for c in m if c not in o['hex']]
    out.append(C('Reloj adelantado un día y luego corregido: se sigue pintando', 'No falta ningún hexágono', f"faltan {len(falta)}; días futuros {[x for x in o['days'] if x > clave(0)]}", not falta and not [x for x in o['days'] if x > clave(0)])); await ctx.close()
    # la lista no se puede leer un momento
    ctx, pg = await ctx_tg(B, pts, extra=("(() => { const tg = Capacitor.Plugins.TraceGeo, f = tg.take; let i = 0; tg.take = async o => { if (++i < 3) throw new Error('ahora no se puede leer la lista'); return f(o); }; })();",)); await B.abrir(pg); await pg.wait_for_timeout(2500); await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); await listo(B, pg); o = await estado(pg); d = igual(o, await esperado(B, pg, [pts]))
    out.append(C('La lista del iPhone no se puede leer durante un momento: después no falta nada', '0 distintos', f'distintos {len(d)}', not d)); await ctx.close()
    # muchos puntos
    muchos = [p for i in range(10) for p in paseo(40.45 + .004 * i, -3.66, 2000, 30, hora(11 - i, 1), 10, i % 2 == 1)]
    ctx, pg = await ctx_tg(B, []); await B.abrir(pg); await pg.evaluate("p => { window.__memoria = p.map((x, i) => ({ ...x, n: i + 1 })); }", muchos)
    await pg.evaluate("() => { const tg = Capacitor.Plugins.TraceGeo; let q = window.__memoria; window.__tgQuedan = () => q.length; tg.take = async o => { window.__tg.tomas++; const r = q.filter(p => p.n > (o.b === 'lista-1' ? o.after : 0)); return { b: 'lista-1', ack: 0, points: r.slice(0, o.max), more: r.length > o.max }; }; tg.ack = async o => { q = q.filter(p => p.n > o.n); }; window.__largo = 0; let u = performance.now(); setInterval(() => { const a = performance.now(); window.__largo = Math.max(window.__largo, a - u); u = a; }, 20); }")
    t0 = time.time(); await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); ok = await B.esperar(pg, 'window.__tgQuedan() === 0', 200); seg = time.time() - t0; largo = await pg.evaluate('Math.round(window.__largo)'); await B.cerrar_ventanas(pg); await pg.wait_for_timeout(800); o = await estado(pg); km = o['km'] - json.loads(B.semilla)['km']
    out.append(C('20.000 puntos pendientes (600 km): se recogen por tandas', 'Todos; menos de 60 s; unos 600 km', f'{ok}; {seg:.1f} s; parón mayor {largo} ms; {km:.0f} km', ok and seg < 60 and 560 < km < 640)); await ctx.close()
    return out, {'segundos': round(seg, 1), 'paron_ms': largo}

PRUEBAS = {'E1': ('Con la app cerrada y abierta', e1_cerrada), 'E2': ('Cortes en cada punto', e2_cortes), 'E3': ('Varios días sin abrir la app', e3_dias), 'E4': ('Otro móvil, posiciones repetidas y muchos puntos', e4_lista)}
async def main():
    eleg = [a for a in sys.argv[1:] if not a.startswith('--')]; s, base = b.servidor()[:2]; tmp = tempfile.mkdtemp(prefix='tm-gps-')
    async with b.async_playwright() as p:
        nav = await p.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        res = await k.correr(n.BN, {x: y for x, y in PRUEBAS.items() if not eleg or x in eleg}, None, base, nav, tmp); await nav.close()
    T = [c['estado'] for r in res.values() for c in r['comprobaciones']]; print('\nGPS:', {e: T.count(e) for e in ['CORRECTO', 'FALLA', 'ERROR DE PRUEBA']}); sys.exit(1 if len(T) != T.count('CORRECTO') else 0)
if __name__ == '__main__': asyncio.run(main())
