#!/usr/bin/env python3
"""
Ejecuta los pasos de firma de pruebas-iphone.yml, tal como están escritos, con xcodebuild y codesign IMITADOS y secretos inventados.
Comprueba el orden, que al registro público no sale nada sensible y que la entrega cifrada se abre. NO firma nada ni habla con Apple.
"""
import sys; sys.dont_write_bytecode = True
import json, os, plistlib, re, shutil, subprocess, tempfile, yaml
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); ok = []
def C(t, b, d=''): ok.append(bool(b)); print(f"{'CORRECTO' if b else 'FALLA   '}  {t}{'  — ' + str(d) if d else ''}")
pasos = yaml.safe_load(open(R + '/.github/workflows/pruebas-iphone.yml', encoding='utf-8'))['jobs']['compilar']['steps']
paso = lambda n: next(p['run'] for p in pasos if p.get('name', '').startswith(n)).replace('${{ github.run_number }}', '27')
FALSO = r'''#!/usr/bin/env python3
import datetime, json, os, plistlib, sys, zipfile
a = sys.argv[1:]; v = lambda k: a[a.index(k) + 1]; print('xcodebuild imitado: equipo ' + os.environ.get('TEAM', '') + ' UDID-INVENTADO-1'); open(os.environ['F_LOG'], 'a').write(' '.join(a) + '\n')
assert os.path.isfile(v('-authenticationKeyPath'))
if 'archive' in a:
    if os.environ.get('F_FALLA') == 'archivo': print('error: Revoke certificate UDID-INVENTADO-1'); sys.exit(65)
    d = v('-archivePath') + '/Products/Applications/App.app'; os.makedirs(d + '/public/lib'); os.makedirs(d + '/_CodeSignature')
    plistlib.dump({'CFBundleIdentifier': 'com.tracemapapp.app.pruebas', 'CFBundleDisplayName': 'Trace PRUEBA GPS', 'UIBackgroundModes': ['location'], 'CFBundleShortVersionString': '1.0', 'CFBundleVersion': '27'}, open(d + '/Info.plist', 'wb'))
    json.dump({'appId': 'com.tracemapapp.app.pruebas'}, open(d + '/capacitor.config.json', 'w')); open(d + '/public/config.js', 'w').write('window.TM_CONFIG=' + json.dumps({'esriKey': '', 'pruebas': True, 'commit': os.environ['COMMIT']}) + ';')
    for x in ('/public/lib/pruebas.js', '/_CodeSignature/CodeResources'): open(d + x, 'w').write('x')
else:
    if os.environ.get('F_FALLA') == 'exportar': print('error: exportArchive: Cloud signing permission error'); sys.exit(70)
    o = plistlib.load(open(v('-exportOptionsPlist'), 'rb')); assert o['method'] == 'release-testing' and o['destination'] == 'export' and o['teamID'] == os.environ['TEAM'], o
    d = v('-archivePath') + '/Products/Applications/App.app'; dev = [] if os.environ.get('F_FALLA') == 'sin-iphone' else ['UDID-INVENTADO-1']
    open(d + '/embedded.mobileprovision', 'wb').write(b'\x30\x82' + plistlib.dumps({'TeamIdentifier': [os.environ['TEAM']], 'ProvisionedDevices': dev, 'ExpirationDate': datetime.datetime.now() + datetime.timedelta(days=300), 'Entitlements': {'application-identifier': os.environ['TEAM'] + '.com.tracemapapp.app.pruebas', 'get-task-allow': False}}))
    z = zipfile.ZipFile(v('-exportPath') + '/App.ipa', 'w')
    for b, _, fs in os.walk(d):
        for x in fs: z.write(f'{b}/{x}', 'Payload/App.app/' + os.path.relpath(f'{b}/{x}', d))
    z.close()
'''
CLAVE = subprocess.run('openssl ecparam -genkey -name prime256v1 -noout | openssl pkcs8 -topk8 -nocrypt', shell=True, capture_output=True, text=True).stdout
def ensayo(falla=''):
    T = tempfile.mkdtemp(prefix='tm-ensayo-'); W = T + '/repo'; shutil.copytree(R + '/.github', W + '/.github'); os.makedirs(T + '/bin'); os.makedirs(T + '/rt')
    for n, s in {'xcodebuild': FALSO, 'codesign': '#!/bin/sh\nexit 0\n'}.items(): open(f'{T}/bin/{n}', 'w').write(s); os.chmod(f'{T}/bin/{n}', 0o755)
    subprocess.run(['age-keygen', '-o', T + '/k.txt'], capture_output=True); open(W + '/.github/scripts/entrega-pruebas.pub', 'w').write(subprocess.run(['age-keygen', '-y', T + '/k.txt'], capture_output=True, text=True).stdout)
    e = {**os.environ, 'PATH': T + '/bin:' + os.environ['PATH'], 'RUNNER_TEMP': T + '/rt', 'GITHUB_WORKSPACE': W, 'COMMIT': 'a' * 40, 'NOMBRE': 'Trace PRUEBA GPS', 'BUNDLE': 'com.tracemapapp.app.pruebas', 'SRC': W, 'F_FALLA': falla, 'F_LOG': T + '/log',
         'TEAM': 'EQUIPOINV1', 'KID': 'CLAVEINV01', 'ISS': '12345678-1234-1234-1234-1234567890ab', 'ASC_KEY_ID': 'CLAVEINV01', 'ASC_KEY_P8': CLAVE}
    def corre(n): return subprocess.run(['bash', '--noprofile', '--norc', '-eo', 'pipefail', '-c', paso(n)], cwd=W, env=e, capture_output=True, text=True)
    a = corre('Preparar la clave'); f = corre('Empaquetar y firmar'); b = corre('Borrar la clave'); borrada = not os.path.exists(T + '/rt/keys'); c = corre('Cifrar el .ipa')
    pub = ''.join(x.stdout + x.stderr for x in (a, f, b, c)); r = subprocess.run(['bash', W + '/.github/scripts/descifrar-entrega.sh', T + '/rt/entrega.age', T + '/k.txt', T + '/abierto'], capture_output=True, text=True)
    dentro = sorted(os.listdir(T + '/abierto')) if r.returncode == 0 else r.stdout; reg = open(T + '/abierto/registro-firma.txt').read() if r.returncode == 0 else ''; orden = open(T + '/log').read(); shutil.rmtree(T); return f.returncode, pub, borrada, dentro, reg, orden
SENS = ('UDID-INVENTADO', 'EQUIPOINV1', 'CLAVEINV01', 'BEGIN PRIVATE')
s, pub, bor, den, reg, orden = ensayo()
C('Los pasos encajan de principio a fin', s == 0 and den == ['App.ipa', 'LEEME-PRUEBAS.txt', 'SUMAS.txt', 'registro-firma.txt'], den); C('Nada sensible en el registro público', not any(x in pub for x in SENS), pub.strip().replace('\n', ' · ')); C('La clave se borra del Mac', bor)
C('La comprobación de la .ipa queda en el registro cifrado', 'iPhone registrados: 1' in reg); C('No pide a Apple registrar aparatos ni subir nada', 'DeviceRegistration' not in orden and 'upload' not in orden.lower()); C('El identificador no se fuerza al firmar', 'PRODUCT_BUNDLE_IDENTIFIER' not in orden)
for t, k, txt in [('archivar', 'archivo', 'Revoke certificate'), ('exportar por permisos', 'exportar', 'Cloud signing permission'), ('ningún iPhone registrado', 'sin-iphone', 'ningún iPhone')]:
    s, pub, bor, den, reg, _ = ensayo(k); C(f'Falla: {t}. Se detiene, avisa, y el motivo llega solo cifrado', s != 0 and bor and txt in reg and txt not in pub and 'La firma ha fallado' in pub and not any(x in pub for x in SENS))
print(f'\nEnsayo de la firma: {sum(ok)} de {len(ok)}'); sys.exit(0 if all(ok) else 1)
