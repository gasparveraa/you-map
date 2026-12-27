#!/usr/bin/env python3
"""
La norma de las piezas internas de comprobar-app-compilada.py, con apps INVENTADAS. No es una compilación de verdad.

    python3 piezas.py [otro comprobar-app-compilada.py]
"""
import sys; sys.dont_write_bytecode = True
import importlib.util, json, os, plistlib, shutil, tempfile
G = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts', 'comprobar-app-compilada.py')
sp = importlib.util.spec_from_file_location('c', G); c = importlib.util.module_from_spec(sp); sp.loader.exec_module(c)
T = tempfile.mkdtemp(prefix='tm-piezas-'); COM = 'a' * 40; ok = []; N, P = 'com.tracemapapp.app', 'com.tracemapapp.app.pruebas'
REAL = {'Capacitor_Capacitor.bundle/Info.plist': {'CFBundleIdentifier': 'capacitor-ios.Capacitor.resources'},
        'Base.lproj/LaunchScreen.storyboardc/Info.plist': {'UIViewControllerIdentifiersToNibNames': {'UIViewController-01J': 'UIViewController-01J'}, 'UIStoryboardDesignatedEntryPointIdentifier': 'UIViewController-01J'},
        'Base.lproj/LaunchScreen.storyboardc/01J-view.nib': b'NIBArchive\x01UIView'}
def app(mas={}, quita=()):
    d = tempfile.mkdtemp(dir=T); os.makedirs(d + '/public/lib'); open(d + '/public/lib/pruebas.js', 'w').write('x')
    json.dump({'appId': P}, open(d + '/capacitor.config.json', 'w')); open(d + '/public/config.js', 'w').write('window.TM_CONFIG=' + json.dumps({'esriKey': '', 'pruebas': True, 'commit': COM}) + ';')
    plistlib.dump({'CFBundleIdentifier': P, 'CFBundleDisplayName': 'Trace PRUEBA GPS', 'UIBackgroundModes': ['location']}, open(d + '/Info.plist', 'wb'))
    for n, x in {**{k: v for k, v in REAL.items() if k not in quita}, **mas}.items():
        r = os.path.join(d, n)
        if x is None: os.makedirs(r); continue
        os.makedirs(os.path.dirname(r), exist_ok=True); open(r, 'wb').write(x if isinstance(x, bytes) else plistlib.dumps(x, fmt=plistlib.FMT_BINARY))
    return d
def caso(t, bien, **k):
    pz = []; F = c.revisar(app(**k), COM, True, pz); b = not F if bien else len(F) == 1
    ok.append(b); print(f"{'CORRECTO' if b else 'FALLA   '}  {'Acepta ' if bien else 'Rechaza'}  {t}{'  — ' + '; '.join(F) if F else '' if bien else '  — la ha aceptado'}"); return pz
I = lambda x: {'CFBundleIdentifier': x}
pz = caso('la app como salió del Mac el 27/12: pantalla de inicio sin identificador', True)
b = dict(pz).get('Base.lproj/LaunchScreen.storyboardc', 'no está') is None and dict(pz).get('Capacitor_Capacitor.bundle') == 'capacitor-ios.Capacitor.resources'; ok.append(b); print(f"{'CORRECTO' if b else 'FALLA   '}  La pantalla sale en la lista, sin identificador, y el recurso de Capacitor con el suyo")
caso('una pantalla .nib suelta y otra en carpeta, sin identificador', True, mas={'Vista.nib': b'NIBArchive', 'Otra.nib/runtime.nib': b'NIBArchive'})
caso('una pantalla con un identificador propio que no es de Trace Map', True, mas={'X.storyboardc/Info.plist': I('otra.cosa')})
caso('los cuatro tipos de componente, cada uno con el suyo', True, mas={'Frameworks/A.framework/Info.plist': I('pieza.a'), 'B.bundle/Info.plist': I('pieza.b'), 'PlugIns/C.appex/Info.plist': I('pieza.c'), 'Watch/D.app/Info.plist': I('pieza.d')})
for e in ('framework', 'bundle', 'appex', 'app'):
    caso(f'.{e} sin identificador', False, mas={f'Z.{e}/Info.plist': {'CFBundleName': 'Z'}})
    caso(f'.{e} sin Info.plist', False, mas={f'Z.{e}': None})
    caso(f'.{e} con el identificador de Trace Map', False, mas={f'Z.{e}/Info.plist': I(N)})
caso('.bundle con el de la app de pruebas (el fallo original)', False, mas={'Z.bundle/Info.plist': I(P)})
caso('.bundle con el de Trace Map en mayúsculas', False, mas={'Z.bundle/Info.plist': I('COM.TraceMapApp.App')})
caso('dos componentes con el mismo', False, mas={'Y.bundle/Info.plist': I('igual'), 'Z.framework/Info.plist': I('igual')})
caso('.framework dentro de otro componente, sin identificador', False, mas={'Y.bundle/Info.plist': I('pieza.y'), 'Y.bundle/Z.framework/Info.plist': {}})
for e in ('storyboardc', 'nib'):
    caso(f'.{e} con el identificador de Trace Map', False, mas={f'Z.{e}/Info.plist': I(N)})
    caso(f'.{e} con el de la app de pruebas', False, mas={f'Z.{e}/Info.plist': I(P)})
    caso(f'.{e} con el de Trace Map en otro campo, muy adentro', False, mas={f'Z.{e}/Info.plist': {'a': [{'b': {'c': f'x/{N}/y'}}]}})
caso('.nib dentro de una pantalla, con el de Trace Map en su contenido', False, mas={'Z.storyboardc/v.nib': b'NIBArchive\x00' + N.encode() + b'\x00'})
caso('.nib suelta con el de Trace Map en su contenido', False, mas={'Z.nib': b'NIBArchive\x00' + N.encode()})
caso('otra carpeta de recursos con el de Trace Map', False, mas={'Cosas/Info.plist': I(N)})
caso('.storyboardc con un Info.plist estropeado', False, mas={'Z.storyboardc/Info.plist': b'basura'})
caso('.bundle con un Info.plist estropeado', False, mas={'Z.bundle/Info.plist': b'basura'})
shutil.rmtree(T); print(f'\nPiezas internas: {sum(ok)} de {len(ok)}'); sys.exit(0 if all(ok) else 1)
