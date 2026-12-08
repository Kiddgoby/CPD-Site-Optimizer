// Idioma (español / inglés) y modo oscuro de la vista de cliente.
// La web se escribe en español; en inglés se traduce el texto ya pintado
// (también el que llega del servidor) con el diccionario de ingles.js.
import { FRASES, MESES, PATRONES, SUSTITUCIONES, TROZOS } from "./ingles.js";

const leer = (clave) => { try { return localStorage.getItem(clave); } catch { return null; } };
const guardar = (clave, valor) => { try { localStorage.setItem(clave, valor); } catch { /* sin almacenamiento */ } };

export const IDIOMA = leer("cpd-idioma") === "en" ? "en" : "es";
export const LOCALE = IDIOMA === "en" ? "en-GB" : "es-ES";

// --- Traducción ---
const ATRIBUTOS = ["aria-label", "title", "placeholder", "alt"];

// Trozo suelto dentro de una frase: nombre de opción, origen de un dato, unidades…
function trozo(t) {
  if (FRASES.has(t)) return FRASES.get(t);
  if (TROZOS.has(t)) return TROZOS.get(t);
  let fuera = t;
  for (const [rx, sust] of SUSTITUCIONES) fuera = fuera.replace(rx, sust);
  return fuera;
}

function traducirLimpio(limpio) {
  const directa = FRASES.get(limpio);
  if (directa != null) return directa;
  // Meses de los gráficos: «ene», «ene 2027: 1,2 M€».
  const mes = limpio.match(/^(ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic)\b(.*)$/);
  if (mes) return MESES[mes[1]] + mes[2];
  for (const [patron, plantilla, tipos] of PATRONES) {
    const m = limpio.match(patron);
    if (!m) continue;
    return plantilla.replace(/\{(\d+)\}/g, (_, i) => (tipos[i - 1] === "t" ? trozo(m[i]) : m[i]));
  }
  // Varias frases seguidas (p. ej. varios errores del formulario): se traducen una a una.
  const frases = limpio.split(/(?<=\.)\s+/);
  if (frases && frases.length > 1) {
    const partes = frases.map((f) => f.trim()).filter(Boolean).map((f) => traducirLimpio(f));
    if (partes.every((p) => p != null)) return partes.join(" ");
  }
  // Sin frase conocida: al menos los trozos sueltos (unidades, orígenes).
  const suelto = trozo(limpio);
  return suelto !== limpio ? suelto : null;
}

export function traducir(texto) {
  if (IDIOMA !== "en" || !texto) return texto;
  const limpio = texto.trim().replace(/\s+/g, " ");
  if (!limpio || !/[A-Za-zÁÉÍÓÚáéíóúñÑ]/.test(limpio)) return texto;
  const fuera = traducirLimpio(limpio);
  if (fuera == null) return texto;
  const inicio = texto.match(/^\s*/)[0], fin = texto.match(/\s*$/)[0];
  return inicio + fuera + fin;
}

function traducirNodo(raiz) {
  if (raiz.nodeType === Node.TEXT_NODE) {
    const t = traducir(raiz.nodeValue);
    if (t !== raiz.nodeValue) raiz.nodeValue = t;
    return;
  }
  if (raiz.nodeType !== Node.ELEMENT_NODE) return;
  const elementos = [raiz, ...raiz.querySelectorAll("*")];
  for (const el of elementos) {
    if (el.tagName === "SCRIPT" || el.tagName === "STYLE") continue;
    for (const a of ATRIBUTOS) {
      const v = el.getAttribute(a);
      if (v) { const t = traducir(v); if (t !== v) el.setAttribute(a, t); }
    }
    for (const hijo of el.childNodes) {
      if (hijo.nodeType === Node.TEXT_NODE) {
        const t = traducir(hijo.nodeValue);
        if (t !== hijo.nodeValue) hijo.nodeValue = t;
      }
    }
  }
}

export function iniciarIdioma() {
  document.documentElement.lang = IDIOMA;
  if (IDIOMA !== "en") return;
  document.title = traducir(document.title);
  traducirNodo(document.body);
  new MutationObserver((cambios) => {
    for (const c of cambios) {
      if (c.type === "characterData") traducirNodo(c.target);
      else if (c.type === "attributes") traducirNodo(c.target);
      else c.addedNodes.forEach(traducirNodo);
    }
  }).observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATRIBUTOS });
}

export function cambiarIdioma() {
  guardar("cpd-idioma", IDIOMA === "en" ? "es" : "en");
}

// --- Tema ---
export function temaActual() { return document.documentElement.dataset.tema === "oscuro" ? "oscuro" : "claro"; }
export function cambiarTema() {
  const nuevo = temaActual() === "oscuro" ? "claro" : "oscuro";
  document.documentElement.dataset.tema = nuevo;
  guardar("cpd-tema", nuevo);
  return nuevo;
}
