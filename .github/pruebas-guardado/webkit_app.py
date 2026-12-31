#!/usr/bin/python3.12
"""
Abre la app EMPAQUETADA (carpeta app/www) con WebKitGTK en capacitor://localhost, la misma dirección (sin barra al final) que usa en el
iPhone, con el almacén y el GPS IMITADOS. Detecta lo que en http:// no se ve. No es un iPhone ni ejecuta el código Swift.

    apt-get install gir1.2-webkit2-4.1 python3-gi xvfb
    LIBGL_ALWAYS_SOFTWARE=1 xvfb-run -a -s "-screen 0 390x844x24" python3.12 webkit_app.py <carpeta www>
"""
import ast, json, mimetypes, os, sys
from urllib.parse import unquote, urlsplit
import gi; gi.require_version('WebKit2', '4.1'); gi.require_version('Gtk', '3.0')
from gi.repository import Gio, GLib, GObject, Gtk, WebKit2 as W
WWW = os.path.abspath(sys.argv[1]); AQUI = os.path.dirname(os.path.abspath(__file__)); PET = []
def textos(f):   # los textos JS de las otras pruebas, sin ejecutarlas
    o = {}
    for n in ast.parse(open(os.path.join(AQUI, f), encoding='utf-8').read()).body:
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name):
            try: o[n.targets[0].id] = ast.literal_eval(n.value)
            except Exception: pass
    return o
MOCK = next(v for v in textos('etapa2.py').values() if isinstance(v, str) and '__mock' in v and 'morir' not in v and 'registerPlugin' in v)
PRE = "window.__log=[];addEventListener('error',e=>__log.push('error '+e.message));addEventListener('unhandledrejection',e=>__log.push('promesa '+(e.reason&&e.reason.message||e.reason)));{const o=console.error;console.error=(...a)=>{__log.push('consola '+a.map(x=>x&&x.message||String(x)).join(' '));o.apply(console,a)}}"
REC = r"""window.__paso=[];(async()=>{const z=ms=>new Promise(r=>setTimeout(r,ms)),q=s=>document.querySelector(s),C=(n,v)=>__paso.push([n,!!v,v===true||!v?'':String(v).slice(0,110)]);
while(document.readyState!=='complete')await z(200);for(let i=0;i<60&&q('#load');i++)await z(500);
C('La dirección es la del iPhone, sin barra',location.href==='capacitor://localhost');C('Arranca: se quita la pantalla de carga',!q('#load'));
const cie=async()=>{for(let k=0;k<40&&q('#modal.open');k++){q('#mbox [data-m]:last-child').click();await z(300)}};await cie();
try{const n=document.querySelectorAll('#nav button');for(let i=0;i<n.length;i++){n[i].click();await z(1200);C('Pestaña '+n[i].innerText.trim(),i===0||((q('#sheetIn')||{}).innerText||'').length>20)}
 q('#sheetIn details').open=true;await z(400);q('#tmD [data-d=ver]').click();await z(1200);C('Apartado de la prueba y registro',((q('#tmDtxt')||{}).innerText||'').split('\n')[0])}catch(e){C('Pestañas: '+e.message,false)}
for(const u of['photos.json','licenses/fflate.txt','map/detail.json','map/regions/ES.json','fonts/NotoSansRegular/0-255.json'])try{const r=await fetch(u);C('Lee '+u,(await r.arrayBuffer()).byteLength>10)}catch(e){C('Lee '+u,false)}
try{const m=await import(new URL('lib/fflate-0.8.2.js',new URL('.',location.href)).href);C('Carga el lector de ZIP',m.unzipSync&&true)}catch(e){C('Carga el lector de ZIP',false)}
try{const o=JSON.parse(await TMStore.leerGuardado()||'{}');C('Guarda y lee con el almacén del iPhone (imitado)',TMStore.motor==='nativo'&&Object.keys(o).length+' campos')}catch(e){C('Guardado: '+e.message,false)}
window.__fin=1})()"""
ctx = W.WebContext.new_ephemeral(); sm = ctx.get_security_manager(); sm.register_uri_scheme_as_secure('capacitor'); sm.register_uri_scheme_as_cors_enabled('capacitor')
def sirve(r):    # como WebViewAssetHandler de Capacitor: sin extensión -> index.html; lo que no existe, error
    p = unquote(urlsplit(r.get_uri()).path); f = WWW + (p if os.path.splitext(p)[1] else '/index.html'); ok = os.path.isfile(f); PET.append((r.get_uri(), ok))
    if not ok: return r.finish_error(GLib.Error('no existe'))
    d = open(f, 'rb').read(); r.finish(Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(d)), len(d), mimetypes.guess_type(f)[0] or 'application/octet-stream')
ctx.register_uri_scheme('capacitor', sirve); um = W.UserContentManager()
for js in (PRE, textos('noche.py')['JS_GPS'], textos('gps.py')['JS_TG'], MOCK, textos('testflight_app.py')['JS_REG'], REC):
    um.add_script(W.UserScript.new(js, W.UserContentInjectedFrames.TOP_FRAME, W.UserScriptInjectionTime.START, None, None))
v = GObject.new(W.WebView, web_context=ctx, user_content_manager=um); v.get_settings().set_enable_webgl(True)
w = Gtk.Window(); w.set_default_size(390, 844); w.add(v); w.show_all(); SAL = {}; VEZ = [0]
def mira():
    def cb(o, r):
        try: SAL.update(json.loads(o.evaluate_javascript_finish(r).to_string()))
        except Exception as e: SAL['log'] = [str(e)]
        VEZ[0] += 1
        if SAL.get('fin') or VEZ[0] > 60: Gtk.main_quit()
    v.evaluate_javascript('JSON.stringify({fin:window.__fin||0,pasos:window.__paso,log:window.__log,texto:(document.querySelector("#loadT")||{}).textContent})', -1, None, None, None, cb); return True
v.load_uri('capacitor://localhost'); GLib.timeout_add_seconds(2, mira); Gtk.main()
R = [tuple(x) for x in SAL.get('pasos') or []]; falta = [u for u, k in PET if not k]
R += [('Ninguna petición a un sitio que no existe', not falta, ' '.join(falta)), ('Sin errores en la página', not SAL.get('log'), ' | '.join(SAL.get('log') or [])), ('La prueba llega al final', bool(SAL.get('fin')), SAL.get('texto') or '')]
for n, ok, d in R: print(f"{'CORRECTO' if ok else 'FALLA   '}  {n}{'  — ' + d if d else ''}")
print(f"App en capacitor://localhost (WebKit, no iPhone): {sum(x[1] for x in R)} de {len(R)} correctas"); sys.exit(not all(x[1] for x in R))
