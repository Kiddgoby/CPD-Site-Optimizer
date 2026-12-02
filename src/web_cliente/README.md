# Vista de cliente (beta visual)

Preestructura de lo que verá el cliente. **No usa todavía los datos ni el modelo**:
el resultado es siempre Barcelona y las cifras son de ejemplo (`js/ejemplo.js`).

## Flujo

1. **Proyecto**: dibujos de CPD que se alternan a la izquierda y formulario a la
   derecha (potencia IT, presupuesto, tipo de centro, refrigeración, PUE, % sin
   emisiones, prioridad y ámbito).
2. **Resultado**: el formulario se estrecha a una columna (y se puede minimizar),
   el mapa ocupa el centro con la comunidad o el municipio en verde y a la derecha
   una columna con scroll explica el porqué (energía, clima, agua, conectividad,
   riesgo, suelo y coste, competencia y alternativas). Al llegar a energía o
   competencia se encienden los nudos o los CPD en el mapa.
3. **A pie de calle**: al pasar el ratón por la zona verde (o con el botón
   «Ver a pie de calle») el mapa se inclina y muestra la ciudad en 3D como una
   maqueta blanca con la parcela del CPD en verde. Se vuelve al sacar el ratón
   del mapa, con el botón o con Escape.

## Puesta en marcha

```powershell
python -m http.server 8765 -d src/web_cliente
```

Abre http://localhost:8765. Necesita internet para las teselas del mapa y la fuente.

## Mapbox o MapLibre

Sin token se usa MapLibre con teselas de OpenFreeMap (mismo API, gratis). Para
usar Mapbox crea `js/config.local.js` (está en `.gitignore`):

```js
export default { mapboxToken: "pk.tu_token_publico" };
```

## Archivos

| Archivo | Qué hace |
|---|---|
| `index.html` | Estructura de las dos fases |
| `css/estilos.css` | Estilos (plano de arquitecto: hormigón claro y verde de suelo apto) |
| `js/app.js` | Fases, formulario, plegado y conmutadores |
| `js/escenas.js` | Dibujos SVG de CPD; admite fotos propias con `fotosCPD` en la configuración |
| `js/mapa.js` | Mapa, zona en verde, capas y transición a 3D |
| `js/porque.js` | Columna de razones con barras, radar y cálculo de costes |
| `js/ejemplo.js` | Resultado de ejemplo (Barcelona) y supuestos de coste |
| `datos/cataluna.geojson` | Municipios de Cataluña simplificados (IGN, NCSE-02) |

Para conectarlo al modelo bastará con sustituir `js/ejemplo.js` por datos
exportados de `data/gold/ranking_municipios.parquet` y `dash_municipios.parquet`.
