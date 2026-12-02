// Orquesta las dos fases de la vista de cliente:
// 1) proyecto: imágenes de CPD a la izquierda y formulario a la derecha;
// 2) resultado: formulario plegable, mapa grande y columna de razones.
import CONFIG_BASE from "./config.js";
import { iniciarEscenas } from "./escenas.js";
import { crearMapa } from "./mapa.js";
import { pintarPorque } from "./porque.js";
import { LUGAR } from "./ejemplo.js";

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
const FRIO = { aire: "aire exterior", agua: "refrigeración evaporativa", liquida: "refrigeración líquida" };

function leerProyecto() {
  const f = $("#proyecto");
  const num = (id, def) => { const v = Number(f.elements[id].value); return Number.isFinite(v) && v > 0 ? v : def; };
  return {
    mw: num("mw", 40),
    presupuesto: num("presupuesto", 350),
    pue: num("pue", 1.3),
    tipo: f.elements.tipo.value,
    refrigeracion: f.elements.refrigeracion.value,
  };
}

function resumir(p) {
  const fmt = (n) => n.toLocaleString("es-ES");
  $("#resumen").textContent = `CPD ${TIPOS[p.tipo]} de ${fmt(p.mw)} MW con ${FRIO[p.refrigeracion]} y ${fmt(p.presupuesto)} M€ de presupuesto.`;
  $("#proyecto").dataset.resumenCorto = `${fmt(p.mw)} MW, ${fmt(p.presupuesto)} M€`;
}

async function iniciar() {
  const config = await leerConfig();
  const escenas = iniciarEscenas({
    lienzo: $("#escenas-lienzo"), texto: $("#escenas-texto"), pasos: $("#escenas-pasos"), fotos: config.fotosCPD,
  });

  // Barra y número de potencia sincronizados.
  const rango = $("#mw-rango"), mw = $("#mw");
  rango.addEventListener("input", () => { mw.value = rango.value; });
  mw.addEventListener("input", () => { rango.value = Math.min(Number(mw.value) || 1, Number(rango.max)); });

  let mapa = null;
  let quitarPorque = () => {};
  const actualizarPorque = () => {
    const p = leerProyecto();
    resumir(p);
    quitarPorque();
    quitarPorque = pintarPorque($("#porque"), p, { alActivarCapa: (c) => mapa?.capa(c) });
  };

  $("#proyecto").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const primeraVez = cuerpo.dataset.fase !== "resultado";
    cuerpo.dataset.fase = "resultado";
    $("#resumen").hidden = false;
    $("#buscar").textContent = "Actualizar resultado";
    actualizarPorque();
    if (!primeraVez) return;
    escenas.parar();
    try {
      mapa = await crearMapa({
        contenedor: $("#mapa"), token: config.mapboxToken, lugar: LUGAR,
        alCambiarVista: (v) => {
          cuerpo.dataset.vista = v;
          $("#vista3d").textContent = v === "3d" ? "Volver al mapa" : "Ver a pie de calle";
          $("#leyenda").textContent = v === "3d" ? "Parcela propuesta en verde. Arrastra para girar la vista." : "";
        },
      });
    } catch (err) {
      $("#mapa").innerHTML = `<p class="mapa__aviso">No se ha podido cargar el mapa. Comprueba la conexión a internet y recarga la página. (${err.message})</p>`;
    }
  });

  // Cambios en el formulario con el resultado abierto: se recalculan las cifras.
  $("#proyecto").addEventListener("change", () => { if (cuerpo.dataset.fase === "resultado") actualizarPorque(); });

  // Minimizar y desplegar el formulario.
  $("#plegar").addEventListener("click", () => {
    const mini = cuerpo.dataset.rail !== "mini";
    cuerpo.dataset.rail = mini ? "mini" : "";
    $("#plegar").setAttribute("aria-expanded", String(!mini));
    $("#plegar").title = mini ? "Desplegar el formulario" : "Minimizar el formulario";
    setTimeout(() => mapa?.redimensionar(), 650);
  });

  // Comunidad o municipio pintado en verde.
  document.querySelectorAll(".conmutador button").forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll(".conmutador button").forEach((o) => o.setAttribute("aria-checked", String(o === b)));
    mapa?.zona(b.dataset.zona);
  }));

  $("#vista3d").addEventListener("click", () => (mapa?.vista === "3d" ? mapa.salir3d() : mapa?.entrar3d()));
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && mapa?.vista === "3d") mapa.salir3d(); });
}

iniciar();
