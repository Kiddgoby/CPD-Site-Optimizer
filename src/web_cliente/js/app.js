// Orquesta las dos fases de la vista de cliente:
// 1) proyecto: imágenes de CPD a la izquierda y formulario a la derecha;
// 2) resultado: formulario plegable, mapa grande y columna de razones.
import CONFIG_BASE from "./config.js";
import { iniciarEscenas } from "./escenas.js";
import { explicarFormulario } from "./explicaciones.js";
import { crearMapa } from "./mapa.js";
import { pintarPorque } from "./porque.js";
import { ordenar, pintarRanking } from "./ranking.js";
import { cargarResultados, consultarEscenario, cerca } from "./resultados.js";
import { IDIOMA, LOCALE, cambiarIdioma, cambiarTema, iniciarIdioma, temaActual } from "./idioma.js";

const $ = (s) => document.querySelector(s);
const cuerpo = document.body;

async function leerConfig() {
  try {
    const local = (await import("./config.local.js")).default;
    return { ...CONFIG_BASE, ...local };
  } catch {
    return CONFIG_BASE;
  }
}

const TIPOS = { edge: "edge", empresa: "de empresa", colocation: "colocation", hiperescala: "hiperescala" };
const FRIO = { aire: "aire exterior", agua: "refrigeración evaporativa", adiabatica: "refrigeración adiabática",
  liquida: "refrigeración líquida", inmersion: "refrigeración por inmersión" };

function leerProyecto() {
  const f = $("#proyecto");
  const num = (id, def) => f.elements[id].value === "" ? def : Number(f.elements[id].value);
  return {
    mw: num("mw", 40),
    presupuesto: num("presupuesto", 450),
    pue: num("pue", 1.3),
    tipo: f.elements.tipo.value,
    refrigeracion: f.elements.refrigeracion.value,
    carga: num("carga", 75),
    renovable: num("renovable", 0),
    tier: num("tier", 3),
    racks: num("racks", 0),
    kw_por_rack: num("kw_por_rack", 7.5),
    servidores: num("servidores", 0),
    w_por_servidor: num("w_por_servidor", 300),
    solar_kwp: num("solar_kwp", 0),
    eolica_mw: num("eolica_mw", 0),
    latencia_max_ms: num("latencia_max_ms", 0),
    superficie_m2: num("superficie_m2", 0),
    salas: num("salas", 0),
    almacenamiento_pb: num("almacenamiento_pb", 0),
    tflops: num("tflops", 0),
    trafico_medio_gbps: num("trafico_medio_gbps", 0),
    trafico_pico_gbps: num("trafico_pico_gbps", 0),
    operadores: num("operadores", 0),
    vida_util: num("vida_util", 0),
    personal: num("personal", 0),
  };
}

function resumir(p) {
  const fmt = (n) => n.toLocaleString(LOCALE);
  $("#resumen").textContent = `CPD ${TIPOS[p.tipo]} de ${fmt(p.mw)} MW con ${FRIO[p.refrigeracion]} y ${fmt(p.presupuesto)} M€ de presupuesto.`;
  $("#proyecto").dataset.resumenCorto = `${fmt(p.mw)} MW, ${fmt(p.presupuesto)} M€`;
}

// Al cambiar de idioma se recarga la página: se guarda el proyecto y el municipio abierto para volver a ellos.
const CLAVE_ESTADO = "cpd-estado";
function guardarEstado(ine) {
  const f = $("#proyecto");
  const campos = {};
  for (const el of f.elements) {
    if (!el.name) continue;
    if (el.type === "radio") { if (el.checked) campos[el.name] = el.value; } else campos[el.name] = el.value;
  }
  try { sessionStorage.setItem(CLAVE_ESTADO, JSON.stringify({ campos, ine, resultado: cuerpo.dataset.fase === "resultado" })); } catch { /* nada */ }
}
function recuperarEstado() {
  let estado = null;
  try { estado = JSON.parse(sessionStorage.getItem(CLAVE_ESTADO)); sessionStorage.removeItem(CLAVE_ESTADO); } catch { return null; }
  if (!estado) return null;
  const f = $("#proyecto");
  for (const [nombre, valor] of Object.entries(estado.campos ?? {})) {
    const el = f.elements[nombre];
    if (!el) continue;
    if (el instanceof RadioNodeList) { for (const r of el) r.checked = r.value === valor; } else el.value = valor;
  }
  $("#mw-rango").value = Math.min(Number($("#mw").value) || 1, Number($("#mw-rango").max));
  return estado;
}

function prepararAjustes(alCambiarIdioma) {
  const tema = $("#cambiar-tema");
  const rotular = () => {
    const oscuro = temaActual() === "oscuro";
    const texto = IDIOMA === "en" ? (oscuro ? "Switch to light mode" : "Switch to dark mode")
      : (oscuro ? "Cambiar a modo claro" : "Cambiar a modo oscuro");
    tema.title = texto; tema.setAttribute("aria-label", texto);
  };
  rotular();
  tema.addEventListener("click", () => { cambiarTema(); rotular(); });
  const idioma = $("#cambiar-idioma");
  if (IDIOMA === "en") {
    idioma.textContent = "ES"; idioma.lang = "es";
    idioma.title = "Ver en español"; idioma.setAttribute("aria-label", "Ver en español");
  }
  idioma.addEventListener("click", () => { alCambiarIdioma(); cambiarIdioma(); location.reload(); });
}

async function iniciar() {
  iniciarIdioma();
  const config = await leerConfig();
  const escenas = iniciarEscenas({
    lienzo: $("#escenas-lienzo"), texto: $("#escenas-texto"), pasos: $("#escenas-pasos"), fotos: config.fotosCPD,
  });

  explicarFormulario($("#proyecto"));

  // Barra y número de potencia sincronizados.
  const rango = $("#mw-rango"), mw = $("#mw");
  rango.addEventListener("input", () => { mw.value = rango.value; });
  mw.addEventListener("input", () => { rango.value = Math.min(Number(mw.value) || 1, Number(rango.max)); });

  let mapa;
  let datos;
  let consulta;
  let fila;
  let quitarPorque = () => {};
  let ranking;
  let previoIne = null; // municipio abierto antes de cambiar de idioma

  // Presupuesto mínimo: lo que cuesta el CPD más barato que se puede hacer (1 MW, Tier I,
  // con el suelo más barato de España). Por debajo no se busca.
  let minimoGlobal = null;
  const avisoPresupuesto = document.createElement("p");
  avisoPresupuesto.className = "campo__aviso";
  avisoPresupuesto.id = "aviso-presupuesto";
  avisoPresupuesto.setAttribute("aria-live", "polite");
  avisoPresupuesto.hidden = true;
  $("#presupuesto").closest(".campo").append(avisoPresupuesto);
  const millones = (v) => `${v.toLocaleString(LOCALE, { maximumFractionDigits: 1 })} M€`;
  function textoMinimo(m) {
    return `El presupuesto mínimo es ${millones(m.millones)}: es lo que cuesta el CPD más barato que se puede hacer `
      + `(${m.mw} MW, Tier I, en ${m.municipio}, el municipio con el suelo más barato).`;
  }
  function revisarPresupuesto() {
    const valor = Number($("#presupuesto").value);
    const bajo = minimoGlobal && $("#presupuesto").value !== "" && valor < minimoGlobal.millones;
    avisoPresupuesto.hidden = !bajo;
    $("#presupuesto").setAttribute("aria-invalid", String(Boolean(bajo)));
    if (bajo) avisoPresupuesto.textContent = textoMinimo(minimoGlobal);
    return !bajo;
  }
  $("#presupuesto").addEventListener("input", revisarPresupuesto);
  cargarResultados().then((d) => { minimoGlobal = d.presupuesto_minimo ?? null; revisarPresupuesto(); }).catch(() => {});
  const estado = $("#estado");

  function actualizarMapa() {
    if (!mapa || !fila) return;
    mapa.capa(null);
    mapa.mostrar(fila, cerca(fila, datos.mapa.nudos), cerca(fila, datos.mapa.cpd));
    $("#vista3d").disabled = fila.lon == null || fila.lat == null;
  }

  function seleccionar(ine) {
    fila = consulta.municipios.find((candidato) => candidato.ine === ine);
    if (!fila) return;
    quitarPorque();
    quitarPorque = pintarPorque($("#porque"), consulta, fila, {
      alSeleccionar: seleccionar, alActivarCapa: (capa) => mapa?.capa(capa),
    });
    actualizarMapa();
    ranking?.marcar(ine);
  }

  const boton = $("#buscar");
  $("#proyecto").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (!revisarPresupuesto()) {
      estado.textContent = textoMinimo(minimoGlobal);
      $("#presupuesto").focus();
      return;
    }
    boton.disabled = true;
    estado.textContent = "Cargando el ranking municipal…";
    try {
      const p = leerProyecto();
      const [base, escenario] = await Promise.all([cargarResultados(), consultarEscenario(p)]);
      if (!escenario.municipios.length) {
        estado.textContent = "No hay municipios en el ámbito elegido.";
        return;
      }
      if (escenario.revision !== base.revision) {
        throw new Error("Los resultados se han actualizado. Vuelve a buscar.");
      }
      datos = base;
      const porIne = new Map(datos.municipios.map((m) => [m.ine, m]));
      consulta = { ...datos, espana: datos.municipios, pesos: escenario.pesos, presupuesto: escenario.presupuesto, municipios: escenario.municipios.map((m) => {
        const referencia = porIne.get(m.ine);
        return { ...referencia, indice_base: referencia.indice, puesto_base: referencia.puesto, ...m };
      }) };
      const primeraVez = cuerpo.dataset.fase !== "resultado";
      cuerpo.dataset.fase = "resultado";
      $("#resumen").hidden = false;
      boton.textContent = "Actualizar resultado";
      resumir(p);
      estado.textContent = escenario.elegibles
        ? `${escenario.elegibles.toLocaleString(LOCALE)} municipios pasan el filtro territorial.`
        : "Ningún municipio pasa el filtro. Puedes consultar los motivos y comparar cifras.";
      // Presupuesto del proyecto: el mínimo para este CPD es la inversión con el suelo más barato.
      const pres = escenario.presupuesto;
      avisoPresupuesto.hidden = true;
      if (pres?.minimo && !pres.suficiente) {
        avisoPresupuesto.hidden = false;
        avisoPresupuesto.textContent = `Para este proyecto el presupuesto mínimo es ${millones(pres.minimo.millones)} `
          + `(en ${pres.minimo.municipio}, el municipio con el suelo más barato). Con ${millones(pres.pedido)} no llega en ningún municipio.`;
        estado.textContent = avisoPresupuesto.textContent;
      } else if (pres) {
        estado.textContent += ` Tu presupuesto alcanza en ${pres.alcanza.toLocaleString(LOCALE)} municipios.`;
      }
      // Puesto de cada municipio con la fórmula de viabilidad para este proyecto.
      const ordenados = ordenar(consulta.municipios);
      ordenados.forEach((m, i) => { m.puesto_viabilidad = i + 1; m.total_viabilidad = ordenados.length; });
      ranking = pintarRanking($("#ranking"), consulta, {
        alSeleccionar: (ine) => { seleccionar(ine); },
        alCerrar: () => { $("#ranking").hidden = true; },
      });
      // El primero que se enseña es el mejor de la fórmula de viabilidad.
      const abrir = previoIne && consulta.municipios.some((m) => m.ine === previoIne) ? previoIne : ordenados[0].ine;
      previoIne = null;
      seleccionar(abrir);
      $("#ver-ranking").disabled = false;
      if (primeraVez) escenas.parar();
      if (!mapa) {
        $("#mapa").textContent = "";
        try {
          mapa = await crearMapa({
            contenedor: $("#mapa"), token: config.mapboxToken,
            alCambiarVista: (inclinada) => {
              $("#vista3d").textContent = inclinada ? "Volver al mapa" : "Vista inclinada";
            },
          });
          actualizarMapa();
        } catch {
          $("#mapa").textContent = "Mapa no disponible. Puedes consultar los indicadores municipales.";
        }
      }
    } catch (error) {
      estado.textContent = error.message;
    } finally {
      boton.disabled = false;
    }
  });

  // Minimizar y desplegar el formulario.
  $("#plegar").addEventListener("click", () => {
    const mini = cuerpo.dataset.rail !== "mini";
    cuerpo.dataset.rail = mini ? "mini" : "";
    $("#plegar").setAttribute("aria-expanded", String(!mini));
    $("#plegar").title = mini ? "Desplegar el formulario" : "Minimizar el formulario";
    setTimeout(() => mapa?.redimensionar(), 650);
  });

  prepararAjustes(() => guardarEstado(fila?.ine));
  const previo = recuperarEstado();
  if (previo?.resultado) {
    previoIne = previo.ine;
    $("#proyecto").requestSubmit();
  }

  $("#vista3d").addEventListener("click", () => mapa?.alternarVista());
  $("#ver-ranking").addEventListener("click", () => { $("#ranking").hidden = !$("#ranking").hidden; });
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && !$("#ranking").hidden) $("#ranking").hidden = true;
    else if (ev.key === "Escape" && mapa?.inclinada) mapa.alternarVista();
  });
}

iniciar();
