#!/usr/bin/env python3
"""
Abre «Trace PRUEBA GPS» tal y como queda empaquetada (carpeta app/www de una copia preparada con preparar-prueba-gps.py)
con el GPS y el almacén del iPhone IMITADOS. Comprueba que empieza vacía, que se distingue, que pinta y que funciona el panel.
No es un iPhone ni ejecuta el código Swift.

    python3 prueba_gps_app.py <carpeta www> [captura.png]
"""
import asyncio, functools, http.server, json, os, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import banco as b, gps as g, etapa2 as e2, noche as n
WWW = os.path.abspath(sys.argv[1]); FOTO = sys.argv[2] if len(sys.argv) > 2 else None
JS_REG = r"""(() => { const tg = Capacitor.Plugins.TraceGeo; let t = '2026-12-27 10:00:00 | 83% | fondo, bloqueado | GPS ENCENDIDO\n'; window.__muertes = 0;
 tg.status = async () => ({ auth: 'always', mode: 'paint', still: false, pending: window.__tgQuedan(), unsaved: false }); tg.registro = async () => ({ texto: t }); tg.registroBorrar = async () => { t = 'nuevo'; };
 Capacitor.Plugins.TraceStore.morir = async () => { window.__muertes++; }; })();"""
R = []
def C(t, ok, d=''): R.append(ok); print(f"{'CORRECTO' if ok else 'FALLA   '}  {t}{'  — ' + str(d) if d != '' else ''}")
async def main():
    http_ = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(b._Silencioso, directory=WWW)); threading.Thread(target=http_.serve_forever, daemon=True).start(); base = f'http://127.0.0.1:{http_.server_address[1]}/'
    mock = next(getattr(e2, x) for x in dir(e2) if isinstance(getattr(e2, x), str) and '__mock' in getattr(e2, x) and 'morir' not in x and 'registerPlugin' in getattr(e2, x))
    async with b.async_playwright() as p:
        nav = await p.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        ctx = await nav.new_context(viewport={'width': 390, 'height': 844}, accept_downloads=True); fuera = []
        async def ruta(r):
            if r.request.url.startswith(base) or r.request.url.startswith('blob:') or r.request.url.startswith('data:'): await r.continue_()
            else: fuera.append(r.request.url.split('?')[0][:80]); await r.abort('internetdisconnected')
        await ctx.route('**/*', ruta)
        for js in (n.JS_GPS, g.JS_TG, mock, JS_REG): await ctx.add_init_script(js)
        pg = await ctx.new_page(); err = []; pg.on('pageerror', lambda x: err.append(str(x)[:200])); pg.on('dialog', lambda d: asyncio.ensure_future(d.accept()))
        await pg.goto(base + 'licenses/fflate.txt'); await pg.wait_for_timeout(300); err.clear()   # la imitación del almacén no puede funcionar en la página en blanco inicial
        await pg.goto(base + 'index.html'); await pg.wait_for_timeout(7000)
        o = json.loads(await pg.evaluate("TMStore.leerGuardado()") or '{}')
        C('Empieza vacía', not o.get('hex') and not o.get('km') and not o.get('mons') and not o.get('ci') and not o.get('xp'), f"{len(o.get('hex') or {})} hexágonos, {o.get('km')} km, {o.get('xp')} XP")
        C('Guarda en los archivos del iPhone, no en los datos de una web', 'nativ' in str(await pg.evaluate("TMStore.motor")).lower() or 'iphone' in str(await pg.evaluate("TMStore.motor")).lower(), await pg.evaluate("TMStore.motor"))
        f = await pg.inner_text('#tmP'); C('La franja amarilla la distingue', 'PRUEBA GPS' in f and 'no es tu Trace Map' in f, f.replace('\n', ' '))
        C('No lleva la clave del satélite', await pg.evaluate("!TM_CONFIG.esriKey"))
        for _ in range(12):
            if not await pg.is_visible('#modal.open'): break
            await pg.click('#mbox [data-m]:last-child'); await pg.wait_for_timeout(250)
        pts = g.paseo(40.4168, -3.655, 60); await pg.evaluate("p => window.__tgMeter(p, true)", pts); await pg.wait_for_timeout(4000)
        o = json.loads(await pg.evaluate("TMStore.leerGuardado()")); m = {}; n.sumar(m, await pg.evaluate("p => window.__ruta(p)", g.ruta(pts))); C('Pinta un paseo entero desde cero', o['hex'] == m and await pg.evaluate('window.__tgQuedan()') == 0, f"{len(o['hex'])} de {len(m)} hexágonos")
        for _ in range(12):
            if not await pg.is_visible('#modal.open'): break
            await pg.click('#mbox [data-m]:last-child'); await pg.wait_for_timeout(250)
        await pg.click('#tmPb'); await pg.wait_for_timeout(800); t = await pg.inner_text('#tmPgps')
        C('El panel enseña permiso, estado, guardado y registro', all(x in t for x in ['Permiso: Siempre', 'en marcha', f'{len(m)} hexágonos', 'GPS ENCENDIDO', 'bloqueado']), t.split('\n\n')[0].replace('\n', ' · '))
        if FOTO: await pg.screenshot(path=FOTO)
        await pg.evaluate("() => { Object.defineProperty(navigator, 'canShare', { value: () => true, configurable: true }); Object.defineProperty(navigator, 'share', { value: async d => { window.__env = await d.files[0].text(); }, configurable: true }); }"); await pg.click('[data-p=gpsexp]'); await pg.wait_for_timeout(500); e = await pg.evaluate("window.__env || ''")
        C('El registro que se envía no lleva coordenadas', 'GPS ENCENDIDO' in e and '40.4' not in e and '-3.6' not in e, f'{len(e)} letras')
        await pg.click('[data-p=gpsborrar]'); await pg.wait_for_timeout(500); C('«Empezar registro nuevo» no toca el mapa', 'nuevo' in await pg.inner_text('#tmPgps') and len(json.loads(await pg.evaluate("TMStore.leerGuardado()"))['hex']) == len(m))
        await pg.click('[data-p=golpe]'); await pg.wait_for_timeout(500); C('«Cerrar la app de golpe» llama al cierre', await pg.evaluate('window.__muertes') == 1)
        C('Sin errores en la página', not err, err[:2]); print('Conexiones de fuera intentadas:', sorted(set(fuera))[:6]); await nav.close()
    print(f'\nTrace PRUEBA GPS empaquetada: {sum(R)} de {len(R)}'); sys.exit(0 if all(R) else 1)
if __name__ == '__main__': asyncio.run(main())
