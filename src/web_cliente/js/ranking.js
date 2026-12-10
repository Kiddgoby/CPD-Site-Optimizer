import { LOCALE } from "./idioma.js";
// Ranking de los mejores sitios para el proyecto del usuario.
// Ordena con la fórmula de viabilidad (src/models/viabilidad.py): primero los
// «viables», luego «con condiciones» y al final «no viables»; dentro de cada
// grupo, por nota global. La nota global es un percentil redondeado y arriba hay
// empates en 100,0: se desempatan con la nota bruta (sin redondear) y, solo si
// también coincide, con el código INE. Al pulsar una fila se abre ese municipio en el mapa.

const ORDEN = { "viable": 0, "viable con condiciones": 1, "no viable": 2 };
const CLASE = { "viable": "viable", "viable con condiciones": "condiciones", "no viable": "no-viable" };
const numero = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });
const decimal = new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const escapar = (valor) => String(valor ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const veredicto = (m) => m.viabilidad?.veredicto ?? "sin veredicto";
const nota = (m) => m.viabilidad?.nota_global ?? m.indice_base ?? m.indice ?? null;
const bruta = (m) => m.viabilidad?.nota_bruta ?? m.formula?.nota_bruta ?? null;

export function ordenar(municipios) {
  return [...municipios].sort((a, b) =>
    (ORDEN[veredicto(a)] ?? 3) - (ORDEN[veredicto(b)] ?? 3)
    || (nota(b) ?? -1) - (nota(a) ?? -1)
    || (bruta(b) ?? -1) - (bruta(a) ?? -1)
    || String(a.ine).localeCompare(String(b.ine)));
}

export function pintarRanking(contenedor, consulta, { alSeleccionar, alCerrar }) {
  const todos = ordenar(consulta.municipios);
  const comunidades = [...new Set(todos.map((m) => m.ccaa).filter(Boolean))].sort((a, b) => a.localeCompare(b, "es"));
  const cuenta = (v) => todos.filter((m) => veredicto(m) === v).length;
  const estado = { ver: "viable", ccaa: "", cuantos: 25 };

  contenedor.innerHTML = `
    <header class="ranking__cabeza">
      <div>
        <h2>Mejores sitios para tu proyecto</h2>
        <p>Ordenados con la fórmula de viabilidad: primero los viables y, dentro de cada grupo, por nota global
        (0-100: «mejor que el X % de los municipios»).</p>
      </div>
      <button type="button" class="ranking__cerrar" aria-label="Cerrar el ranking">×</button>
    </header>
    <div class="ranking__resumen">
      <span class="sello sello--viable">${numero.format(cuenta("viable"))} viables</span>
      <span class="sello sello--condiciones">${numero.format(cuenta("viable con condiciones"))} con condiciones</span>
      <span class="sello sello--no-viable">${numero.format(cuenta("no viable"))} no viables</span>
    </div>
    <div class="ranking__filtros">
      <label>Mostrar
        <select data-filtro="ver">
          <option value="viable">Solo viables</option>
          <option value="condiciones">Viables y con condiciones</option>
          <option value="todos">Todos</option>
        </select></label>
      <label>Comunidad
        <select data-filtro="ccaa"><option value="">Toda España</option>
          ${comunidades.map((c) => `<option>${escapar(c)}</option>`).join("")}</select></label>
      <label>Cuántos
        <select data-filtro="cuantos"><option>10</option><option selected>25</option><option>50</option><option>100</option></select></label>
    </div>
    <ol class="ranking__lista"></ol>`;

  const lista = contenedor.querySelector(".ranking__lista");
  function pintar() {
    const permitidos = estado.ver === "viable" ? ["viable"]
      : estado.ver === "condiciones" ? ["viable", "viable con condiciones"] : null;
    const filas = todos.filter((m) => (!permitidos || permitidos.includes(veredicto(m)))
      && (!estado.ccaa || m.ccaa === estado.ccaa)).slice(0, estado.cuantos);
    lista.innerHTML = filas.length ? filas.map((m, i) => {
      const v = veredicto(m);
      // En los viables el motivo siempre es el mismo; se enseña solo lo que falla.
      const motivo = v === "viable" ? "" : (m.viabilidad?.motivos ?? []).join(" · ");
      return `<li><button type="button" class="ranking__fila" data-ine="${escapar(m.ine)}">
        <span class="ranking__puesto">${i + 1}</span>
        <span class="ranking__lugar"><b>${escapar(m.municipio)}</b><small>${m.provincia && m.provincia !== m.ccaa ? `${escapar(m.provincia)} · ` : ""}${escapar(m.ccaa)}</small></span>
        <span class="ranking__nota">${nota(m) == null ? "–" : decimal.format(nota(m))}</span>
        <span class="sello sello--${CLASE[v] ?? "sin"}">${escapar(v)}</span>
        ${motivo ? `<small class="ranking__motivo">${escapar(motivo)}</small>` : ""}
      </button></li>`;
    }).join("") : `<li class="ranking__vacio">Ningún municipio con este filtro. Prueba con «Viables y con condiciones»
      o cambia la potencia o la refrigeración del proyecto.</li>`;
  }

  let activo = null;
  const marcar = (ine) => {
    activo = ine;
    lista.querySelectorAll(".ranking__fila").forEach((f) => f.setAttribute("aria-current", String(f.dataset.ine === ine)));
  };
  contenedor.querySelectorAll("[data-filtro]").forEach((sel) => sel.addEventListener("change", () => {
    const clave = sel.dataset.filtro;
    estado[clave] = clave === "cuantos" ? Number(sel.value) : sel.value;
    pintar();
    // Al cambiar de comunidad o de veredicto se abre el primero de la lista filtrada.
    const primera = lista.querySelector(".ranking__fila");
    if (primera && clave !== "cuantos") alSeleccionar(primera.dataset.ine);
    else marcar(activo);
    lista.scrollTop = 0;
  }));
  lista.addEventListener("click", (ev) => {
    const fila = ev.target.closest(".ranking__fila");
    if (fila) alSeleccionar(fila.dataset.ine);
  });
  contenedor.querySelector(".ranking__cerrar").addEventListener("click", alCerrar);
  // Si no hay ningún viable, se enseñan también los que tienen condiciones.
  if (!cuenta("viable")) {
    estado.ver = "condiciones";
    contenedor.querySelector('[data-filtro="ver"]').value = "condiciones";
  }
  pintar();
  return { marcar };
}
