#!/usr/bin/env python3
"""
Mira DENTRO de la app compilada (o de la .ipa firmada) antes de subirla a TestFlight, y se detiene si algo no cuadra.
Solo lee. No enseña la clave del satélite, el equipo ni nombres.

    python3 -I comprobar-testflight.py <App.app | archivo.ipa> <commit> <compilación> <carpeta del código> [--sin-firmar] [--con-satelite]
"""
import datetime, hashlib, importlib.util, json, os, plistlib, re, sys, tempfile, zipfile
sys.dont_write_bytecode = True
sp = importlib.util.spec_from_file_location('c', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'comprobar-app-compilada.py'))
c = importlib.util.module_from_spec(sp); sp.loader.exec_module(c)
NORMAL, NOMBRE = c.NORMAL, 'Trace Map'
TEXTOS = ['NSLocationWhenInUseUsageDescription', 'NSLocationAlwaysAndWhenInUseUsageDescription', 'NSCameraUsageDescription', 'NSPhotoLibraryAddUsageDescription']
IGUALES = ['index.html', 'map/fronteras.json', 'map/base.json', 'places.json', 'photos.json', 'lib/almacen.js', 'lib/diagnostico.js', 'licenses/fronteras-odbl.txt']
suma = lambda r: hashlib.sha256(open(r, 'rb').read()).hexdigest()

def revisar(app, commit, comp, src, sin_firmar=False, satelite=False):
    f = []
    if not os.path.isdir(app): return ['no existe la app compilada']
    try: p = plistlib.load(open(os.path.join(app, 'Info.plist'), 'rb'))
    except Exception: return ['Info.plist no se puede leer']
    for k, v in {'CFBundleIdentifier': NORMAL, 'CFBundleDisplayName': NOMBRE, 'CFBundleVersion': comp, 'ITSAppUsesNonExemptEncryption': False, 'TMDiagnostico': True}.items():
        if p.get(k) != v: f.append(f'{k}: {p.get(k)!r} en vez de {v!r}')
    if p.get('UIBackgroundModes') != ['location']: f.append('la ubicación en segundo plano no está como se espera')
    for k in TEXTOS:
        if len(str(p.get(k) or '')) < 20: f.append(f'falta el texto del permiso {k}')
    if not os.path.isfile(os.path.join(app, 'PrivacyInfo.xcprivacy')): f.append('falta la declaración de privacidad')
    try:
        if json.load(open(os.path.join(app, 'capacitor.config.json'), encoding='utf-8')).get('appId') != NORMAL: f.append('appId de Capacitor')
    except (OSError, ValueError): f.append('capacitor.config.json no se puede leer')
    w = os.path.join(app, 'public')
    try: k = json.loads(re.fullmatch(r'window\.TM_CONFIG=(\{.*\});\s*', open(os.path.join(w, 'config.js'), encoding='utf-8').read(), re.S)[1])
    except Exception: k = {}
    if k.get('diagnostico') is not True or 'pruebas' in k: f.append('config.js no es el de TestFlight')
    if k.get('commit') != commit or k.get('compilacion') != comp: f.append('config.js: commit o compilación distintos')
    if bool(k.get('esriKey')) != satelite: f.append('la clave del satélite ' + ('falta' if satelite else 'no debería estar'))   # sin enseñar el valor
    if os.path.exists(os.path.join(w, 'lib', 'pruebas.js')): f.append('lleva las simulaciones de la app de pruebas')
    for x in IGUALES:
        a, b = os.path.join(w, x), os.path.join(src, x)
        if not os.path.isfile(a): f.append('falta ' + x)
        elif not os.path.isfile(b) or suma(a) != suma(b): f.append(x + ' no es igual al del código')
    c.revisar_piezas(app, f, [])
    if sin_firmar and os.path.exists(os.path.join(app, 'embedded.mobileprovision')): f.append('lleva un perfil de Apple y no debería estar firmada')
    return f

def perfil(app, hoy=None):
    hoy = hoy or datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None); f = []
    if not os.path.isfile(os.path.join(app, '_CodeSignature', 'CodeResources')): f.append('no está firmada')
    try: p = plistlib.loads(re.search(rb'<\?xml.*?</plist>', open(os.path.join(app, 'embedded.mobileprovision'), 'rb').read(), re.S)[0])
    except Exception: return f + ['no lleva el perfil de Apple']
    e = p.get('Entitlements', {}); eq = (p.get('TeamIdentifier') or [''])[0]
    if not eq or e.get('application-identifier') != f'{eq}.{NORMAL}': f.append('el perfil es para otra app')
    if e.get('get-task-allow') is not False: f.append('es un perfil de desarrollo')
    if p.get('ProvisionedDevices') or p.get('ProvisionsAllDevices'): f.append('no es un perfil de App Store / TestFlight')
    if e.get('beta-reports-active') is not True: f.append('el perfil no sirve para TestFlight')
    if not p.get('ExpirationDate') or p['ExpirationDate'] < hoy + datetime.timedelta(days=7): f.append('el perfil ha caducado o caduca en menos de 7 días')
    return f

if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if not x.startswith('--')]; sf, sat = '--sin-firmar' in sys.argv, '--con-satelite' in sys.argv
    if len(a) != 4: sys.exit('::error::faltan datos')
    if a[0].endswith('.ipa'):
        with tempfile.TemporaryDirectory() as t:
            try: z = zipfile.ZipFile(a[0]); assert z.testzip() is None; z.extractall(t); L = os.listdir(os.path.join(t, 'Payload')); assert len(L) == 1
            except Exception: sys.exit('::error::no es una .ipa correcta')
            app = os.path.join(t, 'Payload', L[0]); F = revisar(app, *a[1:], satelite=sat) + perfil(app)
    else: F = revisar(a[0], *a[1:], sin_firmar=sf, satelite=sat)
    for x in F: print('::error::' + x)
    if F: sys.exit(1)
    print(f"OK: {NOMBRE} · {NORMAL} · compilación {a[2]} · commit {a[1][:7]} · satélite: {'sí' if sat else 'no'}{'' if sf else ' · firmada para TestFlight'}")
