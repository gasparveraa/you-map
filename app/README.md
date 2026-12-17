# Trace Map como app de iPhone

Esta carpeta convierte la web de Trace Map en una app nativa de iPhone con [Capacitor](https://capacitorjs.com).
La diferencia con la web: **la app sigue pintando hexágonos con la app cerrada o el móvil bloqueado**
(GPS en segundo plano con `@capacitor-community/background-geolocation`).

## Qué hay hecho
- Proyecto de Xcode en `ios/` (nombre "Trace Map", identificador `io.github.gasparveraa.youmap`).
- Permisos de ubicación y modo de ubicación en segundo plano en `ios/App/App/Info.plist`.
- Icono y pantalla de carga de Trace Map.
- La web (`../index.html`) detecta que está dentro de la app y usa el GPS nativo. Si el GPS estaba encendido, se vuelve a encender solo al abrir la app.
- Cada vez que se sube un cambio, GitHub compila la app en un Mac para comprobar que funciona (pestaña **Actions** del repositorio).

## Qué falta para la App Store
1. Cuenta de desarrollador de Apple (Apple Developer Program, unos 99 € al año).
2. Firmar y subir la app: con un Mac (Xcode) o con un servicio en la nube (por ejemplo, GitHub Actions con los certificados de la cuenta).
3. Ficha de la App Store: capturas, descripción y política de privacidad.

## Actualizar la app con los cambios de la web
```
cd app
npm install
npm run sync
```
Necesita Node 24 o más reciente.
