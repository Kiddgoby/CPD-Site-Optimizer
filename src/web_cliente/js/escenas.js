// Imágenes de CPD que se alternan en la portada.
// Son dibujos técnicos generados con SVG (sin fotos con licencia). Si config.fotosCPD
// trae fotos propias, se usan esas en su lugar.

const NS = "http://www.w3.org/2000/svg";
const DURACION_MS = 7000;

// ---------- Utilidades de dibujo ----------
const pts = (lista) => lista.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
const poli = (lista, clase) => `<polygon class="${clase}" points="${pts(lista)}"/>`;
const linea = (lista, clase = "trazo") => `<polyline class="${clase}" points="${pts(lista)}"/>`;

// Proyección isométrica: x hacia la derecha-abajo, y hacia la izquierda-abajo, z arriba.
function isometrica(origenX, origenY, escala) {
  const c = Math.cos(Math.PI / 6), s = Math.sin(Math.PI / 6);
  return (x, y, z = 0) => [origenX + (x - y) * c * escala, origenY + (x + y) * s * escala - z * escala];
}

// Caja con sus tres caras visibles.
function caja(p, x, y, z, w, d, h, superior = "cara-a") {
  const arriba = [p(x, y, z + h), p(x + w, y, z + h), p(x + w, y + d, z + h), p(x, y + d, z + h)];
  const derecha = [p(x + w, y, z), p(x + w, y + d, z), p(x + w, y + d, z + h), p(x + w, y, z + h)];
  const frente = [p(x, y + d, z), p(x + w, y + d, z), p(x + w, y + d, z + h), p(x, y + d, z + h)];
  return poli(derecha, "cara-b trazo") + poli(frente, "cara-c trazo") + poli(arriba, `${superior} trazo`);
}

function ordenar(cajas) {
  return cajas.sort((a, b) => (a.x + a.y + a.z * 0.01) - (b.x + b.y + b.z * 0.01));
}

// ---------- Escena 1: campus de hiperescala ----------
function campus() {
  const p = isometrica(560, 250, 7.2);
  let svg = "";
  // Parcela y vallado
  svg += poli([p(-6, -6), p(78, -6), p(78, 58), p(-6, 58)], "cara-verde trazo-fino");
  svg += linea([p(-6, -6), p(78, -6), p(78, 58), p(-6, 58), p(-6, -6)], "cota");
  // Cota de la parcela
  svg += linea([p(-6, 63), p(78, 63)], "trazo-fino");
  svg += linea([p(-6, 61), p(-6, 65)], "trazo-fino") + linea([p(78, 61), p(78, 65)], "trazo-fino");
  const cotaTexto = p(36, 63);
  svg += `<text x="${cotaTexto[0] + 8}" y="${cotaTexto[1] + 18}" font-size="13" fill="var(--cota)" font-family="Archivo">420 m</text>`;

  const cajas = [];
  // Dos salas de datos
  cajas.push({ x: 0, y: 0, z: 0, w: 46, d: 18, h: 9 });
  cajas.push({ x: 0, y: 26, z: 0, w: 46, d: 18, h: 9 });
  // Enfriadoras en cubierta
  for (const fila of [0, 26]) {
    for (let i = 0; i < 7; i++) {
      for (let j = 0; j < 2; j++) {
        cajas.push({ x: 3 + i * 6, y: fila + 4 + j * 6, z: 9, w: 4, d: 4, h: 1.6 });
      }
    }
  }
  // Generadores de respaldo
  for (let i = 0; i < 6; i++) cajas.push({ x: 54, y: 2 + i * 7, z: 0, w: 8, d: 4.5, h: 3.2 });
  // Subestación
  cajas.push({ x: 66, y: 36, z: 0, w: 9, d: 7, h: 5 });
  cajas.push({ x: 66, y: 46, z: 0, w: 9, d: 7, h: 5 });
  // Edificio de oficinas
  cajas.push({ x: 54, y: 46, z: 0, w: 9, d: 9, h: 6 });

  for (const c of ordenar(cajas)) svg += caja(p, c.x, c.y, c.z, c.w, c.d, c.h);

  // Línea de alta tensión que llega a la subestación
  const torre = (x, y) => {
    const base = p(x, y, 0), cima = p(x, y, 16);
    return linea([[base[0] - 6, base[1]], cima, [base[0] + 6, base[1]]]) +
      linea([[cima[0] - 9, cima[1] + 4], [cima[0] + 9, cima[1] + 4]]);
  };
  svg += torre(92, 40) + torre(110, 20);
  const a = p(110, 20, 15.5), b = p(92, 40, 15.5), c = p(70, 40, 5);
  svg += `<path class="trazo-fino" d="M${a} Q${(a[0] + b[0]) / 2},${(a[1] + b[1]) / 2 + 22} ${b}"/>`;
  svg += `<path class="trazo-fino" d="M${b} Q${(b[0] + c[0]) / 2},${(b[1] + c[1]) / 2 + 20} ${c}"/>`;
  return svg;
}

// ---------- Escena 2: sala de servidores ----------
function sala() {
  const fx = 500, fy = 330, f = 260;
  const proy = (x, y, z) => [fx + (x * f) / z, fy + (y * f) / z];
  let svg = "";
  // Suelo técnico
  for (let z = 2.2; z < 16; z += 0.9) svg += linea([proy(-4, 2, z), proy(4, 2, z)], "trazo-fino");
  for (const x of [-4, -2.6, -1.2, 0, 1.2, 2.6, 4]) svg += linea([proy(x, 2, 2.2), proy(x, 2, 16)], "trazo-fino");
  // Bandejas de cable en el techo
  for (const x of [-1.6, 1.6]) {
    svg += linea([proy(x - 0.4, -2.3, 2.2), proy(x - 0.4, -2.3, 16)], "trazo-fino");
    svg += linea([proy(x + 0.4, -2.3, 2.2), proy(x + 0.4, -2.3, 16)], "trazo-fino");
  }
  // Racks de fondo hacia delante
  const prof = [];
  for (let z = 15; z >= 2.4; z -= 1) prof.push(z);
  let leds = "";
  for (const z of prof) {
    for (const lado of [-1, 1]) {
      const x = lado * 1.2, z2 = z + 0.85;
      const cara = [proy(x, 2, z), proy(x, 2, z2), proy(x, -1.6, z2), proy(x, -1.6, z)];
      svg += poli(cara, lado < 0 ? "cara-b trazo" : "cara-a trazo");
      // Tapa superior del rack
      const tapa = [proy(x, -1.6, z), proy(x, -1.6, z2), proy(x + lado * 0.9, -1.6, z2), proy(x + lado * 0.9, -1.6, z)];
      svg += poli(tapa, "cara-c trazo-fino");
      // Ranuras y luces de estado
      for (let k = 0; k < 9; k++) {
        const y = -1.3 + k * 0.36;
        const izq = proy(x, y, z + 0.08), der = proy(x, y, z2 - 0.08);
        svg += linea([izq, der], "trazo-fino");
        if ((k + Math.round(z)) % 3 !== 0 && z < 11) {
          const led = proy(x, y + 0.12, z + 0.18);
          const r = Math.max(1.6, 14 / z);
          leds += `<rect class="led" x="${led[0].toFixed(1)}" y="${led[1].toFixed(1)}" width="${r.toFixed(1)}" height="${(r * 0.7).toFixed(1)}"/>`;
        }
      }
    }
  }
  svg += `<g>${leds}</g>`;
  return svg;
}

// ---------- Escena 3: conexión a la red ----------
function red() {
  const p = isometrica(470, 230, 6.5);
  let svg = "";
  svg += poli([p(-10, -10), p(60, -10), p(60, 40), p(-10, 40)], "cara-b trazo-fino");
  const cajas = [];
  // Transformadores de potencia
  for (let i = 0; i < 4; i++) cajas.push({ x: 2 + i * 12, y: 4, z: 0, w: 7, d: 6, h: 6 });
  // Aparamenta
  for (let i = 0; i < 4; i++) cajas.push({ x: 3 + i * 12, y: 16, z: 0, w: 5, d: 2, h: 9 });
  // Edificio de control con cubierta verde
  cajas.push({ x: 4, y: 26, z: 0, w: 40, d: 9, h: 5, verde: true });
  for (const c of ordenar(cajas)) svg += caja(p, c.x, c.y, c.z, c.w, c.d, c.h, c.verde ? "cara-verde" : "cara-a");

  // Pórticos y torres de 400 kV que se alejan
  const torre = (x, y, h) => {
    const b1 = p(x - 2, y, 0), b2 = p(x + 2, y, 0), c = p(x, y, h);
    const brazo1 = p(x - 6, y, h - 3), brazo2 = p(x + 6, y, h - 3);
    return linea([b1, c, b2]) + linea([brazo1, brazo2]) +
      linea([p(x - 1.2, y, h * 0.4), p(x + 1.2, y, h * 0.4)], "trazo-fino") +
      linea([p(x - 0.7, y, h * 0.7), p(x + 0.7, y, h * 0.7)], "trazo-fino");
  };
  const torres = [[24, -26, 22], [24, -58, 22], [24, -92, 22], [24, -128, 22]];
  for (const [x, y, h] of torres) svg += torre(x, y, h);
  for (const lado of [-6, 0, 6]) {
    for (let i = 0; i < torres.length - 1; i++) {
      const [x1, y1, h1] = torres[i], [x2, y2, h2] = torres[i + 1];
      const a = p(x1 + lado, y1, h1 - 3), b = p(x2 + lado, y2, h2 - 3);
      svg += `<path class="trazo-fino" d="M${a} Q${(a[0] + b[0]) / 2},${(a[1] + b[1]) / 2 + 16} ${b}"/>`;
    }
    const a = p(24 + lado, -26, 19), b = p(8 + (lado + 6) * 2, 6, 6);
    svg += `<path class="trazo-fino" d="M${a} Q${(a[0] + b[0]) / 2},${(a[1] + b[1]) / 2 + 14} ${b}"/>`;
  }
  return svg;
}

const ESCENAS = [
  { dibujo: campus, titulo: "Campus de hiperescala", texto: "Varias salas de datos, subestación propia y generadores de respaldo. Suelen superar los 50 MW." },
  { dibujo: sala, titulo: "Sala de servidores", texto: "Pasillos fríos y calientes alternos. Cada rack consume entre 5 y 40 kW." },
  { dibujo: red, titulo: "Conexión a la red eléctrica", texto: "La capacidad libre en los nudos de alta tensión decide cuántos MW se pueden instalar." },
];

export function iniciarEscenas({ lienzo, texto, pasos, fotos = [] }) {
  const lista = fotos.length
    ? fotos.map((f) => ({ ...f, html: `<img src="${f.src}" alt="">` }))
    : ESCENAS.map((e) => ({
        ...e,
        html: `<svg xmlns="${NS}" viewBox="0 0 1000 760" preserveAspectRatio="xMaxYMax meet">${e.dibujo()}</svg>`,
      }));

  lienzo.innerHTML = lista.map((e) => `<div class="escena">${e.html}</div>`).join("");
  pasos.innerHTML = lista
    .map((e, i) => `<button type="button" role="tab" aria-label="${e.titulo}" aria-selected="false" data-i="${i}"></button>`)
    .join("");

  const capas = [...lienzo.children];
  const botones = [...pasos.children];
  let actual = -1;
  let temporizador = null;

  function mostrar(i) {
    actual = (i + lista.length) % lista.length;
    capas.forEach((c, k) => c.classList.toggle("activa", k === actual));
    botones.forEach((b, k) => b.setAttribute("aria-selected", String(k === actual)));
    texto.innerHTML = `<strong>${lista[actual].titulo}</strong>${lista[actual].texto}`;
  }
  function programar() {
    clearInterval(temporizador);
    temporizador = setInterval(() => mostrar(actual + 1), DURACION_MS);
  }
  pasos.addEventListener("click", (ev) => {
    const b = ev.target.closest("button");
    if (!b) return;
    mostrar(Number(b.dataset.i));
    programar();
  });

  mostrar(0);
  programar();
  return { parar: () => clearInterval(temporizador) };
}
