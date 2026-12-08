"""Formato común de las previsiones que lee el simulador.

Cualquier modelo de previsión (el que elija el grupo tras la prueba común) se
conecta escribiendo, para cada serie, una tabla con estas columnas en
data/gold/prevision_<clave>.parquet:

    ambito  comunidad autónoma, con el nombre exacto de dash_municipios.ccaa,
            o «España» si la previsión solo es nacional
    mes     primer día del mes (fecha)
    valor   previsión central (p50)
    p10     límite bajo de la banda (opcional, puede estar vacío)
    p90     límite alto de la banda (opcional, puede estar vacío)
    origen  texto corto con el modelo o método que la ha calculado

El simulador busca primero la comunidad del municipio y, si no está, «España».
Si no hay doce meses seguidos válidos, usa el histórico. Detalle en
docs/19_previsiones_por_comunidad.md.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

NACIONAL = "España"
# clave -> unidad; las claves y unidades son las que espera src/models/escenarios.py
SERIES: dict[str, str] = {
    "precio_electricidad": "€/MWh",
    "factor_emision": "kg CO2/MWh",
}
COLUMNAS = ["ambito", "mes", "valor", "p10", "p90", "origen"]


class PrevisionInvalida(ValueError):
    """La tabla no cumple el formato; el mensaje lista todos los problemas."""


def ruta(clave: str, gold: Path) -> Path:
    if clave not in SERIES:
        raise KeyError(f"Serie desconocida: {clave}. Válidas: {', '.join(SERIES)}")
    return gold / f"prevision_{clave}.parquet"


def validar(df: pd.DataFrame, comunidades: set[str] | None = None) -> pd.DataFrame:
    """Comprueba el formato y devuelve la tabla ordenada por ámbito y mes."""
    tabla = df.copy()
    for opcional in ("p10", "p90"):
        if opcional not in tabla:
            tabla[opcional] = np.nan
    faltan = [c for c in COLUMNAS if c not in tabla]
    if faltan:
        raise PrevisionInvalida(f"Faltan columnas: {', '.join(faltan)}")
    problemas: list[str] = []
    if tabla.empty:
        problemas.append("la tabla está vacía")
    tabla["mes"] = pd.to_datetime(tabla["mes"]).dt.to_period("M").dt.to_timestamp()
    for col in ("ambito", "mes", "valor", "origen"):
        if tabla[col].isna().any():
            problemas.append(f"{col} tiene valores vacíos")
    if comunidades is not None:
        raros = set(tabla["ambito"].dropna()) - set(comunidades) - {NACIONAL}
        if raros:
            problemas.append(f"ámbitos que no son comunidades de Gold: {sorted(raros)}")
    if tabla.duplicated(["ambito", "mes"]).any():
        problemas.append("hay meses repetidos dentro de un mismo ámbito")
    numeros = tabla[["valor", "p10", "p90"]].astype(float)
    if not np.isfinite(numeros["valor"].dropna()).all() or (numeros["valor"] < 0).any():
        problemas.append("valor debe ser un número finito y no negativo")
    con_banda = numeros.dropna()
    if ((con_banda["p10"] > con_banda["valor"] + 1e-9) | (con_banda["valor"] > con_banda["p90"] + 1e-9)).any():
        problemas.append("la banda debe cumplir p10 ≤ valor ≤ p90")
    for ambito, filas in tabla.groupby("ambito"):
        meses = filas["mes"].sort_values().dt.to_period("M")
        if len(meses) < 12 or (meses.diff().dropna().map(lambda d: d.n) != 1).any():
            problemas.append(f"{ambito}: hacen falta al menos doce meses seguidos")
    if problemas:
        raise PrevisionInvalida("La previsión no cumple el formato: " + "; ".join(problemas))
    tabla[["valor", "p10", "p90"]] = numeros
    return tabla[COLUMNAS].sort_values(["ambito", "mes"]).reset_index(drop=True)


def guardar(df: pd.DataFrame, clave: str, gold: Path, comunidades: set[str] | None = None) -> Path:
    """Valida y escribe data/gold/prevision_<clave>.parquet."""
    destino = ruta(clave, gold)
    tabla = validar(df, comunidades)
    destino.parent.mkdir(parents=True, exist_ok=True)
    tabla.to_parquet(destino, index=False)
    return destino
