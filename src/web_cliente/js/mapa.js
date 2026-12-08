import { LOCALE } from "./idioma.js";
const MAPBOX = { version: "3.9.0", estilo: "mapbox://styles/mapbox/light-v11", oscuro: "mapbox://styles/mapbox/dark-v11",
  edificios: { fuente: "composite", capa: "building", altura: ["get", "height"], base: ["get", "min_height"] } };
const MAPLIBRE = { version: "5.6.0", estilo: "https://tiles.openfreemap.org/styles/positron",
  oscuro: "https://tiles.openfreemap.org/styles/dark",
  edificios: { fuente: "openmaptiles", capa: "building",
    altura: ["coalesce", ["get", "render_height"], 8], base: ["coalesce", ["get", "render_min_height"], 0] } };

const VERDE = "#1f8f55";
const oscuro = () => document.documentElement.dataset.tema === "oscuro";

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

function puntos(lista, tipo) {
  return { type: "FeatureCollection", features: lista.map((p) => ({
    type: "Feature",
    properties: { texto: tipo === "nudos"
      ? `${p.nudo} · ${p.mw_libres == null ? "Capacidad sin dato" : `${p.mw_libres.toLocaleString(LOCALE)} MW libres`}`
      : `${p.nombre}${p.estado ? ` · ${p.estado}` : ""}` },
    geometry: { type: "Point", coordinates: [p.lon, p.lat] },
  })) };
}

export async function crearMapa({ contenedor, token, alCambiarVista }) {
  const { gl, cfg } = await cargarLibreria(token);
  const reducido = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const estilo = () => (oscuro() ? cfg.oscuro : cfg.estilo);
  const mapa = new gl.Map({ container: contenedor, style: estilo(), center: [-3.7, 40.4], zoom: 5 });
  mapa.addControl(new gl.NavigationControl({ visualizePitch: true }), "top-right");
  try {
    await new Promise((ok, mal) => {
      const limite = setTimeout(() => mal(new Error("Tiempo de espera del mapa agotado")), 15000);
      mapa.once("load", () => { clearTimeout(limite); ok(); });
    });
  } catch (error) {
    mapa.remove();
    throw error;
  }
  const marcador = new gl.Marker({ color: VERDE });
  const ficha = new gl.Popup();
  const datos = { nudos: puntos([], ""), cpd: puntos([], "") };
  let visible = null;
  // Capas propias; se vuelven a poner al cambiar de estilo (modo claro u oscuro).
  function anadirCapas() {
    const colores = { nudos: oscuro() ? "#13202a" : "#fff", cpd: oscuro() ? "#e8eef1" : "#13202a" };
    for (const id of ["nudos", "cpd"]) {
      if (mapa.getSource(id)) continue;
      mapa.addSource(id, { type: "geojson", data: datos[id] });
      mapa.addLayer({ id, type: "circle", source: id, layout: { visibility: id === visible ? "visible" : "none" },
        paint: { "circle-radius": 6, "circle-color": colores[id], "circle-stroke-color": VERDE, "circle-stroke-width": 2 } });
    }
    const e = cfg.edificios;
    if (mapa.getSource(e.fuente) && !mapa.getLayer("edificios-3d")) {
      const etiqueta = mapa.getStyle().layers.find((capa) => capa.type === "symbol")?.id;
      mapa.addLayer({ id: "edificios-3d", type: "fill-extrusion", source: e.fuente, "source-layer": e.capa,
        minzoom: 13, paint: { "fill-extrusion-color": oscuro() ? "#2b3740" : "#f3f4f2", "fill-extrusion-height": e.altura,
          "fill-extrusion-base": e.base, "fill-extrusion-opacity": 0.9 } }, etiqueta);
    }
  }
  anadirCapas();
  for (const id of ["nudos", "cpd"]) {
    mapa.on("click", id, (ev) => {
      const punto = ev.features[0];
      ficha.setLngLat(punto.geometry.coordinates).setText(punto.properties.texto).addTo(mapa);
    });
  }
  new MutationObserver(() => {
    mapa.setStyle(estilo());
    mapa.once("style.load", anadirCapas);
  }).observe(document.documentElement, { attributes: true, attributeFilter: ["data-tema"] });
  let centro;
  let inclinada = false;
  function centrar(zoom, pitch, bearing) {
    if (!centro) return;
    mapa.easeTo({ center: centro, zoom, pitch, bearing, duration: reducido ? 0 : 650 });
  }
  return {
    mostrar(fila, nudos, cpd) {
      ficha.remove();
      datos.nudos = puntos(nudos, "nudos");
      datos.cpd = puntos(cpd, "cpd");
      mapa.getSource("nudos")?.setData(datos.nudos);
      mapa.getSource("cpd")?.setData(datos.cpd);
      inclinada = false;
      alCambiarVista(false);
      if (fila.lon == null || fila.lat == null) {
        centro = null;
        marcador.remove();
        mapa.jumpTo({ center: [-3.7, 40.4], zoom: 5, pitch: 0, bearing: 0 });
        return;
      }
      centro = [fila.lon, fila.lat];
      marcador.setLngLat(centro).addTo(mapa);
      mapa.resize();
      centrar(8, 0, 0);
    },
    alternarVista() {
      if (!centro) return;
      inclinada = !inclinada;
      alCambiarVista(inclinada);
      if (inclinada) centrar(15.4, 66, 30);
      else centrar(8, 0, 0);
    },
    get inclinada() { return inclinada; },
    capa(nombre) {
      visible = nombre;
      for (const id of ["nudos", "cpd"]) {
        if (mapa.getLayer(id)) mapa.setLayoutProperty(id, "visibility", id === nombre ? "visible" : "none");
      }
    },
    redimensionar: () => mapa.resize(),
  };
}
