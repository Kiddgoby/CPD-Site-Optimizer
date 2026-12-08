// Presenta la fila del contrato común y activa las capas de apoyo al navegar.
const numero = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 2 });
const escapar = (valor) => String(valor ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
export const mostrar = (valor, unidad = "") => {
  if (valor == null) return "Sin dato";
  return escapar([typeof valor === "number" ? numero.format(valor) : valor, unidad].filter(Boolean).join(" "));
};

function indicadores(fila, campos) {
  return `<dl class="cifras">${campos.map(([campo, etiqueta, unidad]) =>
    `<div><dt>${escapar(etiqueta)}</dt><dd>${mostrar(fila[campo], unidad)}</dd></div>`).join("")}</dl>`;
}

function simulacion(fila) {
  const s = fila.simulacion;
  const campos = [
    ["potencia_mw", "Potencia eléctrica máxima", "MW"],
    ["margen_mw", "Margen eléctrico histórico", "MW"],
    ["energia_mwh", "Energía anual", "MWh"],
    ["agua_m3", "Agua anual", "m³"],
    ["coste_eur", "Electricidad anual", "€"],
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
