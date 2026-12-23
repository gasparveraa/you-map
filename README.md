# Trace Map

Pinta el mundo a pie. El mapa está dividido en hexágonos y cada uno que pisas se pinta de tu color. Desbloquea más de 1.500 lugares (maravillas, Patrimonio de la Humanidad y capitales), descubre países, abre cofres ocultos y cumple retos.

## Cómo se usa en el iPhone

1. Abre la web en Safari.
2. Pulsa el botón de compartir y elige **Añadir a pantalla de inicio**.
3. Abre Trace Map desde su icono y pulsa el botón del GPS para pintar mientras caminas.

## Datos

- Mapa base propio (funciona sin conexión): Natural Earth (dominio público).
- Mapa de calles y nombres: teselas de [OpenFreeMap](https://openfreemap.org) con el esquema © [OpenMapTiles](https://openmaptiles.org) y datos © [colaboradores de OpenStreetMap](https://www.openstreetmap.org/copyright) (Open Database License).
- Mapa satélite: Esri (ArcGIS Location Platform, servicio Static Basemap Tiles). Imágenes © Esri, Maxar, Earthstar Geographics y la comunidad de usuarios GIS. Necesita una clave en `config.js`, que no se guarda en el repositorio (ver `config.example.js`).
- Los créditos del mapa se ven siempre sobre el mapa, según la capa activa, y la lista completa está en Perfil → Créditos y licencias.
- Lugares: Lista del Patrimonio Mundial de la UNESCO y Wikidata (CC0).
- Fotos: Wikimedia Commons, con autor y licencia de cada una en `photos.json` y en la ficha de cada lugar.
- Datos de países: world-countries (Open Database License). Banderas: flag-icons (MIT).
- Librerías incluidas en `lib/`: MapLibre GL JS, h3-js, topojson-client y fflate. Letras incluidas en `fonts/`: Unbounded, Figtree y Noto Sans (SIL Open Font License). Los textos de todas las licencias están en `licenses/`.
