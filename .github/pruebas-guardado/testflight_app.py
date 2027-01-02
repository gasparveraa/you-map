#!/usr/bin/env python3
"""
Abre la app EMPAQUETADA como iría a TestFlight (carpeta app/www de una copia preparada con preparar-testflight.py), con el GPS y el
almacén del iPhone IMITADOS. No es un iPhone ni ejecuta el código Swift.

    python3 testflight_app.py <carpeta www> [captura.png]
"""
import sys; sys.dont_write_bytecode = True
import asyncio, functools, http.server, json, os, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import banco as b, gps as g, etapa2 as e2, noche as n
WWW = os.path.abspath(sys.argv[1]); FOTO = sys.argv[2] if len(sys.argv) > 2 else None
JS_REG = r"""(() => { const tg = Capacitor.Plugins.TraceGeo; window.__modo = 'paint';
 tg.status = async () => ({ auth: 'always', mode: 'paint', still: false, pending: window.__tgQuedan(), unsaved: false }); tg.registro = async () => ({ texto: '2026-12-31 10:00:00 | 83% | fondo, bloqueado | GPS ENCENDIDO\n' }); })();"""
R = []
def C(t, ok, d=''): R.append(bool(ok)); print(f"{'CORRECTO' if ok else 'FALLA   '}  {t}{'  — ' + str(d)[:300] if d != '' else ''}", flush=True)
class H(b._Silencioso):
    def do_GET(self):
        if self.path.split('?')[0] != '/index.html': return super().do_GET()
        q = open(os.path.join(WWW, 'index.html'), encoding='utf-8').read().replace('function checkCountry(', 'window.__E=c=>eval(c);function checkCountry(', 1).encode()
        self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.send_header('Content-Length', str(len(q))); self.end_headers(); self.wfile.write(q)
async def main():
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=WWW)); threading.Thread(target=s.serve_forever, daemon=True).start(); base = f'http://127.0.0.1:{s.server_address[1]}/'
    mock = next(getattr(e2, x) for x in dir(e2) if isinstance(getattr(e2, x), str) and '__mock' in getattr(e2, x) and 'morir' not in x and 'registerPlugin' in getattr(e2, x))
    async with b.async_playwright() as p:
        nav = await p.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        async def abrir():
            ctx = await nav.new_context(viewport={'width': 390, 'height': 844})
            async def ruta(r):
                if r.request.url.startswith(base) or r.request.url[:5] in ('blob:', 'data:'): await r.continue_()
                else: await r.abort('internetdisconnected')
            await ctx.route('**/*', ruta)
            for js in (n.JS_GPS, g.JS_TG, mock, JS_REG): await ctx.add_init_script(js)
            pg = await ctx.new_page(); pg.err = []; pg.on('pageerror', lambda x: pg.err.append(str(x)[:200])); pg.on('dialog', lambda d: asyncio.ensure_future(d.accept()))
            await pg.goto(base + 'licenses/fflate.txt'); await pg.wait_for_timeout(300); pg.err.clear(); await pg.goto(base + 'index.html'); await pg.wait_for_timeout(7000); return ctx, pg
        async def cierra(pg, tope=60):
            k = 0
            while k < tope and await pg.is_visible('#modal.open'): await pg.evaluate("document.querySelector('#mbox [data-m]:last-child').click()"); await pg.wait_for_timeout(200); k += 1
            return k
        lee = lambda pg: pg.evaluate("TMStore.leerGuardado().then(t => JSON.parse(t || '{}'))"); t0 = int(time.time() * 1000)
        ctx, pg = await abrir(); o = await lee(pg); mot = str(await pg.evaluate('TMStore.motor')).lower(); cfg = await pg.evaluate('TM_CONFIG')
        C('Es la versión de TestFlight: sin franja amarilla ni simulaciones', cfg.get('diagnostico') is True and not await pg.query_selector('#tmP') and not os.path.exists(WWW + '/lib/pruebas.js'))
        C('Empieza vacía y guarda en los archivos del iPhone', not o.get('hex') and not o.get('ci') and [x for x in ('nativ', 'iphone') if x in mot], await pg.evaluate('TMStore.motor'))
        await cierra(pg); pts = g.paseo(40.4168, -3.655, 60); await pg.evaluate('p => window.__tgMeter(p, true)', pts); await pg.wait_for_timeout(4000); await cierra(pg)
        o = await lee(pg); m = {}; n.sumar(m, await pg.evaluate('p => window.__ruta(p)', g.ruta(pts))); C('Pinta un paseo entero recogido con el móvil bloqueado', o['hex'] == m and await pg.evaluate('window.__tgQuedan()') == 0, f'{len(o["hex"])} hexágonos')
        await pg.click('#nav button:last-child'); await pg.wait_for_timeout(900); await pg.evaluate("document.querySelector('#sheetIn details').open = true"); await pg.wait_for_timeout(300)
        C('Ajustes tiene el apartado «Prueba de TestFlight», una sola vez', await pg.locator('#tmD').count() == 1 and await pg.is_visible('#tmD'))
        await pg.evaluate("document.querySelector('#tmD [data-d=ver]').click()"); await pg.wait_for_timeout(900); t = await pg.inner_text('#tmDtxt'); C('Enseña permiso, estado, guardado y registro', all(x in t for x in ['Permiso: Siempre', 'en marcha', f'{len(m)} hexágonos', 'bloqueado']), t.split('\n\n')[0].replace('\n', ' · '))
        if FOTO: await pg.locator('#tmD').scroll_into_view_if_needed(); await pg.wait_for_timeout(300); await pg.screenshot(path=FOTO)
        await pg.evaluate("() => { Object.defineProperty(navigator, 'canShare', { value: () => true, configurable: true }); Object.defineProperty(navigator, 'share', { value: async d => { window.__env = await d.files[0].text(); }, configurable: true }); }")
        await pg.evaluate("document.querySelector('#tmD [data-d=env]').click()"); await pg.wait_for_timeout(900); e = await pg.evaluate('window.__env'); C('El registro que se envía no lleva coordenadas ni nombre', e and 'GPS ENCENDIDO' in e and '40.4' not in e and '-3.6' not in e and 'Explorador' not in e)
        C('Sin errores en la página', not pg.err, pg.err[:2]); await ctx.close()
        # varios días sin abrirla: Francia -> Andorra, y monumentos de Madrid
        ctx, pg = await abrir(); await cierra(pg); P = []; t = t0 - 3 * 86400000
        for A in ([(42.527, 1.83), (42.555, 1.775), (42.5445, 1.7355), (42.5328, 1.7258), (42.577, 1.668), (42.5063, 1.5218)], [(40.4240, -3.7120), (40.4180, -3.7143), (40.4155, -3.7074), (40.4168, -3.7038), (40.4200, -3.6930), (40.4150, -3.6840), (40.4138, -3.6921)]):
            for (a, o1), (a2, o2) in zip(A, A[1:]):
                k = max(1, int(((a2 - a) ** 2 + (o2 - o1) ** 2) ** .5 * 111000 / 60))
                for i in range(k): P.append({'la': a + (a2 - a) * i / k, 'ln': o1 + (o2 - o1) * i / k, 'ac': 12, 't': t, 'sp': 5}); t += 12000
            t += 86400000
        await pg.evaluate('p => window.__tgMeter(p, true)', P); await pg.wait_for_timeout(9000); res = await pg.inner_text('#mbox'); await pg.wait_for_timeout(300)
        if FOTO: await pg.screenshot(path=FOTO.replace('.png', '-resumen.png'))
        v = await cierra(pg); o = await lee(pg)
        C('Tres días sin abrirla: marca Francia, Andorra y España, cada una en su día', sorted(o['ci']) == ['AD', 'ES', 'FR'] and o['ci']['FR'] < o['ci']['AD'] < o['ci']['ES'] < t0 - 86400000 / 4, sorted(o['ci'])); C('No queda nada sin recoger ni hay errores', await pg.evaluate('window.__tgQuedan()') == 0 and not pg.err, pg.err[:2])
        nom = await pg.evaluate("ids => { window.__ids = ids; return __E('P.filter(p=>window.__ids.includes(p.id)).map(p=>p.n)'); }", list(o['mons'])); falta = [x for x in nom if x not in res] + ([] if len(nom) == len(o['mons']) else ['?'])
        C('Lo descubierto sale en un solo resumen, sin faltar ninguno', v == 1 and not falta and all(x in res for x in ['Francia', 'Andorra', 'España']), f'{v} ventana; {len(o["mons"])} lugares y {len(o["ci"])} países; faltan {falta}')
        await ctx.close()
        # uno o dos: cada uno con su ventana, como siempre
        ctx, pg = await abrir(); await cierra(pg); await pg.evaluate('p => window.__tgMeter(p, true)', g.paseo(40.4168, -3.655, 5)); await pg.wait_for_timeout(4000); k = await pg.inner_text('#mbox') if await pg.is_visible('#modal.open') else ''
        C('Con menos de tres, cada uno con su propia ventana', 'país nuevo' in k.lower() and 'desde la última vez' not in k, k[:60].replace('\n', ' ')); await ctx.close()
        # explicación de no cerrarla y aviso
        ctx, pg = await abrir()
        for _ in range(8):
            if 'No hace falta tenerla abierta' in await pg.inner_text('#mbox'): break
            if await pg.is_visible('#modal.open'): await pg.evaluate("document.querySelector('#mbox [data-m]:last-child').click()")
            await pg.wait_for_timeout(500)
        x = await pg.inner_text('#mbox')
        if FOTO: await pg.screenshot(path=FOTO.replace('.png', '-cierre.png'))
        await pg.click('#mbox [data-m="0"]'); await pg.wait_for_timeout(900); o = await lee(pg)
        C('Explica que no hay que cerrarla y activa el aviso', 'No hace falta tenerla abierta' in x and await pg.evaluate('window.__aviso') is True and o.get('av') == 1 and o.get('cer') == 1)
        await cierra(pg); await pg.click('#nav button:last-child'); await pg.wait_for_timeout(900); await pg.evaluate("document.querySelector('#sheetIn details').open = true"); await pg.locator('#avi').scroll_into_view_if_needed(); await pg.wait_for_timeout(300)
        if FOTO: await pg.screenshot(path=FOTO.replace('.png', '-ajuste.png'))
        on = await pg.get_attribute('#avi [data-av="1"]', 'class'); await pg.click('#avi [data-av="0"]'); await pg.wait_for_timeout(3000); a0 = (await lee(pg)).get('av'); await pg.evaluate('window.__sinNotis = true'); await pg.click('#avi [data-av="1"]'); await pg.wait_for_timeout(3000)
        C('Se puede quitar en Ajustes; sin permiso de notificaciones lo dice y no finge', on == 'on' and a0 == 0 and 'Faltan las notificaciones' in await pg.inner_text('#mbox') and (await lee(pg)).get('av') == 0, [on, a0, (await pg.inner_text('#mbox'))[:40], (await lee(pg)).get('av')]); await ctx.close()
        # solo lugares: una posición con mucho error cerca de la frontera no regala país; una buena sí
        ctx, pg = await abrir(); await cierra(pg); await pg.evaluate("__E(\"S.gm='places'\")"); q = lambda ac: pg.evaluate("a => window.__tgMeter([{la:42.5427,ln:1.7336,ac:a,np:1,t:Date.now()}], true)", ac)
        await q(1200); await pg.wait_for_timeout(2500); a = sorted((await lee(pg)).get('ci') or {}); await pg.evaluate("a => window.__tgMeter([{la:42.5063,ln:1.5218,ac:400,np:1,t:Date.now()}], true)"); await pg.wait_for_timeout(2500); await cierra(pg); z = sorted((await lee(pg)).get('ci') or {})
        C('Solo lugares: con 1.200 m de error junto a la frontera no decide; dentro del país, sí', a == [] and z == ['AD'], [a, z]); await ctx.close(); await nav.close()
    print(f'\nTestFlight empaquetada: {sum(R)} de {len(R)}'); sys.exit(0 if all(R) else 1)
if __name__ == '__main__': asyncio.run(main())
