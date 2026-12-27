#!/usr/bin/env python3
"""
Mira una .ipa ya firmada: ¿es «Trace PRUEBA GPS», firma Ad Hoc y lleva algún iPhone registrado?
Solo lee. No enseña UDID, equipo ni nombres: solo cuántos iPhone hay y cuándo caduca.
La firma en sí la comprueba codesign en el Mac; esto mira el contenido.

    python3 -I comprobar-ipa-firmada.py <archivo.ipa> <commit>
"""
import datetime, importlib.util, os, plistlib, re, sys, tempfile, zipfile
sys.dont_write_bytecode = True
sp = importlib.util.spec_from_file_location('c', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'comprobar-app-compilada.py'))
c = importlib.util.module_from_spec(sp); sp.loader.exec_module(c)

def perfil(datos):
    """El perfil de Apple es un sobre firmado con un plist dentro."""
    m = re.search(rb'<\?xml.*?</plist>', datos, re.S); return plistlib.loads(m[0]) if m else None

def revisar(ipa, commit, hoy=None):
    """(fallos, datos que se pueden enseñar)"""
    f, info = [], {}; hoy = hoy or datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    try: z = zipfile.ZipFile(ipa); malo = z.testzip()
    except Exception: return ['no es una .ipa o está cortada'], info
    if malo: return ['la .ipa está dañada'], info
    apps = {n.split('/')[1] for n in z.namelist() if re.match(r'Payload/[^/]+\.app/', n)}
    if len(apps) != 1: return [f'se esperaba una app y hay {len(apps)}'], info
    with tempfile.TemporaryDirectory() as t:
        z.extractall(t); app = os.path.join(t, 'Payload', apps.pop()); f += c.revisar(app, commit)
        with open(os.path.join(app, 'Info.plist'), 'rb') as h: i = plistlib.load(h)
        info['version'], info['compilacion'] = str(i.get('CFBundleShortVersionString')), str(i.get('CFBundleVersion'))
        if not os.path.isfile(os.path.join(app, '_CodeSignature', 'CodeResources')): f.append('no está firmada')
        r = os.path.join(app, 'embedded.mobileprovision')
        try: p = perfil(open(r, 'rb').read())
        except Exception: p = None
        if not p: return f + ['no lleva el perfil de Apple'], info
        e = p.get('Entitlements', {}); a = str(e.get('application-identifier', '')); eq = (p.get('TeamIdentifier') or [''])[0]
        if not eq or a not in (f'{eq}.{c.PRUEBA}', f'{eq}.*'): f.append('el perfil es para otra app')
        if e.get('get-task-allow') is not False: f.append('es un perfil de desarrollo, no Ad Hoc')
        if p.get('ProvisionsAllDevices'): f.append('es un perfil de empresa, no Ad Hoc')
        n = len(p.get('ProvisionedDevices') or []); info['iphones'] = n
        if not n: f.append('no hay ningún iPhone registrado en el perfil')
        cad = p.get('ExpirationDate')
        if not cad or cad < hoy + datetime.timedelta(days=7): f.append('el perfil ha caducado o caduca en menos de 7 días')
        else: info['caduca'] = cad.date().isoformat()
        for k in e:
            if 'application-groups' in k or 'icloud' in k or 'ubiquity' in k: f.append(f'permiso compartido inesperado: {k}')
    return f, info

if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit('::error::faltan datos')
    F, I = revisar(sys.argv[1], sys.argv[2])
    for x in F: print('::error::' + x)
    if F: sys.exit(1)
    print(f"OK: .ipa correcta · versión {I['version']} ({I['compilacion']}) · iPhone registrados: {I['iphones']} · caduca {I['caduca']}")
