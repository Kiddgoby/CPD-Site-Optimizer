// Presenta la fila del contrato común y activa las capas de apoyo al navegar.
import { CRITERIOS, INDICADORES, SUPUESTOS } from "./textos.js";
import { cajaAcumulada, comparacion, euros, facturaMensual, horquillas, leyenda } from "./graficos.js";
import { LOCALE } from "./idioma.js";

// Peajes y cargos de empresa sobre el precio de mercado, €/MWh: el mismo valor que
// DIFERENCIAL_EMPRESA_EUR_MWH en src/models/supuestos.py (cambiar los dos a la vez).
const PEAJES_EUR_MWH = 27.68;

// Mediana de España de cada indicador, calculada una vez por conjunto de datos.
const medianas = new WeakMap();
function mediana(municipios, clave, campo) {
  if (!medianas.has(municipios)) medianas.set(municipios, new Map());
  const cache = medianas.get(municipios);
  const id = `${clave}.${campo}`;
  if (!cache.has(id)) {
    const valores = municipios.map((m) => m.razones?.[clave]?.[campo])
      .filter((v) => typeof v === "number" && Number.isFinite(v)).sort((a, b) => a - b);
    const mitad = valores.length >> 1;
    cache.set(id, !valores.length ? null : valores.length % 2 ? valores[mitad] : (valores[mitad - 1] + valores[mitad]) / 2);
  }
  return cache.get(id);
}

const numero = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 2 });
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

// Sentido de cada indicador en la nota: el mismo que REGLAS en src/models/escenarios.py
// (true = cuanto más, mejor; false = cuanto menos, mejor). Cambiar los dos a la vez.
const SENTIDO = {
  mw_libres_max_50km: true, pct_generacion_sin_emisiones: true, bws_score: false, dist_embalse_km: false,
  dias_tmax_mayor_30_anual: false, pct_ftth: true, dist_ix_km: false, pct_inundable_t100: false,
  pga475_g: false, valor_tasado_eur_m2: false, n_espacios_protegidos_10km: false,
};
const sentido = (campo) => campo in SENTIDO
  ? `<span class="grafico__sentido">${SENTIDO[campo] ? "cuanto más, mejor" : "cuanto menos, mejor"}</span>` : "";

// Cada indicador numérico: el municipio (verde) frente a la mediana de España (rojo).
// Los de sí/no se quedan como cifras.
function comparativas(razones, campos, municipios, clave) {
  const numericos = campos.filter(([campo]) => typeof razones[campo] === "number");
  const resto = campos.filter(([campo]) => typeof razones[campo] !== "number");
  return `${numericos.length ? leyenda([["cpd", "Este municipio"], ["otro", "Mediana de España"]]) : ""}
    ${numericos.map(([campo, etiqueta, unidad]) => `<p class="grafico__titulo">${escapar(INDICADORES[campo] ?? etiqueta)} ${sentido(campo)}</p>
      ${comparacion([{ nombre: "Este municipio", valor: razones[campo], cpd: true },
        { nombre: "Mediana de España", valor: mediana(municipios, clave, campo) }], unidad)}`).join("")}
    ${resto.length ? indicadores(razones, resto) : ""}`;
}

// Bloque plegado con qué incluye cada supuesto y de dónde sale.
const explica = (claves, titulo = "Qué incluye y de dónde sale") => `<details class="explica">
    <summary>${escapar(titulo)}</summary>
    <ul>${claves.map((c) => `<li>${escapar(SUPUESTOS[c] ?? c)}</li>`).join("")}</ul></details>`;

const millones = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 1, minimumFractionDigits: 1 });
const miles = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });
const eurosCorto = (valor) => Math.abs(valor) >= 1e6 ? `${millones.format(valor / 1e6)} M€` : `${miles.format(Math.round(valor / 1000))} k€`;
// Horquilla compacta: «34,0 – 44,2 M€» si comparten unidad, «415 k€ – 3,4 M€» si no.
export const rangoEuros = (rango) => {
  if (!rango) return "Sin dato";
  const [a, b] = [eurosCorto(rango.min), eurosCorto(rango.max)];
  const unidad = (t) => t.split(" ").at(-1);
  return unidad(a) === unidad(b) ? `${a.split(" ")[0]} – ${b}` : `${a} – ${b}`;
};

const PARTIDAS = { electricidad: "Electricidad", agua: "Agua de refrigeración", personal: "Sueldos de la plantilla (personal)",
  mantenimiento: "Reparaciones y revisiones (mantenimiento)", conectividad: "Conexión a internet (tránsito IP)" };

function costeOperativo(s) {
  const c = s.coste_operativo;
  if (!c) return "";
  const plantilla = c.plantilla.min === c.plantilla.max
    ? `${c.plantilla.min} personas` : `de ${c.plantilla.min} a ${c.plantilla.max} personas`;
  return `<section class="razon">
    <h3>Lo que cuesta funcionar cada año</h3>
    <p>Gastos anuales una vez construido el centro (coste operativo).</p>
    <p class="horquilla">Entre <b>${escapar(rangoEuros(c.total))}</b> al año</p>
    ${horquillas(Object.entries(PARTIDAS).filter(([clave]) => c.partidas[clave])
      .map(([clave, nombre]) => ({ nombre: nombre.replace(/ \(.*\)$/, ""), ...c.partidas[clave] })))}
    <dl class="cifras">${Object.entries(PARTIDAS).filter(([clave]) => clave !== "conectividad" || c.partidas[clave]).map(([clave, etiqueta]) =>
      `<div><dt>${etiqueta}</dt><dd>${escapar(rangoEuros(c.partidas[clave]))}</dd></div>`).join("")}</dl>
    <p>Plantilla estimada: ${escapar(plantilla)}. El máximo lleva un ${mostrar(c.margen * 100, "%")} extra
    por seguridad: es una horquilla orientativa, no un presupuesto cerrado.</p>
    ${explica(["electricidad", "agua", "personal", "mantenimiento", ...(c.partidas.conectividad ? ["conectividad"] : [])])}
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
    <p class="grafico__titulo">Dinero acumulado año a año: empieza en negativo por la inversión. Donde la línea
    cruza el 0 se ha recuperado el dinero (círculo blanco). Suma simple, sin descontar el paso del tiempo.</p>
    ${leyenda([["cpd", "Caso bueno"], ["cpd", "Caso malo", true]])}
    ${cajaAcumulada(r.inversion, [
      { nombre: "Caso bueno", flujo: o.flujo_anual, vida: r.vida_util.max },
      { nombre: "Caso malo", flujo: p.flujo_anual, vida: r.vida_util.min, discontinua: true },
    ])}
    <dl class="cifras">
      <div><dt>Dinero que hay que poner al principio (inversión: obra y suelo)</dt><dd>${escapar(eurosCorto(r.inversion))}</dd></div>
      <div><dt>Ganancia total en dinero de hoy, ya restada la inversión (VAN)</dt><dd>${escapar(tramo(p.van, o.van, eurosCorto))}</dd></div>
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

// «: el centro gasta 260 veces lo del municipio» o «: el 4 % de lo del municipio».
const veces = (cpd, local) => {
  if (!cpd || !local) return "";
  const r = cpd / local;
  return r >= 1 ? `: el centro gastaría ${numero.format(r >= 10 ? Math.round(r) : Math.round(r * 10) / 10)} veces lo del municipio`
    : `: el centro gastaría el ${numero.format(Math.round(r * 1000) / 10)} % de lo del municipio`;
};

const porcentaje = (v) => v == null ? "Sin dato" : `${numero.format(v < 10 ? Math.round(v * 10) / 10 : Math.round(v))} %`;

function impactoLocal(s) {
  const i = s.impacto_local;
  if (!i) return "";
  const { electricidad: e, agua: a } = i;
  const nivel = (n) => n ? ` · impacto ${escapar(n)}` : "";
  return `<section class="razon">
    <h3>Cuánto pesa el centro en la zona</h3>
    <p>Lo que gastaría el centro comparado con lo que ya se gasta allí (impacto local).</p>
    ${leyenda([["cpd", "El centro de datos"], ["otro", "El municipio o la comunidad"]])}
    <p class="grafico__titulo">Electricidad al año${veces(s.energia_mwh, e.demanda_municipio_mwh)}</p>
    ${comparacion([{ nombre: "El centro de datos", valor: s.energia_mwh, cpd: true },
      { nombre: "Todo el municipio", valor: e.demanda_municipio_mwh }], "MWh")}
    <p class="grafico__titulo">Electricidad al año frente a toda la comunidad${e.pct_ccaa ? `: el ${escapar(porcentaje(e.pct_ccaa))}` : ""}</p>
    ${comparacion([{ nombre: "El centro de datos", valor: s.energia_mwh, cpd: true },
      { nombre: "Toda la comunidad autónoma", valor: e.demanda_ccaa_mwh }], "MWh")}
    <p class="grafico__titulo">Agua al año${veces(s.agua_m3, a.consumo_municipio_m3)}</p>
    ${comparacion([{ nombre: "El centro de datos", valor: s.agua_m3, cpd: true },
      { nombre: "Las casas del municipio", valor: a.consumo_municipio_m3 }], "m³")}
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

// Lo que el usuario ha indicado del CPD (superficie, salas, PB…) y lo que se deduce de ello.
function caracteristicas(c) {
  if (!c) return "";
  const filas = [
    c.superficie_m2 && ["Superficie construida", `${mostrar(c.superficie_m2, "m²")} · ${mostrar(Math.round(c.m2_por_mw), "m² por MW")}`],
    c.salas && ["Salas técnicas", `${mostrar(c.salas)} · ${mostrar(c.mw_por_sala, "MW por sala")}`],
    c.almacenamiento_pb && ["Almacenamiento", `${mostrar(c.almacenamiento_pb, "PB")} · ${mostrar(Math.round(c.mwh_por_pb), "MWh al año por PB")}`],
    c.tflops && ["Capacidad de proceso", `${mostrar(c.tflops, "TFLOPS")} · ${mostrar(Math.round(c.kwh_por_tflops), "kWh al año por TFLOPS")}`],
    c.trafico_medio_gbps && ["Tráfico medio y pico", `${mostrar(c.trafico_medio_gbps, "Gbps")}${c.trafico_pico_gbps ? ` · pico ${mostrar(c.trafico_pico_gbps, "Gbps")}` : ""}`],
    c.operadores && ["Operadores de red", mostrar(c.operadores)],
    c.vida_util && ["Vida útil indicada", mostrar(c.vida_util, "años")],
    c.personal && ["Personal indicado", mostrar(c.personal, "personas")],
  ].filter(Boolean);
  return filas.map(([dt, dd]) => `<div><dt>${dt}</dt><dd>${dd}</dd></div>`).join("");
}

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
      <div><dt>Fiabilidad (nivel Tier) y tiempo funcionando</dt><dd>${mostrar(t.nivel)} · ${t.disponibilidad_pct.toLocaleString(LOCALE, { minimumFractionDigits: 3 })} %</dd></div>
      <div><dt>Potencia de los servidores (potencia IT)</dt><dd>${mostrar(p.mw, "MW")}</dd></div>
      <div><dt>Electricidad propia al año (autoconsumo)</dt><dd>${!a.max ? "Ninguna" : Math.round(a.min) === Math.round(a.max) ? mostrar(Math.round(a.max), "MWh/año")
        : `${mostrar(Math.round(a.min))} – ${mostrar(Math.round(a.max), "MWh/año")}`}</dd></div>
      <div><dt>Tiempo de respuesta hasta internet (latencia al IX)</dt><dd>${l ? `${ms(l.min)} – ${ms(l.max)}` : "Sin dato"}</dd></div>
      ${caracteristicas(s.caracteristicas)}
    </dl>
    ${s.caracteristicas?.avisos?.length ? `<ul class="avisos">${s.caracteristicas.avisos.map((a) => `<li>${escapar(a)}</li>`).join("")}</ul>` : ""}
    <p>Potencia calculada con ${escapar(ORIGEN_POTENCIA[p.origen])}. Equipos de reserva: ${escapar(t.redundancia)}
    (redundancia); construir cuesta ${mostrar(t.capex)} veces lo de un Tier III.
    ${a.max ? `Cada kWp de placas produce ${mostrar(a.solar.valor, "kWh")} al año (${escapar(a.solar.ciudad ?? "media nacional")}, ${escapar(a.solar.fuente)}); se compran a la red ${mostrar(Math.round(s.energia_red_mwh), "MWh")} al año.` : ""}
    ${l?.estado ? `Tiempo de respuesta máximo de ${ms(l.maximo)}: ${LAT[l.estado]}.` : ""}</p>
  </section>`;
}

// Factura mensual prevista: energía comprada a la red de cada mes × (precio previsto + peajes).
function facturaPrevista(datos, fila) {
  const s = fila.simulacion;
  const prevision = datos.previsiones?.precio_electricidad?.[fila.ccaa] ?? datos.previsiones?.precio_electricidad?.["España"];
  const serie = [...(prevision?.serie ?? [])].sort((a, b) => a.mes.localeCompare(b.mes)).slice(0, 12);
  if (serie.length < 12 || !s.energia_red_mwh) return "";
  const horasAnio = serie.reduce((t, m) => t + new Date(+m.mes.slice(0, 4), +m.mes.slice(5, 7), 0).getDate() * 24, 0);
  const puntos = serie.map((m) => {
    const energia = s.energia_red_mwh * (new Date(+m.mes.slice(0, 4), +m.mes.slice(5, 7), 0).getDate() * 24) / horasAnio;
    const coste = (precio) => precio == null ? null : energia * (precio + PEAJES_EUR_MWH);
    return { mes: m.mes, valor: coste(m.valor), p10: coste(m.p10), p90: coste(m.p90) };
  });
  const total = puntos.reduce((t, p) => t + p.valor, 0);
  return `<p class="grafico__titulo">Factura de la luz del centro, mes a mes: unos <b>${escapar(euros(total))}</b> en 12 meses.
    La banda es el margen de la previsión (entre el caso barato y el caro).</p>
    ${facturaMensual(puntos)}
    <p>Precio previsto de la electricidad en el mercado (modelo de previsión del proyecto) más ${mostrar(PEAJES_EUR_MWH, "€ por MWh")} de peajes
    y cargos de empresa. El precio de mercado es el mismo en toda la península; lo que cambia de una zona a otra es si la
    red tiene sitio para el centro (ver «Energía»), el CO₂ de la electricidad, el precio del agua y los sueldos.</p>`;
}

function simulacion(fila, datos) {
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
    <p>Electricidad, agua y CO₂ del centro en este municipio (simulación anual).</p>
    ${facturaPrevista(datos, fila)}${indicadores(s, campos)}
    <p>Precio de la electricidad: ${fuente(s.precio, "€ por MWh")}</p>
    <p>CO₂ por cada MWh (factor de emisión): ${fuente(s.factor, "kg")}</p>
    <p>Agua por cada kWh de los servidores (WUE): ${mostrar(s.wue, "litros")}. Construir cuesta
    ${mostrar(s.capex_por_mw, "M€")} y ocupa ${mostrar(s.superficie_por_mw, "m²")} de suelo por cada MW de servidores.</p>
    ${explica(["obra", "suelo"])}
  </section>`;
}

const decimal = (v) => new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(v);
const CLASE_VEREDICTO = { "viable": "viable", "viable con condiciones": "condiciones", "no viable": "no-viable" };

// Cabecera: el veredicto de la fórmula de viabilidad para el proyecto del usuario (src/models/viabilidad.py).
function cabeceraViabilidad(fila) {
  const v = fila.viabilidad;
  const nota = v?.nota_global ?? fila.formula?.nota_global ?? fila.indice;
  const puesto = fila.puesto_viabilidad;
  const veredicto = v?.veredicto;
  return `<div class="veredicto veredicto--${CLASE_VEREDICTO[veredicto] ?? "sin"}">
      <div class="veredicto__nota"><span class="veredicto__valor">${nota == null ? "–" : decimal(nota)}</span>
        <span class="veredicto__de">/ 100</span></div>
      <div class="veredicto__texto">
        ${veredicto ? `<span class="sello sello--${CLASE_VEREDICTO[veredicto]}">${escapar(veredicto)}</span>` : ""}
        <p>Nota global de viabilidad: mejor que el ${nota == null ? "–" : decimal(Math.min(nota, 99.9))} % de los municipios${
          puesto ? ` · <b>puesto ${mostrar(puesto)}</b> de ${mostrar(fila.total_viabilidad)} para tu proyecto` : ""}</p>
        ${puntuacionBruta(fila)}
      </div>
    </div>
    ${v?.motivos?.length && veredicto !== "viable" ? `<ul class="veredicto__motivos">${v.motivos.map((m) => `<li>${escapar(m)}</li>`).join("")}</ul>` : ""}
    ${presupuestoCorto(fila)}
    ${v?.avisos?.length ? `<ul class="veredicto__avisos">${v.avisos.map((m) => `<li>${escapar(m)}</li>`).join("")}</ul>` : ""}`;
}

// Segunda cifra de la cabecera: la media ponderada de los 9 bloques sin pasar a percentil
// (nota_bruta de src/models/viabilidad.py). No es una probabilidad ni un «% de viabilidad».
// Si el municipio no la trae, no se pinta nada.
export function puntuacionBruta(fila) {
  const v = fila?.viabilidad;
  const bruta = v ? v.nota_bruta : fila?.formula?.nota_bruta;
  if (bruta == null || !Number.isFinite(Number(bruta))) return "";
  return `<div class="veredicto__bruta">
          <p>Puntuación según nuestro criterio: ${Math.round(bruta)}&nbsp;de&nbsp;100</p>
          <p class="veredicto__bruta-nota">Media ponderada de las notas de los 9 bloques. Ningún municipio de España se acerca a 100 porque ninguno es el mejor en todo a la vez.</p>
        </div>`;
}

// Si la inversión en este municipio pasa del presupuesto del usuario.
function presupuestoCorto(fila) {
  const s = fila.simulacion;
  if (s?.capex_millones == null || s.presupuesto_millones == null || s.capex_millones <= s.presupuesto_millones) return "";
  return `<p class="veredicto__presupuesto">Tu presupuesto no llega aquí: construir en este municipio cuesta
    ${escapar(eurosCorto(s.capex_millones * 1e6))} y tienes ${escapar(eurosCorto(s.presupuesto_millones * 1e6))}.</p>`;
}

// Nota de cada bloque de la fórmula (energía, agua, clima…) con su peso.
function bloquesFormula(fila, datos) {
  const b = fila.formula?.bloques;
  const def = datos.bloques_formula;
  if (!b || !def) return "";
  const filas = Object.entries(def.nombres).filter(([k]) => b[k] != null)
    .map(([k, nombre]) => ({ k, nombre, nota: b[k], peso: def.pesos[k] }))
    .sort((a, c) => c.nota - a.nota);
  return `<section class="razon">
    <h3>Por qué esta nota</h3>
    <p>La nota global junta ${filas.length} bloques con ${mostrar(105)} datos públicos del municipio. Cada barra es la nota
    del bloque (0-100: mejor que ese % de municipios); el peso dice cuánto cuenta. Por debajo de ${mostrar(def.nota_floja)}
    un bloque es flojo y el municipio queda «con condiciones».</p>
    <ul class="bloques">${filas.map((f) => `<li class="${f.nota < def.nota_floja ? "flojo" : ""}">
      <span class="bloques__nombre">${escapar(f.nombre)}<small>peso ${mostrar(f.peso)}</small></span>
      <span class="bloques__barra"><i style="width:${Math.max(2, f.nota)}%"></i></span>
      <span class="bloques__valor">${mostrar(Math.round(f.nota))}</span></li>`).join("")}</ul>
  </section>`;
}

export function pintarPorque(contenedor, datos, fila, { alSeleccionar, alActivarCapa }) {
  const demanda = datos.previsiones.demanda_electrica;
  const opciones = [...datos.municipios].sort((a, b) => (a.puesto_viabilidad ?? 1e9) - (b.puesto_viabilidad ?? 1e9));
  contenedor.innerHTML = `
    <header class="porque__cabeza">
      <div class="campo"><label for="municipio-resultado">Municipio</label>
      <select id="municipio-resultado">${opciones.map((m) =>
        `<option value="${escapar(m.ine)}"${m.ine === fila.ine ? " selected" : ""}>${m.puesto_viabilidad ?? "–"}. ${escapar(m.municipio)} · ${escapar(m.provincia)}</option>`).join("")}</select></div>
      <h2 class="porque__lugar">${escapar(fila.municipio)}</h2>
      <p class="porque__region">${fila.provincia && fila.provincia !== fila.ccaa ? `${escapar(fila.provincia)} · ` : ""}${escapar(fila.ccaa)} · INE ${escapar(fila.ine)}</p>
      ${cabeceraViabilidad(fila)}
      <p class="porque__secundario">Índice del simulador (criterios y pesos del escenario): ${mostrar(fila.indice)}${fila.puesto == null ? "" : ` · puesto ${mostrar(fila.puesto)}`} ·
      ${escapar(fila.estado)} · datos disponibles: ${mostrar(fila.cobertura * 100, "%")}</p>
    </header>
    ${bloquesFormula(fila, datos)}
    ${simulacion(fila, datos)}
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
        ${comparativas(fila.razones[clave], campos, datos.espana ?? datos.municipios, clave)}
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
