import { LOCALE } from "./idioma.js";
// Gráficos SVG de la columna de resultados, sin librerías.
// Regla de color (decidida por el usuario): verde = el centro de datos;
// rojo = todo lo demás (municipio, comunidad, España). Pareja validada para
// daltonismo con el validador de la skill dataviz (ΔE 9,6 deután) y siempre
// con etiquetas de texto: el color nunca va solo.
const CPD = "var(--cpd)";
const OTRO = "var(--otro)";
const W = 400; // ancho del dibujo: el SVG se escala a la columna

const num = (max = 1) => new Intl.NumberFormat(LOCALE, { maximumFractionDigits: max });
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

// «1,2 M€», «345 k€» o «820 €».
export function euros(v) {
  const a = Math.abs(v);
  if (a >= 1e6) return `${num(1).format(v / 1e6)} M€`;
  if (a >= 1e3) return `${num(0).format(v / 1e3)} k€`;
  return `${num(0).format(v)} €`;
}

// Escala con un máximo redondo y 3-5 marcas.
function escala(max, min = 0) {
  const rango = max - min || Math.abs(max) || 1;
  const bruto = rango / 4;
  const pot = 10 ** Math.floor(Math.log10(bruto));
  const paso = [1, 2, 2.5, 5, 10].map((m) => m * pot).find((p) => rango / p <= 5);
  const bajo = Math.floor(min / paso) * paso;
  const alto = Math.ceil(max / paso) * paso;
  const marcas = [];
  for (let v = bajo; v <= alto + paso / 2; v += paso) marcas.push(+v.toFixed(10));
  return { bajo, alto, marcas };
}

const svg = (alto, etiqueta, cuerpo) =>
  `<svg class="grafico" viewBox="0 0 ${W} ${alto}" role="img" aria-label="${esc(etiqueta)}">${cuerpo}</svg>`;

export function leyenda(items) {
  return `<ul class="leyenda">${items.map(([color, texto, discontinua]) =>
    `<li><i style="--c:${color === "cpd" ? CPD : OTRO}"${discontinua ? ' class="discontinua"' : ""}></i>${esc(texto)}</li>`).join("")}</ul>`;
}

const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

// Línea de la factura mensual del centro con su banda p10-p90.
export function facturaMensual(puntos) {
  const n = puntos.length;
  const [l, r, t, b, H] = [52, 14, 14, 26, 210];
  const { alto, marcas } = escala(Math.max(...puntos.map((p) => p.p90 ?? p.valor)));
  const x = (i) => l + (i * (W - l - r)) / (n - 1);
  const y = (v) => t + (1 - v / alto) * (H - t - b);
  const linea = (clave) => puntos.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(p[clave]).toFixed(1)}`).join(" ");
  const banda = puntos.every((p) => p.p10 != null && p.p90 != null)
    ? `<path d="${linea("p90")} ${puntos.map((p, i) => `L${x(n - 1 - i).toFixed(1)} ${y(puntos[n - 1 - i].p10).toFixed(1)}`).join(" ")} Z" fill="${CPD}" opacity=".12"/>` : "";
  const ejes = marcas.map((v) => `<line class="rejilla" x1="${l}" x2="${W - r}" y1="${y(v)}" y2="${y(v)}"/>
    <text class="eje" x="${l - 6}" y="${y(v) + 4}" text-anchor="end">${esc(euros(v))}</text>`).join("");
  const etiquetas = puntos.map((p, i) => i % 2 ? "" :
    `<text class="eje" x="${x(i)}" y="${H - 8}" text-anchor="middle">${MESES[+p.mes.slice(5, 7) - 1]}</text>`).join("");
  const ancho = (W - l - r) / (n - 1);
  const zonas = puntos.map((p, i) => `<rect x="${x(i) - ancho / 2}" y="${t}" width="${ancho}" height="${H - t - b}" fill="transparent">
    <title>${esc(`${MESES[+p.mes.slice(5, 7) - 1]} ${p.mes.slice(0, 4)}: ${euros(p.valor)}`
      + (p.p10 != null ? ` (entre ${euros(p.p10)} y ${euros(p.p90)})` : ""))}</title></rect>`).join("");
  const ultimo = puntos[n - 1];
  return svg(H, "Factura mensual de electricidad del centro", `${ejes}${etiquetas}${banda}
    <path d="${linea("valor")}" fill="none" stroke="${CPD}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    <circle cx="${x(n - 1)}" cy="${y(ultimo.valor)}" r="4" fill="${CPD}" stroke="var(--panel)" stroke-width="2"/>${zonas}`);
}

// Barras de horquilla mínimo-máximo, una por partida.
export function horquillas(items) {
  const fila = 40;
  const H = items.length * fila + 6;
  const ancho = W - 118;
  const { alto } = escala(Math.max(...items.map((i) => i.max)));
  const x = (v) => (v / alto) * ancho;
  return svg(H, "Horquilla de cada gasto anual", items.map((it, k) => {
    const y0 = k * fila;
    const a = x(it.min), b = Math.max(x(it.max), a + 4);
    return `<g><title>${esc(`${it.nombre}: entre ${euros(it.min)} y ${euros(it.max)} al año`)}</title>
      <text class="rotulo" x="0" y="${y0 + 13}">${esc(it.nombre)}</text>
      <rect x="0" y="${y0 + 20}" width="${ancho}" height="12" rx="2" class="pista"/>
      <rect x="${a}" y="${y0 + 20}" width="${b - a}" height="12" rx="4" fill="${CPD}"/>
      <text class="valor" x="${ancho + 8}" y="${y0 + 30}">${esc(`${euros(it.min)} – ${euros(it.max)}`)}</text></g>`;
  }).join(""));
}

// Dinero acumulado año a año: empieza en −inversión y sube con la ganancia anual.
export function cajaAcumulada(inversion, casos) {
  const [l, r, t, b, H] = [58, 78, 14, 28, 230];
  const anios = Math.max(...casos.map((c) => c.vida));
  const finales = casos.map((c) => -inversion + c.flujo * c.vida);
  const { bajo, alto, marcas } = escala(Math.max(0, ...finales), Math.min(-inversion, ...finales));
  const x = (a) => l + (a / anios) * (W - l - r);
  const y = (v) => t + (1 - (v - bajo) / (alto - bajo)) * (H - t - b);
  const ejes = marcas.map((v) => `<line class="${v === 0 ? "cero" : "rejilla"}" x1="${l}" x2="${W - r}" y1="${y(v)}" y2="${y(v)}"/>
    <text class="eje" x="${l - 6}" y="${y(v) + 4}" text-anchor="end">${esc(euros(v))}</text>`).join("");
  const anos = Array.from({ length: anios + 1 }, (_, a) => a).filter((a) => a % 5 === 0 || a === anios)
    .map((a) => `<text class="eje" x="${x(a)}" y="${H - 10}" text-anchor="middle">${a === anios ? `${a} años` : a}</text>`).join("");
  const lineas = casos.map((c) => {
    const fin = -inversion + c.flujo * c.vida;
    const cruce = c.flujo > 0 && inversion / c.flujo <= c.vida ? inversion / c.flujo : null;
    return `<g><title>${esc(`${c.nombre}: ${cruce == null ? "no se recupera" : `se recupera en ${num(1).format(cruce)} años`}; al final ${euros(fin)}`)}</title>
      <path d="M${x(0)} ${y(-inversion)} L${x(c.vida)} ${y(fin)}" stroke="${CPD}" stroke-width="2" fill="none"
        stroke-linecap="round"${c.discontinua ? ' stroke-dasharray="6 4"' : ""}/>
      <circle cx="${x(c.vida)}" cy="${y(fin)}" r="4" fill="${CPD}" stroke="var(--panel)" stroke-width="2"/>
      <text class="valor" x="${x(c.vida) + 8}" y="${y(fin) + 4}">${esc(c.nombre)}</text>
      ${cruce == null ? "" : `<circle cx="${x(cruce)}" cy="${y(0)}" r="5" fill="var(--panel)" stroke="${CPD}" stroke-width="2"/>`}</g>`;
  }).join("");
  return svg(H, "Dinero acumulado año a año en el caso malo y en el bueno", `${ejes}${anos}${lineas}`);
}

// Barras horizontales con su valor: verde lo del centro, rojo lo demás.
export function comparacion(filas, unidad) {
  const fila = 36;
  const H = filas.length * fila + 2;
  const ancho = W - 120;
  const max = Math.max(...filas.map((f) => f.valor ?? 0)) || 1;
  const texto = (v) => v == null ? "Sin dato" : `${num(Math.abs(v) < 10 ? 2 : 0).format(v)} ${unidad}`.trim();
  return svg(H, filas.map((f) => `${f.nombre}: ${texto(f.valor)}`).join("; "),
    filas.map((f, k) => {
      const y0 = k * fila;
      const largo = f.valor == null || f.valor <= 0 ? 0 : Math.max((f.valor / max) * ancho, 3);
      return `<g><title>${esc(`${f.nombre}: ${texto(f.valor)}`)}</title>
        <text class="rotulo" x="0" y="${y0 + 12}">${esc(f.nombre)}</text>
        <rect x="0" y="${y0 + 18}" width="${largo}" height="14" rx="4" fill="${f.cpd ? CPD : OTRO}"/>
        <text class="valor" x="${largo + 8}" y="${y0 + 30}">${esc(texto(f.valor))}</text></g>`;
    }).join(""));
}
