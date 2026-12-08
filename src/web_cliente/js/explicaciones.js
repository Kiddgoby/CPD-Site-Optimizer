// Pone en el formulario las etiquetas llanas de textos.js, un botón «?» que
// despliega una ayuda corta y una línea que explica la opción elegida.
import { CAMPOS, OPCIONES, rotulo } from "./textos.js";

function botonAyuda(id, texto, ayuda) {
  const boton = document.createElement("button");
  boton.type = "button";
  boton.className = "ayuda";
  boton.textContent = "?";
  boton.setAttribute("aria-expanded", "false");
  boton.setAttribute("aria-controls", ayuda.id);
  boton.setAttribute("aria-label", `Qué es: ${texto}`);
  boton.title = `Qué es: ${texto}`;
  boton.addEventListener("click", () => {
    const abrir = boton.getAttribute("aria-expanded") !== "true";
    boton.setAttribute("aria-expanded", String(abrir));
    ayuda.hidden = !abrir;
  });
  return boton;
}

function parrafo(clase, texto, id) {
  const p = document.createElement("p");
  p.className = clase;
  if (id) p.id = id;
  p.textContent = texto;
  return p;
}

// Línea bajo el control que cambia con la opción elegida.
function lineaOpcion(form, nombre, control) {
  const textos = OPCIONES[nombre];
  const linea = parrafo("campo__opcion", "");
  linea.setAttribute("aria-live", "polite");
  control.after(linea);
  const actualizar = () => { linea.textContent = textos[form.elements[nombre].value] ?? ""; };
  form.addEventListener("change", (ev) => { if (ev.target.name === nombre) actualizar(); });
  actualizar();
}

export function explicarFormulario(form) {
  for (const [id, texto] of Object.entries(CAMPOS)) {
    const ayuda = parrafo("campo__ayuda", texto.ayuda, `ayuda-${id}`);
    ayuda.hidden = true;
    const radio = form.querySelector(`input[type="radio"][name="${id}"]`);
    if (radio) {
      const grupo = radio.closest("fieldset");
      const leyenda = grupo.querySelector("legend");
      leyenda.textContent = rotulo(texto);
      leyenda.append(botonAyuda(id, texto.etiqueta, ayuda));
      const segmentos = grupo.querySelector(".segmentos");
      if (OPCIONES[id]) lineaOpcion(form, id, segmentos);
      grupo.append(ayuda);
      continue;
    }
    const etiqueta = form.querySelector(`label[for="${id}"]`);
    if (!etiqueta) continue;
    const contenedor = etiqueta.parentElement;
    const titulo = document.createElement("div");
    titulo.className = "campo__titulo";
    etiqueta.replaceWith(titulo);
    etiqueta.textContent = rotulo(texto);
    titulo.append(etiqueta, botonAyuda(id, texto.etiqueta, ayuda));
    if (OPCIONES[id]) lineaOpcion(form, id, form.elements[id]);
    contenedor.append(ayuda);
  }
  form.querySelector("#mw-rango")?.setAttribute("aria-label", `${CAMPOS.mw.etiqueta} en megavatios`);
}
