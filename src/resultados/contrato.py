"""Contrato de la tabla de resultados por municipio.

Es el «idioma común» entre los modelos y la aplicación: cualquier modelo que
escriba un DataFrame con estas columnas y pase `validar()` se puede enseñar en
la vista de cliente y en el dashboard sin tocar la interfaz.

Fichero: data/gold/resultados_municipio.parquet (una fila por municipio).
Detalle y ejemplos en docs/17_tabla_resultados.md.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from config.settings import WAREHOUSE_DIR

RUTA = WAREHOUSE_DIR / "resultados_municipio.parquet"

# Criterios en los que se puntúa cada municipio (0-100, más es mejor).
# Clave -> nombre para mostrar.
CRITERIOS: dict[str, str] = {
    "energia": "Energía",
    "clima": "Refrigeración y clima",
    "agua": "Agua",
    "conectividad": "Conectividad",
    "riesgo": "Riesgo natural",
    "coste": "Suelo y coste",
}
COLUMNAS_NOTA = [f"nota_{c}" for c in CRITERIOS]

# Columna -> (tipo, descripción). El orden es el de la tabla guardada.
COLUMNAS: dict[str, tuple[str, str]] = {
    "ine": ("texto", "Código INE del municipio, 5 cifras (clave)"),
    "municipio": ("texto", "Nombre del municipio"),
    "provincia": ("texto", "Provincia"),
    "ccaa": ("texto", "Comunidad autónoma"),
    "lat": ("decimal", "Latitud del municipio (grados)"),
    "lon": ("decimal", "Longitud del municipio (grados)"),
    "fuente": ("texto", "Qué modelo o método ha calculado el índice"),
    "indice": ("decimal", "Índice de viabilidad, 0-100 (más es mejor)"),
    "puesto": ("entero", "Posición en el ranking, 1 = mejor, sin repetir"),
    **{f"nota_{c}": ("decimal", f"Nota de {n.lower()}, 0-100 (más es mejor)") for c, n in CRITERIOS.items()},
    "fortaleza": ("texto", "Criterio con la nota más alta (clave de CRITERIOS)"),
    "debilidad": ("texto", "Criterio con la nota más baja (clave de CRITERIOS)"),
    "datos_faltantes": ("entero", "Variables sin dato usadas en las notas (se imputan con la mediana)"),
}


class ResultadosInvalidos(ValueError):
    """La tabla no cumple el contrato; el mensaje lista todos los problemas."""


def validar(df: pd.DataFrame) -> pd.DataFrame:
    """Comprueba el contrato y devuelve la tabla con las columnas en orden.

    Lanza ResultadosInvalidos con la lista completa de problemas, no solo el primero,
    para que quien conecte un modelo nuevo pueda arreglarlo todo de una vez.
    """
    problemas: list[str] = []
    faltan = [c for c in COLUMNAS if c not in df.columns]
    if faltan:
        raise ResultadosInvalidos(f"Faltan columnas: {', '.join(faltan)}")

    if df.empty:
        problemas.append("la tabla está vacía")
    if not df["ine"].astype(str).str.fullmatch(r"\d{5}").all():
        problemas.append("hay códigos INE que no tienen 5 cifras")
    if df["ine"].duplicated().any():
        problemas.append(f"hay {int(df['ine'].duplicated().sum())} municipios repetidos")

    obligatorias = ["municipio", "ccaa", "lat", "lon", "fuente", "indice", "puesto", *COLUMNAS_NOTA]
    for col in obligatorias:
        n = int(df[col].isna().sum())
        if n:
            problemas.append(f"{col} tiene {n} valores vacíos")

    for col in ["indice", *COLUMNAS_NOTA]:
        fuera = ~df[col].dropna().between(0, 100)
        if fuera.any():
            problemas.append(f"{col} tiene {int(fuera.sum())} valores fuera de 0-100")

    puestos = df["puesto"].dropna()
    if puestos.duplicated().any() or set(puestos.astype(int)) != set(range(1, len(df) + 1)):
        problemas.append("puesto debe ir de 1 al número de municipios sin repetir")
    elif not _puesto_sigue_indice(df):
        problemas.append("puesto no sigue el orden del índice (un puesto mejor tiene menos índice)")

    for col in ["fortaleza", "debilidad"]:
        raras = set(df[col].dropna()) - set(CRITERIOS)
        if raras:
            problemas.append(f"{col} tiene criterios desconocidos: {sorted(raras)}")

    if not df["lat"].between(27, 44.5).all() or not df["lon"].between(-18.5, 4.6).all():
        problemas.append("hay coordenadas fuera de España")

    if problemas:
        raise ResultadosInvalidos("La tabla de resultados no cumple el contrato: " + "; ".join(problemas))

    out = df[list(COLUMNAS)].copy()
    out["ine"] = out["ine"].astype(str)
    out["puesto"] = out["puesto"].astype(int)
    out["datos_faltantes"] = out["datos_faltantes"].fillna(0).astype(int)
    return out.sort_values("puesto").reset_index(drop=True)


def _puesto_sigue_indice(df: pd.DataFrame) -> bool:
    """El índice no puede subir al bajar en el ranking (empates permitidos)."""
    ordenado = df.sort_values("puesto")["indice"].to_numpy()
    return bool((ordenado[1:] <= ordenado[:-1] + 1e-9).all())


def guardar(df: pd.DataFrame, ruta: Path = RUTA) -> Path:
    """Valida y guarda la tabla en la capa gold."""
    tabla = validar(df)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tabla.to_parquet(ruta, index=False)
    return ruta


def leer(ruta: Path = RUTA) -> pd.DataFrame:
    """Lee la tabla de resultados y comprueba que sigue cumpliendo el contrato."""
    if not ruta.exists():
        raise FileNotFoundError(
            f"No encuentro {ruta}. Genérala con `python -m src.resultados.generar`."
        )
    return validar(pd.read_parquet(ruta))
