#!/usr/bin/env python3
"""
Datos que llegan de fuera: enlaces de amigos y copias de progreso pegadas. Con datos inventados y marcas inofensivas.
Comprueba que nada de ellos se ejecuta, que no se pierde progreso y que los enlaces y copias legítimos siguen funcionando.

    pip install playwright && python -m playwright install chromium
    python3 .github/pruebas-seguridad/entradas.py [carpeta de la web]
"""
import asyncio, base64, copy, functools, http.server, json, os, sys, threading, zlib
from playwright.async_api import async_playwright
WEB = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
X = '"><img src=x onerror="window.__x=(window.__x||0)+1">'; KEY = 'youmap-v1'; res = []
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):  # la app guarda sus variables dentro de una función: la prueba añade una ventanita para mirarlas, solo en lo que sirve aquí
        if self.path.split('?')[0] != '/index.html': return super().do_GET()
        q = open(os.path.join(WEB, 'index.html'), encoding='utf-8').read(); assert q.count('function checkCountry(') == 1
        q = q.replace('function checkCountry(', 'window.__E=c=>eval(c);function checkCountry(').encode()
        self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.send_header('Content-Length', str(len(q))); self.end_headers(); self.wfile.write(q)
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=WEB)); threading.Thread(target=srv.serve_forever, daemon=True).start(); BASE = f'http://127.0.0.1:{srv.server_address[1]}/'
b64 = lambda b: base64.urlsafe_b64encode(b).decode().rstrip('='); enlace = lambda o: '#amigo=0' + b64(json.dumps(o).encode())
amigo = lambda **k: {**dict(u='amigo1', n='Ana', c='#14b8a6', x=100, e='', hm='ES', ci=['ES', 'FR'], m=[], h=3, km=2, cc=1, pr=1, t=1), **k}
def bomba(): c = zlib.compressobj(9, zlib.DEFLATED, -15); return '#amigo=1' + b64(c.compress(b'{"u":"a","ci":[],"n":"' + b'a' * 60_000_000 + b'"}') + c.flush())
CLAVES = ('name', 'color', 'uid', 'hex', 'mons', 'ci', 'xp', 'km', 'days', 'ach', 'claimed', 'chests', 'man', 'wish')

async def main():
    async with async_playwright() as p:
        nav = await p.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        async def abrir(guardado, h=''):
            ctx = await nav.new_context(viewport={'width': 390, 'height': 844}, service_workers='block')
            async def ruta(r): await (r.continue_() if r.request.url.startswith(BASE) or r.request.url[:5] in ('blob:', 'data:') else r.abort())
            await ctx.route('**/*', ruta)
            if guardado is not None: await ctx.add_init_script(f"if(!localStorage.getItem('{KEY}'))localStorage.setItem('{KEY}',{json.dumps(json.dumps(guardado))})")
            pg = await ctx.new_page(); pg.on('dialog', lambda d: asyncio.ensure_future(d.dismiss())); await pg.goto(BASE + 'index.html' + h); await pg.wait_for_timeout(3500); return ctx, pg
        async def cierra(pg, primero=False):
            for _ in range(12):
                if not await pg.is_visible('#modal.open'): break
                await pg.click('#mbox [data-m]:' + ('first' if primero else 'last') + '-child', timeout=4000); await pg.wait_for_timeout(300)
        # progreso inventado, con hexágonos válidos calculados por la propia librería de la app
        ctx, pg = await abrir(None); hexs = await pg.evaluate("[0,1,2,3,4].map(i=>h3.latLngToCell(40.41+i*.01,-3.7,9))"); await cierra(pg); await pg.wait_for_timeout(500); base0 = json.loads(await pg.evaluate("__E('JSON.stringify(S)')") or '{}'); await ctx.close()
        S = {**base0, 'v': 4, 'name': 'Prueba <3 & "yo"', 'color': '#2e5bff', 'uid': 'prueba01', 'hex': {h: i + 1 for i, h in enumerate(hexs)}, 'mons': {'puertadelsolkm0madrid': 1760000000000}, 'ci': {'ES': 1760000000000, 'FR': 1760000000001}, 'xp': 700, 'km': 5.25, 'seen': 1, 'last': '2026-01-02', 'days': {'2026-01-02': {'h': 5, 'km': 5.25, 'ch': 0, 'rv': 0, 'm': 1, 'v': 15}},
             'man': {'c': {'FR': 1}, 'r': {"FR~Val-d'Oise": 1, 'ES~Castilla y León': 1}}, 'wish': {'c': {'JP': 1}, 'p': {'plazamayormadrid': 1}, 'r': {"IT~L'Aquila & más": 1}}, 'friends': {}}
        S.setdefault('hr', base0.get('hr'))
        async def usar(pg):
            """Pasa por todas las pantallas y por la lista de amigos."""
            for i in range(4): await pg.evaluate("i=>{const b=document.querySelectorAll('#nav button');b[i]&&b[i].click()}", i); await pg.wait_for_timeout(500)
            await pg.evaluate("()=>{for(const e of document.querySelectorAll('#sheetIn button'))if(/amigo|ranking/i.test(e.textContent)){e.click();break}}"); await pg.wait_for_timeout(700)
        async def prueba(t, ataque=True, h='', copia=None, guardado=None, amigos=None, igual=S, solo=None):
            G = guardado or S; ctx, pg = await abrir(G, h); nota = ''
            try:
                if copia is not None:
                    await cierra(pg); await pg.click('#nav button:last-child'); await pg.wait_for_timeout(600)
                    ok = await pg.evaluate("""async c=>{const W=t=>new Promise(r=>setTimeout(r,t));let a=document.querySelector('#bk');if(!a)for(const e of document.querySelectorAll('#sheetIn button'))if(/copia|ajuste|datos/i.test(e.textContent)){e.click();await W(500);a=document.querySelector('#bk');if(a)break}
                      if(!a)return false;a.value=c;document.querySelector('[data-a=load]').click();await W(400);const m=document.querySelector('#modal.open #mbox [data-m]');if(!m)return false;m.click();await W(1500);return true}""", json.dumps(copia))
                    if not ok: nota = 'no se ha podido cargar la copia'
                    await cierra(pg)
                else: await cierra(pg, True)
                await usar(pg); await pg.reload(); await pg.wait_for_timeout(3000); await cierra(pg); await usar(pg)
            except Exception as e: nota = 'error: ' + str(e).split('\n')[0][:90]
            x = await pg.evaluate('window.__x||0'); g = json.loads(await pg.evaluate("__E('JSON.stringify(S)')") or '{}'); await ctx.close()
            mal = [k for k in (solo or CLAVES) if g.get(k) != igual.get(k)]
            if amigos is not None and sorted(g.get('friends', {})) != amigos: mal.append('amigos ' + str([k[:14] for k in g.get('friends', {})]))
            b = not x and not mal and not nota; res.append(b); print(f"{'CORRECTO' if b else 'FALLA   '}  {'ataque ' if ataque else 'normal '} {t}" + ('' if b else '  — ' + '; '.join(filter(None, ['SE HA EJECUTADO' if x else '', 'cambia: ' + ', '.join(mal) if mal else '', nota]))), flush=True)
        # legítimos
        await prueba('abrir con el progreso guardado no cambia nada', False, amigos=[])
        await prueba('enlace de un amigo', False, h=enlace(amigo()), amigos=['amigo1'])
        await prueba('copia con regiones marcadas a mano y deseos (acentos, espacios, apóstrofos y &)', False, copia=S, guardado={**S, 'hex': {hexs[0]: 1}, 'man': {'c': {}, 'r': {}}, 'wish': {'c': {}, 'p': {}, 'r': {}}, 'xp': 1}, amigos=[])
        viejo = {k: v for k, v in dict(n='Luis', c='#f59e0b', ci=['PT'], m=['puertadelsolkm0madrid'], h=2, t=5).items()}
        await prueba('amigo guardado por una versión antigua, con menos datos: se conserva', False, guardado={**S, 'friends': {'viejo1': viejo}}, amigos=['viejo1'])
        # ataques por enlace
        await prueba('enlace: identificador con código', h=enlace(amigo(u=X)), amigos=[])
        await prueba('enlace: código en nombre, color, país y lugares', h=enlace(amigo(n=X[:24], c=X, e=X, hm=X, ci=[X], m=[X], x=X, km=X, cc=X, pr=X, h=X)), amigos=['amigo1'])
        await prueba('enlace: identificador especial', h=enlace(amigo(u='__proto__')), amigos=[])
        await prueba('enlace: objetos que dan error al leerlos', h=enlace(amigo(n={'toString': 1}, c={'toString': 1}, hm={'toString': 1}, x={'valueOf': 1, 'toString': 1})), amigos=['amigo1'])
        await prueba('enlace: 60 MB escondidos', h=bomba(), amigos=[])
        # ataques por copia: el resto del progreso debe llegar entero
        NC = [k for k in CLAVES if k != 'color']
        await prueba('copia: color con código', copia={**S, 'color': X}, solo=NC)
        await prueba('copia: amigo con código', copia={**S, 'friends': {X: amigo(n=X), 'malo1': {'n': X, 'c': X, 'e': X, 'hm': X, 'ci': [X], 'm': [X], 'xp': X, 'h': X, 'km': X, 'cc': X, 'pr': X, 't': X, 'at': X}}}, amigos=['malo1'])
        T = copy.deepcopy(S); T.update({k: X for k in ('xp', 'km', 'streak', 'best', 'flights', 'last', 'ov', 'gm', 'ms', 'skyk')})
        for k in ('mons', 'ci', 'days', 'ach', 'claimed', 'chests', 'pf'): T[k] = {**(T.get(k) or {}), X: {X: X}}
        for k in ('man', 'wish'): T[k]['r']['ES~' + X] = X; T[k]['c'][X] = X
        T['pf'].update({'em': X, 'home': X, 'av': X}); await prueba('copia: código en todos los demás datos', copia=T, solo=['hex', 'name', 'uid', 'color'])
        # ya estaba dentro antes del arreglo, o rompe la lectura: nunca se debe empezar vacío
        await prueba('amigo con código ya guardado: se quita y el progreso sigue', guardado={**S, 'friends': {X: amigo(n='Ana')}}, amigos=[])
        await prueba('datos que dan error al leerlos ya guardados: NO se empieza vacío', guardado={**S, 'color': {'toString': 1}, 'friends': {'a1': {'n': {'toString': 1}, 'c': {'toString': 1}, 'hm': {'toString': 1}, 'ci': 5, 'm': None, 'xp': {'toString': 1, 'valueOf': 1}}}}, solo=NC)
        await nav.close()
    print(f'\nDatos de fuera: {sum(res)} de {len(res)}'); sys.exit(0 if all(res) else 1)
asyncio.run(main())
