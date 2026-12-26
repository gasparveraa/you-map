#!/usr/bin/env python3
"""
Mira DENTRO de la app ya compilada y se detiene si no es exactamente «Trace PRUEBA GPS».
Solo lee. No firma, no cambia nada y no enseña claves.

    python3 -I comprobar-app-compilada.py <ruta a App.app> <commit de 40 letras> [--sin-firmar]
"""
import json, os, plistlib, re, sys
PRUEBA, NOMBRE, NORMAL = 'com.tracemapapp.app.pruebas', 'Trace PRUEBA GPS', 'com.tracemapapp.app'

def revisar(app, commit, sin_firmar=False):
    """Lista de fallos; vacía si todo coincide."""
    f = []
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
    # piezas de dentro (frameworks, extensiones): ninguna con el identificador de la app normal ni repetido
    for base, ds, fs in os.walk(app):
        if base == app or 'Info.plist' not in fs: continue
        try:
            with open(os.path.join(base, 'Info.plist'), 'rb') as h: x = plistlib.load(h).get('CFBundleIdentifier')
        except Exception: continue
        if x in (PRUEBA, NORMAL): f.append(f'{os.path.relpath(base, app)} repite el identificador {x}')
    if sin_firmar and os.path.exists(os.path.join(app, 'embedded.mobileprovision')): f.append('lleva un perfil de Apple y no debería estar firmada')
    return f

if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if len(a) != 2: sys.exit('::error::faltan datos')
    F = revisar(a[0], a[1], '--sin-firmar' in sys.argv)
    for x in F: print('::error::' + x)
    if F: sys.exit(1)
    print(f'OK: dentro de la app compilada: {NOMBRE} · {PRUEBA} · {a[1]}')
