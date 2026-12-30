#!/usr/bin/env python3
"""
Prepara una COPIA del código para TestFlight: la app de verdad (com.tracemapapp.app, «Trace Map») con el registro del GPS encendido.
No firma ni compila nada. La clave del satélite, si la hay, llega en la variable ESRI_KEY_IOS y nunca se enseña.

    [ESRI_KEY_IOS=...] python3 -I preparar-testflight.py <carpeta-con-la-copia> <commit> <compilación>
"""
import json, os, plistlib, re, sys
NORMAL, NOMBRE = 'com.tracemapapp.app', 'Trace Map'
def parar(t): sys.exit('::error::' + t)
def main(src, commit, comp):
    if not re.fullmatch(r'[0-9a-f]{40}', commit): parar('commit no válido')
    if not re.fullmatch(r'\d+(\.\d+){0,2}', comp): parar('número de compilación no válido')
    app = os.path.join(src, 'app', 'ios', 'App')
    ids = re.findall(r'PRODUCT_BUNDLE_IDENTIFIER = ([^;]+);', open(os.path.join(app, 'App.xcodeproj', 'project.pbxproj'), encoding='utf-8').read())
    if ids != [NORMAL, NORMAL]: parar(f'identificadores del proyecto: {ids}')
    j = json.load(open(os.path.join(src, 'app', 'capacitor.config.json'), encoding='utf-8'))
    if (j.get('appId'), j.get('appName')) != (NORMAL, NOMBRE): parar('capacitor.config.json no es el de la app')
    i = os.path.join(app, 'App', 'Info.plist')
    with open(i, 'rb') as f: d = plistlib.load(f)
    if d.get('CFBundleIdentifier') != '$(PRODUCT_BUNDLE_IDENTIFIER)' or d.get('CFBundleDisplayName') != NOMBRE: parar('Info.plist no es el de la app')
    d['TMDiagnostico'] = True
    with open(i, 'wb') as f: plistlib.dump(d, f, sort_keys=False)
    k = os.environ.get('ESRI_KEY_IOS', '').strip()
    with open(os.path.join(src, 'config.js'), 'w', encoding='utf-8') as f: f.write('window.TM_CONFIG=' + json.dumps({'esriKey': k, 'diagnostico': True, 'commit': commit, 'compilacion': comp}) + ';')
    os.remove(os.path.join(src, 'lib', 'pruebas.js'))   # las simulaciones de la app de pruebas no van en esta
    print(f"OK: {NOMBRE} · {NORMAL} · {commit} · compilación {comp} · clave del satélite: {'sí' if k else 'no'}")
if __name__ == '__main__':
    if len(sys.argv) != 4: parar('faltan datos')
    main(*sys.argv[1:])
