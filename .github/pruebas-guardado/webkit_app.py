#!/usr/bin/python3.12
"""
Abre la app EMPAQUETADA (carpeta app/www) con WebKitGTK en capacitor://localhost, la misma dirección (sin barra al final) que usa en el
iPhone, con el almacén y el GPS IMITADOS. Detecta lo que en http:// no se ve. No es un iPhone ni ejecuta el código Swift.

    apt-get install gir1.2-webkit2-4.1 python3-gi xvfb
    npm pack @capacitor/ios@9.2.0        (de ahí sale native-bridge.js, el puente REAL entre la página y el iPhone)
    LIBGL_ALWAYS_SOFTWARE=1 xvfb-run -a -s "-screen 0 390x844x24" python3.12 webkit_app.py <carpeta www> <native-bridge.js>

La página ve window.Capacitor igual que en el iPhone: el puente real y los plugins como los exporta JSExport.swift, con los métodos leídos
de los .swift. NO hay registerPlugin (eso lo aporta @capacitor/core, que la app no lleva). Solo se imita lo que contesta el lado nativo.
"""
import ast, json, mimetypes, os, re, sys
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
C('La dirección es la del iPhone, sin barra',location.href==='capacitor://localhost');C('Arranca: se quita la pantalla de carga',!q('#load'));C('El puente es el real: sin registerPlugin',!window.Capacitor.registerPlugin&&!!window.Capacitor.nativePromise);
await z(2500);C('Enciende el GPS del iPhone en modo pintar',__nat.includes('TraceGeo.start:paint')&&'TraceGeo.start:paint');C('No usa el GPS del navegador',__web===0);
try{const lee=async()=>JSON.parse(await TMStore.leerGuardado()||'{}'),n0=Object.keys((await lee()).hex||{}).length,t0=Date.now()-1200e3;window.__tgMeter([...Array(20)].map((_,i)=>({la:40.4168,ln:-3.655+i*.0008,ac:8,t:t0+i*20000})),true);for(let i=0;i<40&&window.__tgQuedan();i++)await z(300);
const n1=Object.keys((await lee()).hex||{}).length;C('Un camino hecho con la app dormida se pinta y se recoge',window.__tgQuedan()===0&&n1>n0+3&&(n1-n0)+' hexágonos nuevos');window.__tgMeter([{la:40.4168,ln:-3.58,ac:8,t:t0+620000},{la:40.4168,ln:-3.52,ac:8,t:t0+860000}],true);for(let i=0;i<40&&window.__tgQuedan();i++)await z(300);const n2=Object.keys((await lee()).hex||{}).length;C('Dos puntos a 5 km y 4 minutos no se unen con una recta inventada',n2-n1>0&&n2-n1<=2&&(n2-n1)+' hexágonos')}catch(e){C('Camino: '+e.message,false)}
const cie=async()=>{for(let k=0;k<40&&q('#modal.open');k++){q('#mbox [data-m]:last-child').click();await z(300)}};await cie();
try{const n=document.querySelectorAll('#nav button');for(let i=0;i<n.length;i++){n[i].click();await z(1200);C('Pestaña '+n[i].innerText.trim(),i===0||((q('#sheetIn')||{}).innerText||'').length>20)}
 q('#sheetIn details').open=true;await z(400);q('#tmD [data-d=ver]').click();await z(1200);C('El registro dice que usa el GPS del iPhone',/GPS que usa la app: el del iPhone/.test((q('#tmDtxt')||{}).innerText));C('Apartado de la prueba y registro',((q('#tmDtxt')||{}).innerText||'').split('\n')[0])}catch(e){C('Pestañas: '+e.message,false)}
for(const u of['photos.json','licenses/fflate.txt','map/detail.json','map/regions/ES.json','fonts/NotoSansRegular/0-255.json'])try{const r=await fetch(u);C('Lee '+u,(await r.arrayBuffer()).byteLength>10)}catch(e){C('Lee '+u,false)}
try{const m=await import(new URL('lib/fflate-0.8.4.js',new URL('.',location.href)).href);C('Carga el lector de ZIP',m.unzipSync&&true)}catch(e){C('Carga el lector de ZIP',false)}
try{const o=JSON.parse(await TMStore.leerGuardado()||'{}');C('Guarda y lee con el almacén del iPhone (imitado)',TMStore.motor==='nativo'&&Object.keys(o).length+' campos')}catch(e){C('Guardado: '+e.message,false)}
window.__fin=1})()"""
SWIFT = os.path.join(AQUI, '..', '..', 'app', 'ios', 'App', 'App')
def plugin(archivo, nombre):   # lo que genera JSExport.exportJS para cada plugin
    mm = re.findall(r'CAPPluginMethod\(name: "(\w+)", returnType: CAPPluginReturnPromise\)', open(os.path.join(SWIFT, archivo), encoding='utf-8').read()); assert mm, archivo
    return ("(function(w){var a=(w.Capacitor=w.Capacitor||{});var p=(a.Plugins=a.Plugins||{});var t=(p['%s']={});t.addListener=function(e,c){return w.Capacitor.addListener('%s',e,c)};" % (nombre, nombre)
            + ''.join("t['%s']=function(_options){return w.Capacitor.nativePromise('%s','%s',_options)};" % (m, nombre, m) for m in mm) + '})(window);')
NATIVO = r"""(()=>{const N=window.Capacitor.Plugins;window.__nat=[];window.__web=0;
if(navigator.geolocation){const g=navigator.geolocation;for(const k of['watchPosition','getCurrentPosition'])try{const o=g[k].bind(g);g[k]=(...a)=>{window.__web++;return o(...a)}}catch(e){}}
window.webkit={messageHandlers:{bridge:{postMessage(d){d=typeof d==='string'?JSON.parse(d):d;if(d.type!=='message'||!N[d.pluginId])return;window.__nat.push(d.pluginId+'.'+d.methodName+(d.options&&d.options.mode?':'+d.options.mode:''));
 const res=(ok,v,save)=>window.Capacitor.fromNative({callbackId:d.callbackId,pluginId:d.pluginId,methodName:d.methodName,save:!!save,success:ok,data:ok?(v===undefined?{}:JSON.parse(JSON.stringify(v))):undefined,error:ok?undefined:{message:String(v&&v.message||v)}});
 if(d.methodName==='addListener'){N[d.pluginId].addListener(d.options.eventName,x=>res(true,x,true));return}if(d.methodName==='removeListener')return;
 Promise.resolve().then(()=>N[d.pluginId][d.methodName](d.options||{})).then(v=>res(true,v),e=>res(false,e))}}}};
window.Capacitor={DEBUG:false,isLoggingEnabled:false,Plugins:{}};window.WEBVIEW_SERVER_URL='capacitor://localhost';window.CapacitorNativeConfig={cookiesEnabled:false,httpEnabled:false}})();"""
PUENTE = open(sys.argv[2], encoding='utf-8').read()
ctx = W.WebContext.new_ephemeral(); sm = ctx.get_security_manager(); sm.register_uri_scheme_as_secure('capacitor'); sm.register_uri_scheme_as_cors_enabled('capacitor')
def sirve(r):    # como WebViewAssetHandler de Capacitor: sin extensión -> index.html; lo que no existe, error
    p = unquote(urlsplit(r.get_uri()).path); f = WWW + (p if os.path.splitext(p)[1] else '/index.html'); ok = os.path.isfile(f); PET.append((r.get_uri(), ok))
    if not ok: return r.finish_error(GLib.Error('no existe'))
    d = open(f, 'rb').read(); r.finish(Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(d)), len(d), mimetypes.guess_type(f)[0] or 'application/octet-stream')
ctx.register_uri_scheme('capacitor', sirve); um = W.UserContentManager()
for js in (PRE, textos('noche.py')['JS_GPS'], textos('gps.py')['JS_TG'], MOCK, textos('testflight_app.py')['JS_REG'], NATIVO, PUENTE, plugin('TraceGeo.swift', 'TraceGeo'), plugin('TraceStore.swift', 'TraceStore'), REC):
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
