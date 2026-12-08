export async function cargarResultados() {
  const respuesta = await fetch("datos/resultados.json", { cache: "no-cache" });
  if (!respuesta.ok) throw new Error("Publica el ranking con python -m src.warehouse.export_resultados.");
  const datos = await respuesta.json();
  if (datos.version !== 1 || !Array.isArray(datos.municipios)) throw new Error("Formato de resultados incompatible.");
  return datos;
}

export function dentroDelAmbito(filas, ambito) {
  return filas.filter((fila) => !ambito || fila.ccaa === ambito);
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
