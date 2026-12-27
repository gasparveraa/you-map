#!/usr/bin/env python3
"""
1) comprobar-app-compilada.py con apps inventadas: acepta la buena y rechaza cada cambio.
2) Cifrar y descifrar con un archivo SIN VALOR y claves creadas aquí para la prueba. Sin claves de Apple ni datos reales.
"""
import sys; sys.dont_write_bytecode = True   # sin archivos temporales en el repositorio
import hashlib, importlib.util, json, os, plistlib, shutil, subprocess, sys, tempfile
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); S = os.path.join(R, '.github', 'scripts')
sp = importlib.util.spec_from_file_location('c', os.path.join(S, 'comprobar-app-compilada.py')); c = importlib.util.module_from_spec(sp); sp.loader.exec_module(c)
ok = []; T = tempfile.mkdtemp(prefix='tm-entrega-'); COM = 'a' * 40
def C(t, b, d=''): ok.append(bool(b)); print(f"{'CORRECTO' if b else 'FALLA   '}  {t}{'  — ' + str(d) if d else ''}")
def app(plist={}, cfg={}, cap='com.tracemapapp.app.pruebas', extra=None, panel=True):
    d = tempfile.mkdtemp(dir=T); os.makedirs(d + '/public/lib')
    p = {'CFBundleIdentifier': 'com.tracemapapp.app.pruebas', 'CFBundleDisplayName': 'Trace PRUEBA GPS', 'UIBackgroundModes': ['location'], **plist}
    plistlib.dump(p, open(d + '/Info.plist', 'wb'), fmt=plistlib.FMT_BINARY); json.dump({'appId': cap}, open(d + '/capacitor.config.json', 'w'))
    open(d + '/public/config.js', 'w').write('window.TM_CONFIG=' + json.dumps({'esriKey': '', 'pruebas': True, 'commit': COM, **cfg}) + ';')
    if panel: open(d + '/public/lib/pruebas.js', 'w').write('x')
    for i, x in enumerate([extra] if isinstance(extra, str) else extra or []):
        q = f'{d}/Pieza{i}.bundle'; os.makedirs(q); plistlib.dump({'CFBundleIdentifier': x} if x else {}, open(q + '/Info.plist', 'wb'))
    return d
P = []; F = c.revisar(app(extra=['pieza.uno', 'pieza.dos']), COM, True, P); C('Acepta la app correcta y enseña sus piezas', not F and [x for _, x in sorted(P)] == ['pieza.uno', 'pieza.dos'], F)
for t, a in [('identificador de la app normal', app({'CFBundleIdentifier': 'com.tracemapapp.app'})), ('identificador vacío', app({'CFBundleIdentifier': ''})), ('nombre de la app normal', app({'CFBundleDisplayName': 'Trace Map'})),
             ('sin ubicación en segundo plano', app({'UIBackgroundModes': []})), ('appId de la app normal', app(cap='com.tracemapapp.app')), ('otro commit', app(cfg={'commit': 'b' * 40})), ('sin marca de pruebas', app(cfg={'pruebas': False})),
             ('con clave del satélite', app(cfg={'esriKey': 'SECRETO-INVENTADO'})), ('sin el panel', app(panel=False)), ('una pieza con el identificador de la app (lo que pasó el 27/12)', app(extra='com.tracemapapp.app.pruebas')), ('una pieza con el de la app normal', app(extra='com.tracemapapp.app')), ('dos piezas con el mismo', app(extra=['pieza.uno', 'pieza.uno'])), ('una pieza sin identificador', app(extra=[''])), ('app que no existe', T + '/nada')]:
    F = c.revisar(a, COM, True); C('Rechaza: ' + t, len(F) == 1 and 'SECRETO' not in str(F), F[0] if F else 'aceptada')
a = app(); open(a + '/embedded.mobileprovision', 'w').write('x'); C('Rechaza: firmada cuando no debía', len(c.revisar(a, COM, True)) == 1)

# la receta: el identificador se pone una sola vez, en el proyecto, y nunca al llamar a xcodebuild
rec = open(os.path.join(R, '.github', 'workflows', 'pruebas-iphone.yml'), encoding='utf-8').read(); C('La receta no vuelve a poner el identificador al compilar ni al firmar', 'PRODUCT_BUNDLE_IDENTIFIER=' not in rec)

def run(*a): return subprocess.run(a, capture_output=True, text=True)
sc = T + '/scripts'; os.mkdir(sc); shutil.copy(S + '/cifrar-entrega.sh', sc)
def clave(n): run('age-keygen', '-o', f'{T}/{n}.txt'); return run('age-keygen', '-y', f'{T}/{n}.txt').stdout.strip()
open(sc + '/entrega-pruebas.pub', 'w').write(clave('buena') + '\n'); clave('mala')
e = T + '/entrega'; os.mkdir(e); open(e + '/SIN-VALOR.txt', 'w').write('ARCHIVO SIN VALOR ñ 🌍\n'); open(e + '/relleno.ipa', 'wb').write(os.urandom(60_000_000))
sha = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest(); H = {n: sha(f'{e}/{n}') for n in ('SIN-VALOR.txt', 'relleno.ipa')}
open(e + '/SUMAS.txt', 'w').write(''.join(f'{h}  {n}\n' for n, h in H.items()))
r = run('bash', sc + '/cifrar-entrega.sh', e, T + '/x.age'); b = open(T + '/x.age', 'rb').read(); C('Cifra 60 MB sin dejar nada legible', r.returncode == 0 and b'SIN VALOR' not in b and b'SIN-VALOR' not in b, r.stdout.strip())
D = lambda f, k, o: run('bash', S + '/descifrar-entrega.sh', f, f'{T}/{k}.txt', f'{T}/{o}')
r = D(T + '/x.age', 'buena', 'o1'); C('Con la clave correcta sale idéntico', r.returncode == 0 and all(sha(f'{T}/o1/{n}') == h for n, h in H.items()), r.stdout.split('\n')[0])
r = D(T + '/x.age', 'mala', 'o2'); C('Con otra clave no se abre', r.returncode and not os.path.exists(T + '/o2'))
x = bytearray(b); x[len(x) // 2] ^= 1; open(T + '/y.age', 'wb').write(x); r = D(T + '/y.age', 'buena', 'o3'); C('Alterado en una sola letra: se rechaza', r.returncode and not os.path.exists(T + '/o3'))
open(T + '/z.age', 'wb').write(b[:-5000]); r = D(T + '/z.age', 'buena', 'o4'); C('Descarga cortada: se rechaza', r.returncode and not os.path.exists(T + '/o4'))
open(e + '/SIN-VALOR.txt', 'a').write('cambio'); run('bash', sc + '/cifrar-entrega.sh', e, T + '/w.age'); r = D(T + '/w.age', 'buena', 'o5'); C('Contenido distinto de sus sumas: se rechaza', r.returncode and not os.path.exists(T + '/o5'))
r = D(T + '/x.age', 'buena', 'o1'); C('No escribe encima de una carpeta que ya existe', r.returncode)
shutil.rmtree(T); print(f'\nEntrega: {sum(ok)} de {len(ok)}'); sys.exit(0 if all(ok) else 1)
