#!/usr/bin/env python3
"""
La preparación de la firma y de la instalación con datos INVENTADOS: ni claves de Apple, ni una .ipa de verdad, ni Tailscale.
La .ipa es una imitación sin firma real; sirve para probar las comprobaciones, no se puede instalar.

    python3 firma.py [captura.html]
"""
import sys; sys.dont_write_bytecode = True
import datetime, functools, hashlib, http.server, importlib.util, json, os, plistlib, re, shutil, subprocess, tempfile, threading, urllib.parse, urllib.request, zipfile
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); S = os.path.join(R, '.github', 'scripts'); T = tempfile.mkdtemp(prefix='tm-firma-'); COM = 'a' * 40; ok = []
def mod(n): sp = importlib.util.spec_from_file_location(n[:3], os.path.join(S, n)); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m
F, P = mod('comprobar-ipa-firmada.py'), mod('preparar-instalacion.py')
def C(t, b, d=''): ok.append(bool(b)); print(f"{'CORRECTO' if b else 'FALLA   '}  {t}{'  — ' + str(d) if d else ''}")
# 1) datos para firmar
clave = subprocess.run('openssl ecparam -genkey -name prime256v1 -noout | openssl pkcs8 -topk8 -nocrypt', shell=True, capture_output=True, text=True).stdout
B = {'APPLE_TEAM_ID': 'ABCDE12345', 'ASC_KEY_ID': 'KEYID12345', 'ASC_ISSUER_ID': '12345678-1234-1234-1234-1234567890ab', 'ASC_KEY_P8': clave}
def datos(**k): e = {**{a: b for a, b in os.environ.items() if a not in B}, **{a: b for a, b in {**B, **k}.items() if b is not None}}; return subprocess.run(['bash', S + '/comprobar-datos-firma.sh'], capture_output=True, text=True, env=e)
r = datos(); C('Datos completos: sigue', r.returncode == 0, r.stdout.strip()); r = datos(ASC_KEY_P8=clave.strip()); C('Clave pegada sin el último salto de línea: también vale', r.returncode == 0)
for k in B: r = datos(**{k: None}); C(f'Falta {k}: se detiene y lo nombra', r.returncode and k in r.stdout and r.stdout.count('::error::') == 1)
r = datos(ASC_KEY_P8=''.join(clave.split('\n')[1:-2])); C('Clave sin las líneas BEGIN y END: se detiene', r.returncode)
r = datos(APPLE_TEAM_ID='VALOR-MALO-77', ASC_KEY_P8='VALOR-MALO-88'); C('No enseña nunca los valores', r.returncode and 'VALOR-MALO' not in r.stdout + r.stderr)
# 2) .ipa imitada
def ipa(n='x.ipa', perfil={}, ent={}, plist={}, quita=(), com=COM):
    d = tempfile.mkdtemp(dir=T) + '/Payload/App.app'; os.makedirs(d + '/public/lib'); os.makedirs(d + '/_CodeSignature')
    plistlib.dump({'CFBundleIdentifier': F.c.PRUEBA, 'CFBundleDisplayName': F.c.NOMBRE, 'UIBackgroundModes': ['location'], 'CFBundleShortVersionString': '1.0', 'CFBundleVersion': '27', **plist}, open(d + '/Info.plist', 'wb'))
    json.dump({'appId': F.c.PRUEBA}, open(d + '/capacitor.config.json', 'w')); open(d + '/public/config.js', 'w').write('window.TM_CONFIG=' + json.dumps({'esriKey': '', 'pruebas': True, 'commit': com}) + ';'); open(d + '/public/lib/pruebas.js', 'w').write('x'); open(d + '/_CodeSignature/CodeResources', 'w').write('x')
    pf = {'TeamIdentifier': ['ABCDE12345'], 'ProvisionedDevices': ['UDID-INVENTADO-1'], 'ExpirationDate': datetime.datetime.now() + datetime.timedelta(days=300), 'Entitlements': {'application-identifier': 'ABCDE12345.' + F.c.PRUEBA, 'get-task-allow': False, **ent}, **perfil}
    open(d + '/embedded.mobileprovision', 'wb').write(b'\x30\x82\x01' + plistlib.dumps(pf) + b'\x00\xff')
    for q in quita: os.remove(f'{d}/{q}')
    s = f'{T}/{n}'; z = zipfile.ZipFile(s, 'w', zipfile.ZIP_DEFLATED)
    for b, _, fs in os.walk(d):
        for x in fs: z.write(f'{b}/{x}', os.path.relpath(f'{b}/{x}', d[:-len('/Payload/App.app')]))
    z.close(); return s
buena = ipa('buena.ipa'); f, i = F.revisar(buena, COM); C('Acepta una .ipa correcta', not f and i['iphones'] == 1, f or i)
f, _ = F.revisar(ipa(ent={'application-identifier': 'ABCDE12345.*'}), COM); C('Acepta el perfil general que a veces crea Xcode', not f, f)
for t, a in [('de desarrollo', dict(ent={'get-task-allow': True})), ('sin ningún iPhone', dict(perfil={'ProvisionedDevices': []})), ('perfil caducado', dict(perfil={'ExpirationDate': datetime.datetime(2026, 1, 1)})), ('perfil de otra app', dict(ent={'application-identifier': 'ABCDE12345.otra.app'})),
             ('con identificador de la app normal', dict(plist={'CFBundleIdentifier': F.c.NORMAL})), ('sin firmar', dict(quita=['_CodeSignature/CodeResources'])), ('sin perfil', dict(quita=['embedded.mobileprovision'])), ('de otro commit', dict(com='b' * 40)), ('con iCloud', dict(ent={'com.apple.developer.icloud-services': ['x']})), ('de empresa', dict(perfil={'ProvisionsAllDevices': True}))]:
    f, _ = F.revisar(ipa(**a), COM); C('Rechaza: ' + t, len(f) == 1 and 'UDID' not in str(f) and 'ABCDE12345' not in str(f), f)
open(T + '/rota.ipa', 'wb').write(open(buena, 'rb').read()[:-300]); C('Rechaza: descarga cortada', F.revisar(T + '/rota.ipa', COM)[0])
# 3) carpeta de instalación, servida SOLO dentro de este ordenador para seguir los mismos pasos que daría el iPhone
BASE = 'https://pc-inventado.red-inventada.ts.net:8443'; sal = T + '/web'; H, enlace = P.preparar(buena, COM, BASE, sal); C('Prepara tres archivos', sorted(os.listdir(sal)) == ['TracePruebaGPS-27.ipa', 'index.html', 'instalar-27.plist'])
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(type('Q', (http.server.SimpleHTTPRequestHandler,), {'log_message': lambda *a: None}), directory=sal)); threading.Thread(target=srv.serve_forever, daemon=True).start()
baja = lambda u: urllib.request.build_opener(urllib.request.ProxyHandler({})).open(u.replace(BASE, f'http://127.0.0.1:{srv.server_address[1]}')).read()
pag = baja(BASE + '/').decode(); import html as h_; e = h_.unescape(re.search(r'<a href="([^"]+)"', pag)[1]); q = urllib.parse.parse_qs(urllib.parse.urlsplit(e).query); m = plistlib.loads(baja(q['url'][0]))['items'][0]
C('Página → manifiesto → app: llega idéntica', e == enlace and e.startswith('itms-services://') and q['action'] == ['download-manifest'] and hashlib.sha256(baja(m['assets'][0]['url'])).digest() == hashlib.sha256(open(buena, 'rb').read()).digest())
C('El manifiesto coincide con la app', m['metadata'] == {'bundle-identifier': F.c.PRUEBA, 'bundle-version': '1.0', 'kind': 'software', 'title': 'Trace PRUEBA GPS'}); C('Página y manifiesto sin UDID ni equipo', all(x not in pag + baja(q['url'][0]).decode() for x in ('UDID', 'ABCDE12345')))
for t, a in [('dirección sin HTTPS', (buena, COM, BASE.replace('https', 'http'), T + '/w2')), ('el puerto de «Trace PRUEBA»', (buena, COM, BASE[:-5], T + '/w3')), ('una web pública', (buena, COM, 'https://ejemplo.com:8443', T + '/w4')), ('una .ipa mala', (ipa(quita=['embedded.mobileprovision']), COM, BASE, T + '/w5')), ('escribir encima de una carpeta', (buena, COM, BASE, sal))]:
    try: P.preparar(*a); b = False
    except ValueError as x: b = str(x)
    C('No prepara: ' + t, b and (a[3] == sal or not os.path.exists(a[3])), b)
if len(sys.argv) > 1: shutil.copy(sal + '/index.html', sys.argv[1])
srv.shutdown(); shutil.rmtree(T); print(f'\nFirma e instalación: {sum(ok)} de {len(ok)}'); sys.exit(0 if all(ok) else 1)
