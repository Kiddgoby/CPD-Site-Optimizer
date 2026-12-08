// Presenta la fila del contrato común y activa las capas de apoyo al navegar.
import { CRITERIOS, INDICADORES, SUPUESTOS } from "./textos.js";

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
    `<div><dt>${escapar(INDICADORES[campo] ?? etiqueta)}</dt><dd>${mostrar(fila[campo], unidad)}</dd></div>`).join("")}</dl>`;
}

// Bloque plegado con qué incluye cada supuesto y de dónde sale.
const explica = (claves, titulo = "Qué incluye y de dónde sale") => `<details class="explica">
    <summary>${escapar(titulo)}</summary>
    <ul>${claves.map((c) => `<li>${escapar(SUPUESTOS[c] ?? c)}</li>`).join("")}</ul></details>`;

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

const PARTIDAS = { electricidad: "Electricidad", agua: "Agua de refrigeración", personal: "Sueldos de la plantilla (personal)",
  mantenimiento: "Reparaciones y revisiones (mantenimiento)" };

function costeOperativo(s) {
  const c = s.coste_operativo;
  if (!c) return "";
  const plantilla = c.plantilla.min === c.plantilla.max
    ? `${c.plantilla.min} personas` : `de ${c.plantilla.min} a ${c.plantilla.max} personas`;
  return `<section class="razon">
    <h3>Lo que cuesta funcionar cada año</h3>
    <p>Gastos anuales una vez construido el centro (coste operativo).</p>
    <p class="horquilla">Entre <b>${escapar(rangoEuros(c.total))}</b> al año</p>
    <dl class="cifras">${Object.entries(PARTIDAS).map(([clave, etiqueta]) =>
      `<div><dt>${etiqueta}</dt><dd>${escapar(rangoEuros(c.partidas[clave]))}</dd></div>`).join("")}</dl>
    <p>Plantilla estimada: ${escapar(plantilla)}. El máximo lleva un ${mostrar(c.margen * 100, "%")} extra
    por seguridad: es una horquilla orientativa, no un presupuesto cerrado.</p>
    ${explica(["electricidad", "agua", "personal", "mantenimiento"])}
  </section>`;
}

const anios = (v) => v == null ? "no se recupera" : `${numero.format(Math.round(v * 10) / 10)} años`;
const tasa = (v) => v == null ? "no hay" : `${numero.format(v)} %`;

function retornoInversion(s) {
  const r = s.retorno;
  if (!r) return "";
  const [p, o] = [r.pesimista, r.optimista];
  const tramo = (a, b, f) => `${f(a)} · ${f(b)}`;
  return `<section class="razon">
    <h3>¿Cuándo se recupera el dinero?</h3>
    <p>Lo que se gana y en cuánto tiempo se recupera lo invertido (retorno de la inversión). Primero el caso malo y
    después el bueno.</p>
    <p class="horquilla">Ganancia de cada año <b>${escapar(rangoEuros({ min: p.flujo_anual, max: o.flujo_anual }))}</b></p>
    <dl class="cifras">
      <div><dt>Dinero que hay que poner al principio (inversión: obra y suelo)</dt><dd>${escapar(euros(r.inversion))}</dd></div>
      <div><dt>Ganancia total en dinero de hoy, ya restada la inversión (VAN)</dt><dd>${escapar(tramo(p.van, o.van, euros))}</dd></div>
      <div><dt>Rentabilidad de cada año (TIR)</dt><dd>${escapar(tramo(p.tir, o.tir, tasa))}</dd></div>
      <div><dt>Años hasta recuperar el dinero (periodo de recuperación)</dt><dd>${escapar(tramo(p.recuperacion_anios, o.recuperacion_anios, anios))}</dd></div>
    </dl>
    <p>Caso malo: alquiler a los clientes de ${mostrar(r.precio_kw_mes.min, "€ por kW al mes")}, con un
    ${mostrar(r.ocupacion_pct.min, "%")} de la potencia alquilada, gastos máximos, ${mostrar(r.vida_util.min, "años")} de vida
    y descuento del ${mostrar(r.descuento_pct.max, "%")}. Caso bueno: ${mostrar(r.precio_kw_mes.max, "€ por kW al mes")},
    ${mostrar(r.ocupacion_pct.max, "%")} alquilado, gastos mínimos, ${mostrar(r.vida_util.max, "años")} y
    ${mostrar(r.descuento_pct.min, "%")}. Sirve para comparar municipios, no es un plan de negocio.</p>
    ${explica(["alquiler", "ocupacion", "refacturacion", "obra", "suelo", "plazos"])}
  </section>`;
}

const porcentaje = (v) => v == null ? "Sin dato" : `${numero.format(v < 10 ? Math.round(v * 10) / 10 : Math.round(v))} %`;

function impactoLocal(s) {
  const i = s.impacto_local;
  if (!i) return "";
  const { electricidad: e, agua: a } = i;
  const nivel = (n) => n ? ` · impacto ${escapar(n)}` : "";
  return `<section class="razon">
    <h3>Cuánto pesa el centro en la zona</h3>
    <p>Lo que gastaría el centro comparado con lo que ya se gasta allí (impacto local).</p>
    <dl class="cifras">
      <div><dt>Respecto a la electricidad del municipio</dt><dd>${porcentaje(e.pct_municipio)}${nivel(e.nivel)}</dd></div>
      <div><dt>Respecto a la electricidad de la comunidad</dt><dd>${porcentaje(e.pct_ccaa)}</dd></div>
      <div><dt>Respecto al agua de las casas del municipio</dt><dd>${porcentaje(a.pct_municipio)}${nivel(a.nivel)}</dd></div>
    </dl>
    <p>Un 100 % quiere decir que el centro gastaría tanto como todo el municipio. Electricidad: demanda de la comunidad en
    ${mostrar(e.anio)} (REE), repartida por habitantes. Agua: ${mostrar(a.litros_hab_dia, "litros por persona y día")}
    en las casas (${escapar(a.fuente_litros)}). Bajo: menos del 1 %; moderado: hasta el 10 %; alto: hasta el 50 %; muy alto: más.</p>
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
    <h3>Normas que le afectan</h3>
    ${notas.map((n) => `<p>${n}</p>`).join("")}
    ${avisos.length ? `<ul class="avisos">${avisos.map((a) => `<li>${escapar(a)}</li>`).join("")}</ul>
    <p>Son avisos, no descartan municipios: falta confirmar a qué centros se aplica exactamente el real decreto.</p>` : ""}
  </section>`;
}

const ORIGEN_POTENCIA = { racks: "armarios × potencia por armario", servidores: "servidores × consumo de cada servidor",
  formulario: "la potencia que has indicado" };

function entradasAvanzadas(s) {
  const { tier: t, potencia_it: p, autoconsumo: a, latencia: l } = s;
  if (!t) return "";
  const ms = (v) => `${numero.format(Math.round(v * 10) / 10)} ms`;
  const LAT = { excluye: "no se cumple ni en el mejor caso", aviso: "puede no cumplirse",
    cumple: "se cumple" };
  return `<section class="razon">
    <h3>Cómo es el centro</h3>
    <p>Lo que has elegido en el formulario y lo que implica (diseño del CPD).</p>
    <dl class="cifras">
      <div><dt>Fiabilidad (nivel Tier) y tiempo funcionando</dt><dd>${mostrar(t.nivel)} · ${t.disponibilidad_pct.toLocaleString("es-ES", { minimumFractionDigits: 3 })} %</dd></div>
      <div><dt>Potencia de los servidores (potencia IT)</dt><dd>${mostrar(p.mw, "MW")}</dd></div>
      <div><dt>Electricidad propia al año (autoconsumo)</dt><dd>${!a.max ? "Ninguna" : Math.round(a.min) === Math.round(a.max) ? mostrar(Math.round(a.max), "MWh/año")
        : `${mostrar(Math.round(a.min))} – ${mostrar(Math.round(a.max), "MWh/año")}`}</dd></div>
      <div><dt>Tiempo de respuesta hasta internet (latencia al IX)</dt><dd>${l ? `${ms(l.min)} – ${ms(l.max)}` : "Sin dato"}</dd></div>
    </dl>
    <p>Potencia calculada con ${escapar(ORIGEN_POTENCIA[p.origen])}. Equipos de reserva: ${escapar(t.redundancia)}
    (redundancia); construir cuesta ${mostrar(t.capex)} veces lo de un Tier III.
    ${a.max ? `Cada kWp de placas produce ${mostrar(a.solar.valor, "kWh")} al año (${escapar(a.solar.ciudad ?? "media nacional")}, ${escapar(a.solar.fuente)}); se compran a la red ${mostrar(Math.round(s.energia_red_mwh), "MWh")} al año.` : ""}
    ${l?.estado ? `Tiempo de respuesta máximo de ${ms(l.maximo)}: ${LAT[l.estado]}.` : ""}</p>
  </section>`;
}

function simulacion(fila) {
  const s = fila.simulacion;
  const campos = [
    ["potencia_mw", "Electricidad máxima a la vez, servidores y refrigeración (potencia total)", "MW"],
    ["margen_mw", "Electricidad que sobraría en la red cercana (margen)", "MW"],
    ["energia_mwh", "Electricidad al año (energía)", "MWh"],
    ["agua_m3", "Agua al año (1 m³ son 1.000 litros)", "m³"],
    ["co2_t", "CO₂ emitido al año (emisiones)", "toneladas"],
    ["capex_millones", "Lo que cuesta construir y comprar el suelo (inversión)", "M€"],
    ["presupuesto_millones", "Tu presupuesto", "M€"],
  ];
  const fuente = (factor, unidad) => factor
    ? `${mostrar(factor.valor, unidad)} · ${escapar(factor.origen)}${factor.periodo ? ` · ${escapar(factor.periodo)}` : ""}`
    : "Sin dato";
  return `<section class="razon">
    <h3>Qué gastaría en un año</h3>
    <p>Electricidad, agua y CO₂ del centro en este municipio (simulación anual).</p>${indicadores(s, campos)}
    <p>Precio de la electricidad: ${fuente(s.precio, "€ por MWh")}</p>
    <p>CO₂ por cada MWh (factor de emisión): ${fuente(s.factor, "kg")}</p>
    <p>Agua por cada kWh de los servidores (WUE): ${mostrar(s.wue, "litros")}. Construir cuesta
    ${mostrar(s.capex_por_mw, "M€")} y ocupa ${mostrar(s.superficie_por_mw, "m²")} de suelo por cada MW de servidores.</p>
    ${explica(["obra", "suelo"])}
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
      <p class="indice__texto">Nota del municipio, de 0 a 100 (índice ponderado)<br><b>${fila.puesto == null ? "Sin puesto en el escenario" : `Puesto ${mostrar(fila.puesto)} en el escenario`}</b></p></div>
      <p>${escapar(fila.estado)} · Datos disponibles: ${mostrar(fila.cobertura * 100, "%")} (cobertura)</p>
      <p>Sin tener en cuenta tu proyecto: puesto ${mostrar(fila.puesto_base)} y nota ${mostrar(fila.indice_base, "de 100")} (ranking de referencia)</p>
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
        <p>${escapar(CRITERIOS[clave] ?? "")} Cuenta un ${mostrar(datos.pesos[clave] * 100, "%")} de la nota (peso) y
        le suma ${mostrar(fila.contribuciones[clave], "puntos")}.</p>
        ${indicadores(fila.razones[clave], campos)}
      </section>`).join("")}
    <section class="razon" data-capa="cpd"><h3>Cómo es el municipio</h3>
      ${indicadores(fila.razones.contexto, datos.contexto)}
    </section>
    ${demanda?.serie.length ? `<section class="razon"><h3>Electricidad que se gastará en España (previsión de demanda)</h3>
      <p>${escapar(demanda.ambito)} · ${escapar(demanda.unidad)} · ${escapar(demanda.serie[0].mes.slice(0, 7))}
      a ${escapar(demanda.serie.at(-1).mes.slice(0, 7))}</p>
      <p>Primer mes: ${mostrar(demanda.serie[0].demanda_prevista_gwh, demanda.unidad)} (1 GWh son 1.000 MWh)</p></section>` : ""}
    <p class="porque__fin">Datos de los municipios: capa Gold del proyecto. Orden de los municipios: ${escapar(datos.origen)}.</p>`;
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
