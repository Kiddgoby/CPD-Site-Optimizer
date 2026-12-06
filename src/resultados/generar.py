"""Genera data/gold/resultados_municipio.parquet con el modelo que ya existe.

Hoy el índice sale del clasificador de viabilidad (ranking_municipios.parquet,
ver docs/07_modelo_viabilidad.md). Para conectar otro modelo basta con escribir
otra función como `desde_clasificador` que devuelva las mismas columnas y
pasarla por `contrato.guardar`.

Ejecutar desde la raíz:
    python -m src.resultados.generar
"""
from __future__ import annotations

import pandas as pd

from config.settings import WAREHOUSE_DIR
from src.resultados import contrato, criterios

FUENTE_CLASIFICADOR = "clasificador_viabilidad"


def desde_clasificador(ranking: pd.DataFrame, municipios: pd.DataFrame) -> pd.DataFrame:
    """Traduce el ranking del clasificador al formato del contrato."""
    base = municipios[["ine", "municipio", "provincia", "ccaa", "lat", "lon"]].copy()
    base["ine"] = base["ine"].astype(str)
    rk = ranking[["ine", "indice_viabilidad", "puesto"]].rename(columns={"puesto": "_puesto_modelo"})
    rk["ine"] = rk["ine"].astype(str)

    out = base.merge(rk, on="ine", how="left", validate="one_to_one")
    sin_indice = int(out["indice_viabilidad"].isna().sum())
    if sin_indice:
        raise ValueError(f"{sin_indice} municipios no tienen índice en el ranking del clasificador")

    out = out.merge(criterios.calcular(municipios), on="ine", how="left", validate="one_to_one")
    out["fuente"] = FUENTE_CLASIFICADOR
    out["indice"] = out["indice_viabilidad"].astype(float)
    # Se respeta el orden del propio modelo: su puesto sale de una puntuación más fina
    # que el índice redondeado. Ver docs/13_registro_errores.md (error E1).
    out = out.sort_values(["indice", "_puesto_modelo", "ine"], ascending=[False, True, True])
    out["puesto"] = range(1, len(out) + 1)
    return out.drop(columns=["indice_viabilidad", "_puesto_modelo"])


def run() -> pd.DataFrame:
    """Lee la capa gold, construye la tabla, la valida y la guarda."""
    ranking = pd.read_parquet(WAREHOUSE_DIR / "ranking_municipios.parquet")
    municipios = pd.read_parquet(WAREHOUSE_DIR / "dash_municipios.parquet")
    tabla = desde_clasificador(ranking, municipios)
    ruta = contrato.guardar(tabla)
    tabla = contrato.leer(ruta)
    print(f"Guardado {ruta} ({len(tabla)} municipios, fuente {FUENTE_CLASIFICADOR}).")
    print(tabla.head(10)[["puesto", "municipio", "provincia", "indice", *contrato.COLUMNAS_NOTA]].to_string(index=False))
    return tabla


if __name__ == "__main__":
    run()
