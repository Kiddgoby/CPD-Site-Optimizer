// Mapa de la vista de cliente.
// Con token usa Mapbox GL JS; sin token, MapLibre GL JS (mismo API) con OpenFreeMap.
// Fase 2D: España con la zona recomendada en verde.
// Fase 3D: al pasar el ratón por la zona, la cámara se inclina a pie de calle y
// aparece la ciudad en 3D como una maqueta blanca, con la parcela del CPD en verde.

const MAPBOX = { version: "3.9.0", estilo: "mapbox://styles/mapbox/light-v11",
  edificios: { fuente: "composite", capa: "building", altura: ["get", "height"], base: ["get", "min_height"] } };
const MAPLIBRE = { version: "5.6.0", estilo: "https://tiles.openfreemap.org/styles/positron",
  edificios: { fuente: "openmaptiles", capa: "building",
    altura: ["coalesce", ["get", "render_height"], 8], base: ["coalesce", ["get", "render_min_height"], 0] } };

const ESPANA = [[-9.6, 35.6], [4.6, 44.0]];
const VERDE = "#1f8f55";
const VERDE_OSCURO = "#146b3e";

function cargarScript(src) {
  return new Promise((ok, mal) => {
    const s = document.createElement("script");
    s.src = src; s.onload = ok; s.onerror = () => mal(new Error(`No se pudo cargar ${src}`));
    document.head.append(s);
  });
}
function cargarCss(href) {
  const l = document.createElement("link");
  l.rel = "stylesheet"; l.href = href; document.head.append(l);
}

async function cargarLibreria(token) {
  if (token) {
    cargarCss(`https://api.mapbox.com/mapbox-gl-js/v${MAPBOX.version}/mapbox-gl.css`);
    await cargarScript(`https://api.mapbox.com/mapbox-gl-js/v${MAPBOX.version}/mapbox-gl.js`);
    window.mapboxgl.accessToken = token;
    return { gl: window.mapboxgl, cfg: MAPBOX };
  }
  cargarCss(`https://unpkg.com/maplibre-gl@${MAPLIBRE.version}/dist/maplibre-gl.css`);
  await cargarScript(`https://unpkg.com/maplibre-gl@${MAPLIBRE.version}/dist/maplibre-gl.js`);
  return { gl: window.maplibregl, cfg: MAPLIBRE };
}

// Rectángulo girado (parcela del CPD) en coordenadas geográficas.
function parcela([lon, lat], largoM, anchoM, grados) {
  const mLat = 111320, mLon = 111320 * Math.cos((lat * Math.PI) / 180);
  const a = (grados * Math.PI) / 180;
  const esquinas = [[-1, -1], [1, -1], [1, 1], [-1, 1], [-1, -1]].map(([sx, sy]) => {
    const x = (sx * largoM) / 2, y = (sy * anchoM) / 2;
    const xr = x * Math.cos(a) - y * Math.sin(a), yr = x * Math.sin(a) + y * Math.cos(a);
    return [lon + xr / mLon, lat + yr / mLat];
  });
  return { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [esquinas] } };
}

function puntos(lista) {
  return { type: "FeatureCollection", features: lista.map(([lon, lat, nombre]) => ({
    type: "Feature", properties: { nombre }, geometry: { type: "Point", coordinates: [lon, lat] } })) };
}

function limites(geojson) {
  let o = 180, s = 90, e = -180, n = -90;
  const recorrer = (c) => (typeof c[0] === "number"
    ? (o = Math.min(o, c[0]), e = Math.max(e, c[0]), s = Math.min(s, c[1]), n = Math.max(n, c[1]))
    : c.forEach(recorrer));
  geojson.features.forEach((f) => recorrer(f.geometry.coordinates));
  return [[o, s], [e, n]];
}

export async function crearMapa({ contenedor, token, lugar, alCambiarVista }) {
  const { gl, cfg } = await cargarLibreria(token);
  const zona = await fetch(lugar.geojson).then((r) => r.json());
  const limitesZona = limites(zona);
  const reducido = matchMedia("(prefers-reduced-motion: reduce)").matches;

  const mapa = new gl.Map({
    container: contenedor,
    style: cfg.estilo,
    bounds: ESPANA,
    fitBoundsOptions: { padding: 40 },
    attributionControl: true,
    maxPitch: 80,
  });
  mapa.addControl(new gl.NavigationControl({ visualizePitch: true }), "top-right");
  await new Promise((ok) => mapa.on("load", ok));

  // Primera capa de texto del estilo: las capas propias van debajo para no tapar nombres.
  const primeraEtiqueta = mapa.getStyle().layers.find((c) => c.type === "symbol")?.id;

  mapa.addSource("zona", { type: "geojson", data: zona });
  mapa.addLayer({ id: "zona-region", type: "fill", source: "zona",
    paint: { "fill-color": VERDE, "fill-opacity": 0.26, "fill-outline-color": "rgba(0,0,0,0)" } }, primeraEtiqueta);
  mapa.addLayer({ id: "zona-objetivo", type: "fill", source: "zona", filter: ["==", ["get", "objetivo"], true],
    paint: { "fill-color": VERDE, "fill-opacity": 0.6 } }, primeraEtiqueta);
  mapa.addLayer({ id: "zona-borde", type: "line", source: "zona", filter: ["==", ["get", "objetivo"], true],
    paint: { "line-color": VERDE_OSCURO, "line-width": 2 } }, primeraEtiqueta);

  // Edificios en 3D: maqueta blanca que aparece al acercarse.
  const e = cfg.edificios;
  mapa.addLayer({
    id: "edificios-3d", type: "fill-extrusion", source: e.fuente, "source-layer": e.capa, minzoom: 13,
    paint: {
      "fill-extrusion-color": "#f3f4f2",
      "fill-extrusion-height": ["interpolate", ["linear"], ["zoom"], 13, 0, 14.5, e.altura],
      "fill-extrusion-base": e.base,
      "fill-extrusion-opacity": 0.92,
    },
  }, primeraEtiqueta);

  // Parcela propuesta para el CPD (volumen verde).
  mapa.addSource("parcela", { type: "geojson", data: parcela(lugar.parcela, 260, 150, 35) });
  mapa.addLayer({ id: "parcela-3d", type: "fill-extrusion", source: "parcela", minzoom: 12,
    paint: { "fill-extrusion-color": VERDE, "fill-extrusion-height": 26, "fill-extrusion-opacity": 0.9 } });

  // Capas de apoyo que enciende la columna de razones al hacer scroll.
  mapa.addSource("nudos", { type: "geojson", data: puntos(lugar.nudos) });
  mapa.addLayer({ id: "nudos", type: "circle", source: "nudos", layout: { visibility: "none" },
    paint: { "circle-radius": 7, "circle-color": "#ffffff", "circle-stroke-color": "#13202a", "circle-stroke-width": 2 } });
  mapa.addSource("cpd", { type: "geojson", data: puntos(lugar.cpd) });
  mapa.addLayer({ id: "cpd", type: "circle", source: "cpd", layout: { visibility: "none" },
    paint: { "circle-radius": 5, "circle-color": "#13202a", "circle-stroke-color": "#ffffff", "circle-stroke-width": 1.5 } });

  // ---------- Estado y transiciones ----------
  let vista = "2d";
  let volando = false;
  let espera = null;
  let giro = null;

  const encuadre2d = () => ({ bounds: limitesZona, padding: { top: 70, bottom: 70, left: 50, right: 50 } });

  function mostrarZona(modo) {
    mapa.setPaintProperty("zona-region", "fill-opacity", modo === "ccaa" ? 0.26 : 0);
    mapa.setPaintProperty("zona-objetivo", "fill-opacity", vista === "3d" ? 0.22 : 0.6);
  }

  function pararGiro() { if (giro) cancelAnimationFrame(giro); giro = null; }
  function girar() {
    if (reducido) return;
    const paso = () => { mapa.setBearing(mapa.getBearing() + 0.04); giro = requestAnimationFrame(paso); };
    giro = requestAnimationFrame(paso);
  }

  async function volar(opciones) {
    volando = true;
    mapa.flyTo({ ...opciones, duration: reducido ? 0 : opciones.duration, essential: true });
    await new Promise((ok) => mapa.once("moveend", ok));
    volando = false;
  }

  async function entrar3d() {
    if (vista === "3d" || volando) return;
    vista = "3d";
    alCambiarVista("3d");
    mapa.setPaintProperty("zona-region", "fill-opacity", 0);
    mapa.setPaintProperty("zona-objetivo", "fill-opacity", 0.22);
    await volar({ center: lugar.parcela, zoom: 15.4, pitch: 72, bearing: 32, duration: 3600, curve: 1.6 });
    if (vista === "3d") girar();
  }

  let modoZona = "ccaa";
  async function salir3d() {
    if (vista === "2d") return;
    pararGiro();
    vista = "2d";
    alCambiarVista("2d");
    mostrarZona(modoZona);
    const camara = mapa.cameraForBounds(limitesZona, { padding: 60 });
    await volar({ ...camara, pitch: 0, bearing: 0, duration: 2600 });
  }

  // Pasar el ratón por la zona verde inclina el mapa (con una pequeña espera).
  mapa.on("mousemove", (ev) => {
    if (vista === "3d" || volando) return;
    const capas = modoZona === "ccaa" ? ["zona-region", "zona-objetivo"] : ["zona-objetivo"];
    const encima = mapa.queryRenderedFeatures(ev.point, { layers: capas }).length > 0;
    mapa.getCanvas().style.cursor = encima ? "pointer" : "";
    if (encima && !espera) espera = setTimeout(() => { espera = null; entrar3d(); }, 550);
    if (!encima && espera) { clearTimeout(espera); espera = null; }
  });
  mapa.getContainer().addEventListener("mouseleave", () => {
    clearTimeout(espera); espera = null;
    if (vista === "3d") setTimeout(() => { if (!mapa.getContainer().matches(":hover")) salir3d(); }, 700);
  });
  for (const ev of ["mousedown", "wheel", "touchstart"]) mapa.on(ev, pararGiro);

  // Entrada: de España a la comunidad recomendada.
  await volar({ ...mapa.cameraForBounds(limitesZona, encuadre2d()), duration: 2800 });

  return {
    entrar3d, salir3d,
    get vista() { return vista; },
    zona(modo) { modoZona = modo; if (vista === "2d") mostrarZona(modo); },
    capa(nombre) {
      for (const id of ["nudos", "cpd"]) mapa.setLayoutProperty(id, "visibility", id === nombre ? "visible" : "none");
    },
    redimensionar: () => mapa.resize(),
  };
}
