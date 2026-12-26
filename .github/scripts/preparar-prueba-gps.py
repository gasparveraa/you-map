#!/usr/bin/env python3
"""
Convierte una COPIA del código en la app de pruebas «Trace PRUEBA GPS»: identificador, nombre, icono y config.js.
No firma ni compila nada. Se detiene si queda algún resto de la identidad de la app normal.

    python3 -I preparar-prueba-gps.py <carpeta-con-la-copia> <commit>
"""
import json, os, plistlib, re, shutil, sys
NORMAL, PRUEBA, NOMBRE = 'com.tracemapapp.app', 'com.tracemapapp.app.pruebas', 'Trace PRUEBA GPS'

def parar(t): sys.exit('::error::' + t)
def main(src, commit):
    if not re.fullmatch(r'[0-9a-f]{40}', commit): parar('commit no válido')
    app = os.path.join(src, 'app', 'ios', 'App')
    p = os.path.join(app, 'App.xcodeproj', 'project.pbxproj'); t = open(p, encoding='utf-8').read()
    t, n = re.subn(r'PRODUCT_BUNDLE_IDENTIFIER = [^;]+;', f'PRODUCT_BUNDLE_IDENTIFIER = {PRUEBA};', t)
    if n != 2: parar(f'se esperaban 2 identificadores y hay {n}')
    open(p, 'w', encoding='utf-8').write(t)
    c = os.path.join(src, 'app', 'capacitor.config.json'); j = json.load(open(c, encoding='utf-8')); j['appId'] = PRUEBA; j['appName'] = NOMBRE
    json.dump(j, open(c, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    i = os.path.join(app, 'App', 'Info.plist')
    with open(i, 'rb') as f: d = plistlib.load(f)
    if d.get('CFBundleIdentifier') != '$(PRODUCT_BUNDLE_IDENTIFIER)': parar('Info.plist no toma el identificador del proyecto')
    if 'location' not in d.get('UIBackgroundModes', []): parar('falta la ubicación en segundo plano')
    d['CFBundleDisplayName'] = NOMBRE
    with open(i, 'wb') as f: plistlib.dump(d, f, sort_keys=False)
    shutil.copyfile(os.path.join(src, '.github', 'pruebas-iphone', 'AppIcon-prueba-gps.png'), os.path.join(app, 'App', 'Assets.xcassets', 'AppIcon.appiconset', 'AppIcon-512@2x.png'))
    open(os.path.join(src, 'config.js'), 'w').write('window.TM_CONFIG=' + json.dumps({'esriKey': '', 'pruebas': True, 'commit': commit}) + ';')
    # comprobaciones finales sobre lo escrito
    ids = set(re.findall(r'PRODUCT_BUNDLE_IDENTIFIER = ([^;]+);', open(p, encoding='utf-8').read()))
    if ids != {PRUEBA}: parar(f'identificadores: {ids}')
    for base, _, fs in os.walk(app):
        for x in fs:
            if x.endswith('.entitlements'): parar('hay permisos compartidos (entitlements): ' + x)
    print(f'OK: {NOMBRE} · {PRUEBA} · {commit}')
if __name__ == '__main__':
    if len(sys.argv) != 3: parar('faltan datos')
    main(sys.argv[1], sys.argv[2])
