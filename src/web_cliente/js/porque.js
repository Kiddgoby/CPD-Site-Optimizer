// Presenta la fila del contrato común y activa las capas de apoyo al navegar.
const numero = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 2 });
const escapar = (valor) => String(valor ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
export const mostrar = (valor, unidad = "") => {
  if (valor == null) return "Sin dato";
  if (typeof valor === "boolean") return valor ? "Sí" : "No";
  return escapar([typeof valor === "number" ? numero.format(valor) : valor, unidad].filter(Boolean).join(" "));
};

function indicadores(fila, campos) {
  return `<dl class="cifras">${campos.map(([campo, etiqueta, unidad]) =>
    `<div><dt>${escapar(etiqueta)}</dt><dd>${mostrar(fila[campo], unidad)}</dd></div>`).join("")}</dl>`;
}

const millones = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 1, minimumFractionDigits: 1 });
const miles = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 0 });
const euros = (valor) => Math.abs(valor) >= 1e6 ? `${millones.format(valor / 1e6)} M€` : `${miles.format(Math.round(valor / 1000))} k€`;
// Horquilla compacta: «34,0 – 44,2 M€» si comparten unidad, «415 k€ – 3,4 M€» si no.
export const rangoEuros = (rango) => {
  if (!rango) return "Sin dato";
  const [a, b] = [euros(rango.min), euros(rango.max)];
  const unidad = (t) => t.split(" ").at(-1);
  return unidad(a) === unidad(b) ? `${a.split(" ")[0]} – ${b}` : `${a} – ${b}`;
};

const PARTIDAS = { electricidad: "Electricidad", agua: "Agua", personal: "Personal", mantenimiento: "Mantenimiento" };

function costeOperativo(s) {
  const c = s.coste_operativo;
  if (!c) return "";
  const plantilla = c.plantilla.min === c.plantilla.max
    ? `${c.plantilla.min} personas` : `de ${c.plantilla.min} a ${c.plantilla.max} personas`;
  return `<section class="razon">
    <h3>Coste operativo anual</h3>
    <p class="horquilla">Entre <b>${escapar(rangoEuros(c.total))}</b> al año</p>
    <dl class="cifras">${Object.entries(PARTIDAS).map(([clave, etiqueta]) =>
      `<div><dt>${etiqueta}</dt><dd>${escapar(rangoEuros(c.partidas[clave]))}</dd></div>`).join("")}</dl>
    <p>Plantilla estimada: ${escapar(plantilla)}. El máximo incluye un margen de seguridad del
    ${mostrar(c.margen * 100, "%")}: es una horquilla orientativa, no un presupuesto cerrado.</p>
  </section>`;
}

const anios = (v) => v == null ? "no se recupera" : `${numero.format(Math.round(v * 10) / 10)} años`;
const tasa = (v) => v == null ? "sin TIR" : `${numero.format(v)} %`;

function retornoInversion(s) {
  const r = s.retorno;
  if (!r) return "";
  const [p, o] = [r.pesimista, r.optimista];
  const tramo = (a, b, f) => `${f(a)} · ${f(b)}`;
  return `<section class="razon">
    <h3>Retorno de la inversión</h3>
    <p class="horquilla">Flujo de caja anual <b>${escapar(rangoEuros({ min: p.flujo_anual, max: o.flujo_anual }))}</b></p>
    <dl class="cifras">
      <div><dt>Inversión (obra y suelo)</dt><dd>${escapar(euros(r.inversion))}</dd></div>
      <div><dt>VAN (pesimista · optimista)</dt><dd>${escapar(tramo(p.van, o.van, euros))}</dd></div>
      <div><dt>TIR (pesimista · optimista)</dt><dd>${escapar(tramo(p.tir, o.tir, tasa))}</dd></div>
      <div><dt>Recuperación (pesimista · optimista)</dt><dd>${escapar(tramo(p.recuperacion_anios, o.recuperacion_anios, anios))}</dd></div>
    </dl>
    <p>Pesimista: renta de ${mostrar(r.precio_kw_mes.min, "€/kW·mes")} con un ${mostrar(r.ocupacion_pct.min, "%")} vendido,
    coste operativo máximo, ${mostrar(r.vida_util.min, "años")} y descuento del ${mostrar(r.descuento_pct.max, "%")}.
    Optimista: ${mostrar(r.precio_kw_mes.max, "€/kW·mes")}, ${mostrar(r.ocupacion_pct.max, "%")}, coste mínimo,
    ${mostrar(r.vida_util.max, "años")} y ${mostrar(r.descuento_pct.min, "%")}. Orientativo para comparar municipios.</p>
  </section>`;
}

const porcentaje = (v) => v == null ? "Sin dato" : `${numero.format(v < 10 ? Math.round(v * 10) / 10 : Math.round(v))} %`;

function impactoLocal(s) {
  const i = s.impacto_local;
  if (!i) return "";
  const { electricidad: e, agua: a } = i;
  const nivel = (n) => n ? ` · impacto ${escapar(n)}` : "";
  return `<section class="razon">
    <h3>Impacto en el municipio</h3>
    <dl class="cifras">
      <div><dt>Electricidad del municipio</dt><dd>${porcentaje(e.pct_municipio)}${nivel(e.nivel)}</dd></div>
      <div><dt>Electricidad de la comunidad</dt><dd>${porcentaje(e.pct_ccaa)}</dd></div>
      <div><dt>Agua doméstica del municipio</dt><dd>${porcentaje(a.pct_municipio)}${nivel(a.nivel)}</dd></div>
    </dl>
    <p>Consumo del CPD frente al de la zona. Electricidad: demanda de la comunidad en ${mostrar(e.anio)} (REE),
    repartida por población para el municipio. Agua: ${mostrar(a.litros_hab_dia, "litros por habitante y día")}
    (${escapar(a.fuente_litros)}). Bajo: menos del 1 %; moderado: hasta el 10 %; alto: hasta el 50 %; muy alto: más.</p>
  </section>`;
}

function normativa(s) {
  const avisos = s.avisos_regulatorios ?? [];
  const ccaa = s.regulacion_ccaa ?? {};
  const enlace = (texto, url) => `<a href="${escapar(url)}" target="_blank" rel="noopener">${escapar(texto)}</a>`;
  const notas = [
    ccaa.via_rapida && `Vía rápida autonómica: ${enlace(ccaa.via_rapida.instrumento, ccaa.via_rapida.fuente)}.`,
    ccaa.sequia && `Agua: ${enlace(ccaa.sequia.medida, ccaa.sequia.fuente)}.`,
  ].filter(Boolean);
  if (!avisos.length && !notas.length) return "";
  return `<section class="razon">
    <h3>Normativa</h3>
    ${notas.map((n) => `<p>${n}</p>`).join("")}
    ${avisos.length ? `<ul class="avisos">${avisos.map((a) => `<li>${escapar(a)}</li>`).join("")}</ul>
    <p>Son avisos, no filtros: el ámbito exacto del real decreto está pendiente de confirmar.</p>` : ""}
  </section>`;
}

const ORIGEN_POTENCIA = { racks: "racks × kW por rack", servidores: "servidores × W por servidor", formulario: "formulario" };

function entradasAvanzadas(s) {
  const { tier: t, potencia_it: p, autoconsumo: a, latencia: l } = s;
  if (!t) return "";
  const ms = (v) => `${numero.format(Math.round(v * 10) / 10)} ms`;
  const LAT = { excluye: "supera el máximo incluso en el caso optimista", aviso: "puede superar el máximo",
    cumple: "cumple el máximo" };
  return `<section class="razon">
    <h3>Diseño del CPD</h3>
    <dl class="cifras">
      <div><dt>Nivel Tier</dt><dd>${mostrar(t.nivel)} · ${t.disponibilidad_pct.toLocaleString("es-ES", { minimumFractionDigits: 3 })} %</dd></div>
      <div><dt>Potencia IT</dt><dd>${mostrar(p.mw, "MW")}</dd></div>
      <div><dt>Generación propia</dt><dd>${!a.max ? "Ninguna" : Math.round(a.min) === Math.round(a.max) ? mostrar(Math.round(a.max), "MWh/año")
        : `${mostrar(Math.round(a.min))} – ${mostrar(Math.round(a.max), "MWh/año")}`}</dd></div>
      <div><dt>Latencia al punto neutro</dt><dd>${l ? `${ms(l.min)} – ${ms(l.max)}` : "Sin dato"}</dd></div>
    </dl>
    <p>Potencia IT según ${escapar(ORIGEN_POTENCIA[p.origen])}. Redundancia ${escapar(t.redundancia)}; la inversión
    de construcción se multiplica por ${mostrar(t.capex)} frente al Tier III.
    ${a.max ? `Fotovoltaica con ${mostrar(a.solar.valor, "kWh/kWp")} al año (${escapar(a.solar.ciudad ?? "media nacional")}, ${escapar(a.solar.fuente)}); se compra a la red ${mostrar(Math.round(s.energia_red_mwh), "MWh")} al año.` : ""}
    ${l?.estado ? `Latencia: ${LAT[l.estado]} de ${ms(l.maximo)}.` : ""}</p>
  </section>`;
}

function simulacion(fila) {
  const s = fila.simulacion;
  const campos = [
    ["potencia_mw", "Potencia eléctrica máxima", "MW"],
    ["margen_mw", "Margen eléctrico histórico", "MW"],
    ["energia_mwh", "Energía anual", "MWh"],
    ["agua_m3", "Agua anual", "m³"],
    ["co2_t", "Emisiones anuales", "t CO₂"],
    ["capex_millones", "Construcción y suelo estimados", "M€"],
    ["presupuesto_millones", "Presupuesto del proyecto", "M€"],
  ];
  const fuente = (factor, unidad) => factor
    ? `${mostrar(factor.valor, unidad)} · ${escapar(factor.origen)}${factor.periodo ? ` · ${escapar(factor.periodo)}` : ""}`
    : "Sin dato";
  return `<section class="razon">
    <h3>Simulación anual</h3>${indicadores(s, campos)}
    <p>Precio: ${fuente(s.precio, "€/MWh")}</p>
    <p>Factor de emisión: ${fuente(s.factor, "kg CO₂/MWh")}</p>
    <p>WUE supuesto: ${mostrar(s.wue, "L/kWh IT")}. Construcción: ${mostrar(s.capex_por_mw, "M€/MW IT")} y
    ${mostrar(s.superficie_por_mw, "m²/MW IT")} de suelo.</p>
  </section>`;
}

export function pintarPorque(contenedor, datos, fila, { alSeleccionar, alActivarCapa }) {
  const demanda = datos.previsiones.demanda_electrica;
  contenedor.innerHTML = `
    <header class="porque__cabeza">
      <div class="campo"><label for="municipio-resultado">Municipio</label>
      <select id="municipio-resultado">${datos.municipios.map((m) =>
        `<option value="${escapar(m.ine)}"${m.ine === fila.ine ? " selected" : ""}>${m.puesto ?? "–"}. ${escapar(m.municipio)} · ${escapar(m.provincia)} (${escapar(m.ine)})</option>`).join("")}</select></div>
      <h2 class="porque__lugar">${escapar(fila.municipio)}</h2>
      <p class="porque__region">${escapar(fila.ccaa)} · INE ${escapar(fila.ine)}</p>
      <div class="indice"><span class="indice__valor">${mostrar(fila.indice)}</span>
      <p class="indice__texto">Índice ponderado sobre 100<br><b>${fila.puesto == null ? "Sin puesto en el escenario" : `Puesto ${mostrar(fila.puesto)} en el escenario`}</b></p></div>
      <p>${escapar(fila.estado)} · Cobertura ${mostrar(fila.cobertura * 100, "%")}</p>
      <p>Ranking de referencia: ${mostrar(fila.puesto_base)} · Índice ${mostrar(fila.indice_base, "/ 100")}</p>
    </header>
    ${simulacion(fila)}
    ${entradasAvanzadas(fila.simulacion)}
    ${costeOperativo(fila.simulacion)}
    ${retornoInversion(fila.simulacion)}
    ${impactoLocal(fila.simulacion)}
    ${normativa(fila.simulacion)}
    ${Object.entries(datos.criterios).map(([clave, [titulo, campos]]) => `
      <section class="razon" data-capa="${clave === "energia" ? "nudos" : ""}">
        <h3>${escapar(titulo)}<small>${fila.puntuaciones[clave] == null ? "" : mostrar(fila.puntuaciones[clave], "/ 100")}</small></h3>
        <p>Peso previsto: ${mostrar(datos.pesos[clave] * 100, "%")} · Aporta: ${mostrar(fila.contribuciones[clave], "puntos")}</p>
        ${indicadores(fila.razones[clave], campos)}
      </section>`).join("")}
    <section class="razon" data-capa="cpd"><h3>Entorno municipal</h3>
      ${indicadores(fila.razones.contexto, datos.contexto)}
    </section>
    ${demanda?.serie.length ? `<section class="razon"><h3>Demanda eléctrica prevista</h3>
      <p>${escapar(demanda.ambito)} · ${escapar(demanda.unidad)} · ${escapar(demanda.serie[0].mes.slice(0, 7))}
      a ${escapar(demanda.serie.at(-1).mes.slice(0, 7))}</p>
      <p>Primer mes: ${mostrar(demanda.serie[0].demanda_prevista_gwh, demanda.unidad)}</p></section>` : ""}
    <p class="porque__fin">Fuente territorial: capa Gold. Ranking: ${escapar(datos.origen)}.</p>`;
  contenedor.querySelector("#municipio-resultado").addEventListener("change", (ev) => alSeleccionar(ev.target.value));
  const secciones = [...contenedor.querySelectorAll(".razon[data-capa]")];
  const alScroll = () => {
    const linea = contenedor.getBoundingClientRect().top + contenedor.clientHeight * 0.45;
    const activa = secciones.find((s) => {
      const caja = s.getBoundingClientRect();
      return caja.top <= linea && caja.bottom > linea;
    });
    alActivarCapa(activa?.dataset.capa || null);
  };
  contenedor.scrollTop = 0;
  contenedor.addEventListener("scroll", alScroll, { passive: true });
  return () => contenedor.removeEventListener("scroll", alScroll);
}
