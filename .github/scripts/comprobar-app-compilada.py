#!/usr/bin/env python3
"""
Mira DENTRO de la app ya compilada y se detiene si no es exactamente «Trace PRUEBA GPS».
Solo lee. No firma, no cambia nada y no enseña claves.

    python3 -I comprobar-app-compilada.py <ruta a App.app> <commit de 40 letras> [--sin-firmar]
"""
import json, os, plistlib, re, sys
PRUEBA, NOMBRE, NORMAL = 'com.tracemapapp.app.pruebas', 'Trace PRUEBA GPS', 'com.tracemapapp.app'
COMPONENTES, PANTALLAS = {'.framework', '.bundle', '.appex', '.app'}, {'.storyboardc', '.nib'}

def textos(v):
    """Todos los textos de un Info.plist, a cualquier profundidad."""
    if isinstance(v, str): yield v
    elif isinstance(v, dict):
        for k, x in v.items(): yield from textos(k); yield from textos(x)
    elif isinstance(v, (list, tuple)):
        for x in v: yield from textos(x)
    elif isinstance(v, bytes): yield v.decode('latin-1')

def revisar_piezas(app, f, piezas):
    """Añade a `f` los fallos de lo que hay dentro de la app: frameworks, pantallas y demás."""
    # piezas de dentro. Los componentes (.framework, .bundle, .appex, .app) deben llevar SU identificador, sin repetirlo.
    # Las pantallas compiladas (.storyboardc, .nib) y otras carpetas pueden no tenerlo. Ninguna puede llevar uno de Trace Map.
    vistos = {}
    def dentro(ruta):
        try:
            with open(ruta, 'rb') as h: return NORMAL.encode() in h.read().lower()
        except OSError: f.append(f'{os.path.relpath(ruta, app)}: no se puede leer'); return False
    for base, ds, fs in os.walk(app):
        ds.sort(); pieza = os.path.relpath(base, app); tipo = os.path.splitext(base)[1].lower()
        en_pantalla = any(os.path.splitext(x)[1].lower() in PANTALLAS for x in pieza.split(os.sep))
        for x in sorted(fs):
            suelta = os.path.splitext(x)[1].lower() in PANTALLAS and not en_pantalla
            if suelta: piezas.append((os.path.relpath(os.path.join(base, x), app), None))
            if (suelta or (en_pantalla and x != 'Info.plist')) and dentro(os.path.join(base, x)): f.append(f'{os.path.relpath(os.path.join(base, x), app)} contiene un identificador de Trace Map')
        if base == app: continue
        if 'Info.plist' not in fs:
            if tipo in COMPONENTES: piezas.append((pieza, None)); f.append(f'{pieza} no tiene Info.plist ni identificador')
            elif tipo in PANTALLAS: piezas.append((pieza, None))
            continue
        try:
            with open(os.path.join(base, 'Info.plist'), 'rb') as h: d = plistlib.load(h); x = d.get('CFBundleIdentifier')
        except Exception: f.append(f'{pieza}: su Info.plist no se puede leer'); continue
        piezas.append((pieza, x))
        if en_pantalla and any(NORMAL in v.lower() for v in textos(d)): f.append(f'{pieza} contiene un identificador de Trace Map'); continue
        if not x:
            if tipo in COMPONENTES: f.append(f'{pieza} no tiene identificador')
            continue
        if not isinstance(x, str) or not re.fullmatch(r'[A-Za-z0-9.-]+', x): f.append(f'{pieza}: identificador no válido {x!r}'); continue
        k = x.lower()   # iOS no distingue mayúsculas en los identificadores
        if k == NORMAL or k.startswith(NORMAL + '.'): f.append(f'{pieza} repite el identificador {x}')
        elif k in vistos: f.append(f'{pieza} y {vistos[k]} tienen el mismo identificador {x}')
        vistos.setdefault(k, pieza)

def revisar(app, commit, sin_firmar=False, piezas=None):
    """Lista de fallos; vacía si todo coincide. En `piezas` deja (pieza, identificador) de cada componente de dentro."""
    f = []; piezas = [] if piezas is None else piezas
    def lee(*r, modo='r'):
        try:
            with open(os.path.join(app, *r), modo, **({} if 'b' in modo else {'encoding': 'utf-8'})) as h: return h.read()
        except OSError: f.append('falta ' + '/'.join(r)); return None
    if not re.fullmatch(r'[0-9a-f]{40}', commit): return ['commit no válido']
    if not os.path.isdir(app): return ['no existe la app compilada']
    d = lee('Info.plist', modo='rb')
    try: p = plistlib.loads(d) if d else {}
    except Exception: p = {}; f.append('Info.plist no se puede leer')
    if p.get('CFBundleIdentifier') != PRUEBA: f.append(f"identificador: {p.get('CFBundleIdentifier')!r} en vez de {PRUEBA!r}")
    if p.get('CFBundleDisplayName') != NOMBRE: f.append(f"nombre: {p.get('CFBundleDisplayName')!r}")
    if 'location' not in p.get('UIBackgroundModes', []): f.append('falta la ubicación en segundo plano')
    j = lee('capacitor.config.json')
    try:
        if j is not None and json.loads(j).get('appId') != PRUEBA: f.append(f"appId de Capacitor: {json.loads(j).get('appId')!r}")
    except ValueError: f.append('capacitor.config.json no se puede leer')
    c = lee('public', 'config.js')
    if c is not None:
        m = re.fullmatch(r'window\.TM_CONFIG=(\{.*\});\s*', c, re.S)
        try: k = json.loads(m[1]) if m else {}
        except ValueError: k = {}
        if k.get('pruebas') is not True: f.append('no está marcada como app de pruebas')
        if k.get('commit') != commit: f.append(f"commit: {k.get('commit')!r} en vez de {commit!r}")
        if k.get('esriKey') != '': f.append('lleva algo en la clave del satélite')   # sin enseñar el valor
    lee('public', 'lib', 'pruebas.js')
    revisar_piezas(app, f, piezas)
    if sin_firmar and os.path.exists(os.path.join(app, 'embedded.mobileprovision')): f.append('lleva un perfil de Apple y no debería estar firmada')
    return f

if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if len(a) != 2: sys.exit('::error::faltan datos')
    P = []; F = revisar(a[0], a[1], '--sin-firmar' in sys.argv, P)
    for n, x in P: print(f"   pieza: {n} · {x or 'sin identificador'}")
    if not P: print('   sin piezas con identificador propio')
    for x in F: print('::error::' + x)
    if F: sys.exit(1)
    print(f'OK: dentro de la app compilada: {NOMBRE} · {PRUEBA} · {a[1]}')
