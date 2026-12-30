#!/usr/bin/env python3
"""
En qué país estás, junto a cualquier frontera del mundo. Chromium con GPS simulado y datos inventados: NO es una prueba en un iPhone.

    python3 .github/pruebas-fronteras/fronteras.py [carpeta de la web]
"""
import asyncio, functools, http.server, json, os, sys, threading, time
from playwright.async_api import async_playwright
WEB = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')); KEY = 'youmap-v1'; res = []
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):  # la app guarda sus variables dentro de una función: la prueba añade una ventanita para mirarlas, solo en lo que sirve aquí
        if self.path.split('?')[0] != '/index.html': return super().do_GET()
        q = open(os.path.join(WEB, 'index.html'), encoding='utf-8').read(); assert q.count('function checkCountry(') == 1
        q = q.replace('function checkCountry(', 'window.__E=c=>eval(c);function checkCountry(').encode()
        self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.send_header('Content-Length', str(len(q))); self.end_headers(); self.wfile.write(q)
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=WEB)); threading.Thread(target=srv.serve_forever, daemon=True).start(); BASE = f'http://127.0.0.1:{srv.server_address[1]}/'
# pueblos pegados a una frontera, microestados, enclaves y territorios
SITIOS = """El Pas de la Casa,42.5427,1.7336,AD;Punto de la captura,42.5328,1.7258,AD;Andorra la Vella,42.5063,1.5218,AD;Porta,42.527,1.83,FR;La Seu d'Urgell,42.358,1.456,ES;Llívia,42.4646,1.9807,ES;Puigcerdà,42.4316,1.9283,ES;Bourg-Madame,42.4335,1.9445,FR;Irun,43.338,-1.789,ES;Hendaya,43.3585,-1.7745,FR;La Línea,36.165,-5.348,ES;Gibraltar,36.14,-5.352,GI;Ceuta,35.889,-5.31,ES;Melilla,35.292,-2.938,ES;Tui,42.047,-8.644,ES;Valença,42.03,-8.633,PT;Badajoz,38.8786,-6.9703,ES;Mónaco,43.738,7.425,MC;Beausoleil,43.7435,7.4235,FR;Vaticano,41.9029,12.4534,VA;Roma,41.8902,12.4922,IT;San Marino,43.936,12.447,SM;Campione d'Italia,45.9682,8.9718,IT;Büsingen,47.6964,8.6876,DE;Vaduz,47.141,9.521,LI;Basilea,47.5596,7.5886,CH;Weil am Rhein,47.5933,7.6208,DE;Saint-Louis,47.59,7.559,FR;Estrasburgo,48.5734,7.7521,FR;Kehl,48.573,7.815,DE;Baarle-Hertog,51.437,4.930,BE;Baarle-Nassau,51.445,4.930,NL;Luxemburgo,49.6116,6.1319,LU;Niágara Falls (Ontario),43.0896,-79.0849,CA;Niagara Falls (NY),43.0962,-79.0377,US;Tijuana,32.5149,-117.0382,MX;San Ysidro,32.5520,-117.0431,US;El Paso,31.7619,-106.485,US;Ciudad Juárez,31.6904,-106.4245,MX;Foz do Iguaçu,-25.5163,-54.5854,BR;Puerto Iguazú,-25.5991,-54.5736,AR;Ciudad del Este,-25.5097,-54.6111,PY;Maseru,-29.31,27.48,LS;Victoria Falls,-17.9318,25.8256,ZW;Livingstone,-17.8519,25.8285,ZM;Kinsasa,-4.325,15.322,CD;Brazzaville,-4.2634,15.2429,CG;Lomé,6.1319,1.2228,TG;Singapur,1.3521,103.8198,SG;Johor Bahru,1.4655,103.7578,MY;Hong Kong,22.3,114.17,HK;Shenzhen,22.54,114.06,CN;Macao,22.19,113.545,MO;Jerusalén oeste,31.7767,35.2070,IL;Estambul,41.01,28.96,TR;Dubái,25.2,55.27,AE;Khasab,26.18,56.2477,OM;San Juan,18.4655,-66.1057,PR;Suva,-18.1416,178.4419,FJ;Palma,39.5696,2.6502,ES;Las Palmas,28.1235,-15.4363,ES;Tokio,35.68,139.76,JP;Dublín,53.3498,-6.2603,IE;Derry,54.9966,-7.3086,GB"""
JS = """(()=>{const o=new Map();let id=0;window.__o=o;Object.defineProperty(navigator,'geolocation',{configurable:true,value:{watchPosition(ok){o.set(++id,ok);return id},clearWatch(n){o.delete(n)},getCurrentPosition(a,b){b&&b({code:2})}}});
window.__gps=P=>{for(const p of P)for(const f of [...o.values()])f({coords:{latitude:p[0],longitude:p[1],accuracy:p[3]||8,altitude:null,speed:p[4]==null?null:p[4]},timestamp:p[2]})}})()"""
def ruta(pts, v=14, paso=60, t0=None, ac=8):
    """Posiciones cada `paso` metros, a v m/s, por los puntos dados."""
    import math; t = t0 or int(time.time() * 1000) - 3 * 3600 * 1000; out = []
    for (a, o), (a2, o2) in zip(pts, pts[1:]):
        d = math.hypot((a2 - a) * 111320, (o2 - o) * 111320 * math.cos(math.radians(a))); n = max(1, round(d / paso))
        for i in range(n): out.append([a + (a2 - a) * i / n, o + (o2 - o) * i / n, t, ac, v]); t += int(paso / v * 1000)
    out.append([*pts[-1], t, ac, v]); return out
def C(t, ok, nota=''): res.append(bool(ok)); print(('CORRECTO  ' if ok else 'FALLA     ') + t + ('' if ok else '  — ' + str(nota)), flush=True)

async def main():
    async with async_playwright() as p:
        nav = await p.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        ev = lambda pg, js, a=None: pg.evaluate('([c,a])=>{const f=__E(c);return typeof f==="function"?f(a):f}', [js, a])
        async def abrir(guardado=None, sin=None):
            ctx = await nav.new_context(viewport={'width': 390, 'height': 844}, service_workers='block')
            async def r(q): await (q.continue_() if (q.request.url.startswith(BASE) and not (sin and sin in q.request.url)) or q.request.url[:5] in ('blob:', 'data:') else q.abort())
            await ctx.route('**/*', r); await ctx.add_init_script(JS)
            if guardado: await ctx.add_init_script(f"if(!localStorage.getItem('{KEY}'))localStorage.setItem('{KEY}',{json.dumps(json.dumps(guardado))})")
            pg = await ctx.new_page(); pg.err = []; pg.on('pageerror', lambda e: pg.err.append(str(e)[:120])); await pg.goto(BASE + 'index.html'); await pg.wait_for_timeout(4000); return ctx, pg
        async def cierra(pg):
            for _ in range(14):
                if not await pg.is_visible('#modal.open'): break
                await pg.evaluate("()=>{const b=document.querySelector('#modal.open #mbox [data-m]:last-child');b&&b.click()}"); await pg.wait_for_timeout(300)
        async def anda(pg, P):
            await cierra(pg); await pg.evaluate("()=>{if(!__o.size)document.querySelector('#loc').click()}"); await pg.wait_for_timeout(500); await pg.evaluate('P=>__gps(P)', P); await pg.wait_for_timeout(1200); await cierra(pg)
        ci = lambda pg: ev(pg, 'Object.keys(S.ci).sort()')
        ctx, pg = await abrir(); L = [x.rsplit(',', 3) for x in SITIOS.split(';')]
        r = await ev(pg, "L=>L.map(([a,o])=>{const c=countryAt(+a,+o);return c&&c.iso})", [[x[1], x[2]] for x in L]); mal = [f'{x[0]}: {x[3]}→{q}' for x, q in zip(L, r) if q != x[3]]; C(f'{len(L)} sitios junto a fronteras de todo el mundo', not mal, f'{len(mal)} mal: ' + ', '.join(mal))
        base0 = await ev(pg, "JSON.parse(JSON.stringify(S))"); hexs = await ev(pg, "[[42.5427,1.7336],[42.541,1.728],[42.538,1.722],[42.536,1.716]].map(q=>h3.latLngToCell(...q,9))"); fr = await ev(pg, "[[43.60,1.44],[43.61,1.45]].map(q=>h3.latLngToCell(...q,9))"); await ctx.close()
        async def viaje(t, pts, esperado, **k):
            ctx, pg = await abrir(); await anda(pg, ruta(pts, **k)); q = await ci(pg); C(t, q == esperado and not pg.err, f'{q} {pg.err}'); await ctx.close()
        await viaje('De Francia a El Pas de la Casa en coche, sin cerrar la app', [(42.527, 1.83), (42.555, 1.775), (42.5445, 1.7355), (42.5427, 1.7336), (42.5328, 1.7258)], ['AD', 'FR'])
        await viaje('De La Seu d\'Urgell a Andorra la Vella, sin cerrar la app', [(42.358, 1.456), (42.434, 1.468), (42.5063, 1.5218)], ['AD', 'ES'])
        await viaje('De Niza a Mónaco y vuelta', [(43.70, 7.27), (43.727, 7.40), (43.738, 7.425), (43.75, 7.44)], ['FR', 'MC'])
        await viaje('De Roma al Vaticano andando', [(41.8986, 12.4769), (41.9029, 12.4534)], ['IT', 'VA'], v=1.3)
        await viaje('De Singapur a Malasia', [(1.43, 103.77), (1.4655, 103.7578)], ['MY', 'SG'])
        await viaje('De España a Portugal por Tui', [(42.055, -8.65), (42.03, -8.633)], ['ES', 'PT'])
        # al lado de la frontera, sin cruzarla, con GPS malo que salta al otro lado: no regala países
        ctx, pg = await abrir(); t = int(time.time() * 1000) - 7200000; P = [[42.4335 + (.0035 if i % 9 == 4 else 0), 1.905 - i * 1e-5, t + i * 5000, 70, 1.2] for i in range(80)]
        lados = await ev(pg, "P=>[...new Set(P.map(q=>{const c=countryAt(q[0],q[1]);return c&&c.iso}))]", P); await anda(pg, P); q = await ci(pg); C('Pasear por Puigcerdà con el GPS dando saltos al lado francés no marca Francia', q == ['ES'] and not pg.err, f'{q} saltos a {lados}'); await ctx.close()
        # modo «solo lugares»
        ctx, pg = await abrir({**base0, 'gm': 'places', 'hex': {}, 'ci': {}}); await anda(pg, ruta([(42.527, 1.83), (42.5445, 1.7355), (42.5063, 1.5218)])); q = await ci(pg); C('Modo sin pintar: también marca Andorra', q == ['AD', 'FR'], q); await ctx.close()
        # progreso ya guardado sin Andorra: se repara solo, una vez, sin perder nada
        G = {**base0, 'seen': 1, 'xp': 900, 'hex': {**{h: 2 for h in hexs}, **{h: 1 for h in fr}}, 'ci': {'ES': 1760000000000, 'FR': 1760000000001}, 'man': {'c': {'FR': 1760000000001}, 'r': {'FR~Bretagne': 1}}, 'wish': {'c': {'JP': 1}, 'p': {}, 'r': {}}}; G.pop('frv', None)
        ctx, pg = await abrir(G); await pg.wait_for_timeout(1500); await cierra(pg); s = await ev(pg, 'JSON.parse(JSON.stringify(S))')
        C('Progreso antiguo: añade Andorra y conserva todo lo demás', sorted(s['ci']) == ['AD', 'ES', 'FR'] and s['ci']['FR'] == G['ci']['FR'] and s['hex'] == G['hex'] and s['man'] == G['man'] and s['wish'] == G['wish'] and s['xp'] >= 1200, [sorted(s['ci']), s['xp']])
        rg = await ev(pg, "async()=>{await Promise.all(['AD','FR'].map(loadReg));if(typeof porPais!=='function')return null;const f=porPais(['AD','FR']);return Object.fromEntries(['AD','FR'].map(i=>[i,RGD[i].map((r,k)=>f(i,k,r)?r.f.properties.g:0).filter(Boolean)]))}")
        C('Provincias: los hexágonos de El Pas pintan Encamp, y Occitania solo por los de Toulouse', bool(rg) and 'Encamp' in rg['AD'] and set(rg['AD']) <= {'Encamp', 'Canillo'} and rg['FR'] == ['Occitanie'], rg)
        await pg.reload(); await pg.wait_for_timeout(4500); s2 = await ev(pg, 'JSON.parse(JSON.stringify(S))'); C('Al volver a abrir no se repite ni suma otra vez', s2['xp'] == s['xp'] and s2['ci'] == s['ci'] and not pg.err, [s2['xp'], pg.err]); await ctx.close()
        G2 = {**G, 'hex': {h: 2 for h in hexs}}; ctx, pg = await abrir(G2); rg = await ev(pg, "async()=>{await loadReg('FR');if(typeof porPais!=='function')return null;const f=porPais(['FR']);return RGD.FR.map((r,k)=>f('FR',k,r)?r.f.properties.g:0).filter(Boolean)}"); C('Estar solo en Andorra no pinta Occitania', rg == [], rg); await ctx.close()
        # el archivo de fronteras no llega: la app abre, no pierde nada y lo repasa la próxima vez
        ctx, pg = await abrir(G, sin='fronteras.json'); await cierra(pg); s = await ev(pg, 'JSON.parse(JSON.stringify(S))'); C('Si no se descarga el archivo de fronteras, abre igual y no pierde nada', s['hex'] == G['hex'] and s['ci'] == G['ci'] and s['xp'] == 900 and not s.get('frv') and not pg.err, [s['ci'], pg.err]); await ctx.close()
        await nav.close()
    print(f'\nFronteras: {sum(res)} de {len(res)}'); sys.exit(0 if all(res) else 1)
asyncio.run(main())
