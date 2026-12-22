# Trace Map como app de iPhone

Esta carpeta convierte la web de Trace Map en una app nativa de iPhone con [Capacitor](https://capacitorjs.com).
La diferencia con la web: **la app sigue pintando hexágonos con la app cerrada o el móvil bloqueado**,
con el GPS nativo de `ios/App/App/TraceGeo.swift`.

## Qué hay hecho
- Proyecto de Xcode en `ios/` (nombre "Trace Map", identificador `com.tracemapapp.app`, solo iPhone y en vertical).
- Permisos de ubicación y modo de ubicación en segundo plano en `ios/App/App/Info.plist`.
- Manifiesto de privacidad en `ios/App/App/PrivacyInfo.xcprivacy`.
- Icono y pantalla de carga de Trace Map.
- La web (`../index.html`) detecta que está dentro de la app y usa el GPS nativo.
- Cada vez que se sube un cambio, GitHub compila la app en un Mac para comprobar que funciona (flujo "App de iPhone (comprobar)").

## Subir a la App Store
Flujo "Subir a la App Store" (pestaña **Actions**, botón **Run workflow**). Necesita los secretos
`APPLE_TEAM_ID`, `ASC_KEY_ID`, `ASC_ISSUER_ID` y `ASC_KEY_P8`. Apple firma la app en la nube con esa clave.
Los pasos completos están en el documento "Trace Map en la App Store: guía y textos".

## Actualizar la app con los cambios de la web
```
cd app
npm install
npm run sync
```
Necesita Node 24 o más reciente.
