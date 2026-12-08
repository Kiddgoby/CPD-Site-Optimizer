// Idioma (español / inglés) y modo oscuro de la vista de cliente.
// La web se escribe en español; en inglés se traduce el texto ya pintado
// (también el que llega del servidor) con el diccionario de ingles.js.
import { FRASES, PATRONES } from "./ingles.js";

const leer = (clave) => { try { return localStorage.getItem(clave); } catch { return null; } };
const guardar = (clave, valor) => { try { localStorage.setItem(clave, valor); } catch { /* sin almacenamiento */ } };

export const IDIOMA = leer("cpd-idioma") === "en" ? "en" : "es";
export const LOCALE = IDIOMA === "en" ? "en-GB" : "es-ES";

// --- Traducción ---
const ATRIBUTOS = ["aria-label", "title", "placeholder", "alt"];

export function traducir(texto) {
  if (IDIOMA !== "en" || !texto) return texto;
  const limpio = texto.trim().replace(/\s+/g, " ");
  if (!limpio || !/[A-Za-zÁÉÍÓÚáéíóúñÑ]/.test(limpio)) return texto;
  let fuera = FRASES.get(limpio);
  if (fuera == null) {
    for (const [patron, sustituto] of PATRONES) {
      if (patron.test(limpio)) { fuera = limpio.replace(patron, sustituto); break; }
    }
  }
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
    if (el.dataset?.resumenCorto) { /* cifras, no se traduce */ }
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
