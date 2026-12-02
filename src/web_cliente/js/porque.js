// Columna derecha: por qué esta ubicación. Se recorre con scroll y, al llegar a
// cada razón, anima sus barras y enciende la capa del mapa que la explica.
import { LUGAR, RAZONES, ALTERNATIVAS, SUPUESTOS } from "./ejemplo.js";

const fmt = (n, dec = 0) => n.toLocaleString("es-ES", { maximumFractionDigits: dec, minimumFractionDigits: dec });

function radar(pilares) {
  const cx = 165, cy = 135, r = 92, n = pilares.length;
  const punto = (i, f) => {
    const a = -Math.PI / 2 + (i * 2 * Math.PI) / n;
    return [cx + Math.cos(a) * r * f, cy + Math.sin(a) * r * f];
  };
  const anillo = (f) => pilares.map((_, i) => punto(i, f).join(",")).join(" ");
  let svg = "";
  for (const f of [0.25, 0.5, 0.75, 1]) svg += `<polygon points="${anillo(f)}" fill="none" stroke="#c6ced3" stroke-width=".8"/>`;
  pilares.forEach(([nombre], i) => {
    const [x, y] = punto(i, 1), [tx, ty] = punto(i, 1.2);
    svg += `<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="#c6ced3" stroke-width=".8"/>`;
    const ancla = Math.abs(tx - cx) < 8 ? "middle" : tx > cx ? "start" : "end";
    svg += `<text x="${tx}" y="${ty + 4}" text-anchor="${ancla}">${nombre}</text>`;
  });
  const forma = pilares.map(([, v], i) => punto(i, v).join(",")).join(" ");
  svg += `<polygon points="${forma}" fill="rgba(31,143,85,.22)" stroke="#1f8f55" stroke-width="2"/>`;
  return `<svg class="radar" viewBox="0 0 330 270" role="img" aria-label="Puntuación por criterio">${svg}</svg>`;
}

function barras(lista) {
  return `<ul class="barras">${lista.map((b) => `
    <li>
      <div class="barra__rotulo"><span>${b.rotulo}</span><b>${b.valor}</b></div>
      <div class="barra__pista" style="--v:${b.v}%;--m:${b.m}%">
        <div class="barra__valor"></div><div class="barra__media" title="Mediana de España"></div>
      </div>
    </li>`).join("")}</ul>
    <p class="barras__nota"><i></i>Mediana de los municipios de España</p>`;
}

function cifras(tipo, p) {
  if (tipo === "agua") {
    const m3 = p.mw * 1000 * SUPUESTOS.cargaMedia * 8760 * SUPUESTOS.wueLitrosKwh[p.refrigeracion] / 1000;
    return `<dl class="cifras">
      <div><dt>Agua al año con tu refrigeración</dt><dd>${fmt(m3 / 1000)} mil m³</dd></div>
      <div><dt>Equivale al consumo de</dt><dd>${fmt(m3 / 50)} personas</dd></div>
    </dl>`;
  }
  if (tipo === "coste") {
    const obra = p.mw * SUPUESTOS.costeMwMillones[p.tipo];
    const suelo = (p.mw * SUPUESTOS.m2PorMw * LUGAR.sueloEurM2) / 1e6;
    const total = obra + suelo;
    const energia = (p.mw * p.pue * 8760 * SUPUESTOS.cargaMedia * SUPUESTOS.precioEurMwh) / 1e6;
    const falta = total > p.presupuesto;
    return `<dl class="cifras">
      <div><dt>Construcción estimada</dt><dd>${fmt(obra)} M€</dd></div>
      <div><dt>Suelo (${fmt(p.mw * SUPUESTOS.m2PorMw / 10000, 1)} ha)</dt><dd>${fmt(suelo)} M€</dd></div>
      <div class="${falta ? "aviso" : ""}"><dt>${falta ? "Supera tu presupuesto en" : "Margen sobre tu presupuesto"}</dt><dd>${fmt(Math.abs(p.presupuesto - total))} M€</dd></div>
      <div><dt>Electricidad al año</dt><dd>${fmt(energia)} M€</dd></div>
    </dl>`;
  }
  return "";
}

export function pintarPorque(contenedor, proyecto, { alActivarCapa }) {
  const energiaOk = proyecto.mw <= LUGAR.mwLibres50km;
  contenedor.innerHTML = `
    <header class="porque__cabeza">
      <h2 class="porque__lugar">${LUGAR.municipio}</h2>
      <p class="porque__region">${LUGAR.region}</p>
      <div class="indice">
        <span class="indice__valor">${LUGAR.indice}</span>
        <p class="indice__texto">índice de viabilidad sobre 100<br><b>puesto ${LUGAR.puesto} de ${fmt(LUGAR.total)}</b> municipios</p>
      </div>
      ${radar(LUGAR.pilares)}
    </header>
    ${RAZONES.map((r) => `
      <section class="razon" data-id="${r.id}" data-capa="${r.capa ?? ""}">
        <h3>${r.titulo}<small>${r.nota}</small></h3>
        <p>${r.id === "energia" ? `${r.texto} ${energiaOk
          ? `Tus ${fmt(proyecto.mw)} MW caben en la capacidad disponible.`
          : `Tus ${fmt(proyecto.mw)} MW superan la capacidad libre: habría que pedir un nuevo acceso a la red.`}` : r.texto}</p>
        ${barras(r.barras)}
        ${r.cifras ? cifras(r.cifras, proyecto) : ""}
      </section>`).join("")}
    <section class="razon" data-id="alternativas" data-capa="">
      <h3>Otras opciones</h3>
      <p>Municipios con un índice parecido por si Barcelona no encaja.</p>
      <ol class="alternativas">${ALTERNATIVAS.map(([m, r, i]) => `<li><b>${m}</b><span>${i}</span><span style="grid-column:2">${r}</span></li>`).join("")}</ol>
    </section>
    <p class="porque__fin">Versión de prueba con cifras de ejemplo. Costes calculados con supuestos: ${SUPUESTOS.costeMwMillones[proyecto.tipo]} M€ por MW para ${proyecto.tipo}, ${fmt(SUPUESTOS.m2PorMw)} m² de suelo por MW, carga media del ${SUPUESTOS.cargaMedia * 100} % y ${SUPUESTOS.precioEurMwh} €/MWh.</p>
  `;

  // Al hacer scroll: anima las barras y enciende la capa del mapa de la razón visible.
  const secciones = [...contenedor.querySelectorAll(".razon")];
  const observador = new IntersectionObserver((entradas) => {
    for (const e of entradas) if (e.isIntersecting) e.target.classList.add("vista");
  }, { root: contenedor, threshold: 0.3 });
  secciones.forEach((s) => observador.observe(s));

  let pendiente = false;
  let capaActual;
  function marcarActiva() {
    pendiente = false;
    const raiz = contenedor.getBoundingClientRect();
    const linea = raiz.top + raiz.height * 0.45;
    const activa = contenedor.scrollTop < 40 ? null
      : secciones.find((s) => { const c = s.getBoundingClientRect(); return c.top < linea && c.bottom > linea; });
    secciones.forEach((s) => s.classList.toggle("activa", s === activa));
    const capa = activa?.dataset.capa || null;
    if (capa !== capaActual) { capaActual = capa; alActivarCapa(capa); }
  }
  const alScroll = () => { if (!pendiente) { pendiente = true; requestAnimationFrame(marcarActiva); } };
  contenedor.addEventListener("scroll", alScroll, { passive: true });
  return () => { observador.disconnect(); contenedor.removeEventListener("scroll", alScroll); };
}
