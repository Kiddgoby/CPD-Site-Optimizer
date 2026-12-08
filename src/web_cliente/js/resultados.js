export async function cargarResultados() {
  const respuesta = await fetch("datos/resultados.json", { cache: "no-cache" });
  if (!respuesta.ok) throw new Error("Publica el ranking con python -m src.warehouse.export_resultados.");
  const datos = await respuesta.json();
  if (datos.version !== 1 || !Array.isArray(datos.municipios)) throw new Error("Formato de resultados incompatible.");
  return datos;
}

export async function consultarEscenario(proyecto) {
  const respuesta = await fetch("api/escenario", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(proyecto),
  });
  if (!respuesta.headers.get("Content-Type")?.includes("application/json")) {
    throw new Error("Arranca la vista con python -m src.web_cliente.servidor.");
  }
  const datos = await respuesta.json();
  if (!respuesta.ok) throw new Error(datos.error);
  return datos;
}

export function cerca(fila, puntos, radio = 50) {
  if (fila.lat == null || fila.lon == null) return [];
  const rad = Math.PI / 180;
  return puntos.filter((punto) => {
    const a = Math.sin((punto.lat - fila.lat) * rad / 2) ** 2
      + Math.cos(fila.lat * rad) * Math.cos(punto.lat * rad) * Math.sin((punto.lon - fila.lon) * rad / 2) ** 2;
    return 12742 * Math.asin(Math.sqrt(Math.min(1, a))) <= radio;
  });
}
