"""Preparación de datos para los gráficos del dashboard.

Funciones puras: reciben DataFrames y devuelven los datos o la configuración
que usan st.bar_chart, st.scatter_chart y st.echarts_chart. Así se pueden
probar sin levantar la interfaz.
"""
from __future__ import annotations

import pandas as pd


def etiqueta_cpd(serie: pd.Series) -> pd.Series:
    """Convierte la etiqueta booleana en un texto legible para leyendas."""
    return serie.map({True: "Con CPD operativo", False: "Sin CPD operativo"})


def media_por_ccaa(df: pd.DataFrame, columna: str) -> pd.DataFrame:
    """Media de una variable por comunidad, de mayor a menor."""
    resumen = df.groupby("ccaa")[columna].mean().dropna().sort_values(ascending=False)
    return resumen.reset_index()


def cajas_por_ccaa(df: pd.DataFrame, columna: str) -> tuple[list[str], list[list[float]]]:
    """Cuartiles (mín, Q1, mediana, Q3, máx) por comunidad para un gráfico de cajas."""
    categorias: list[str] = []
    cajas: list[list[float]] = []
    for ccaa, grupo in df.groupby("ccaa")[columna]:
        valores = grupo.dropna()
        if valores.empty:
            continue
        categorias.append(str(ccaa))
        cajas.append([
            float(valores.min()),
            float(valores.quantile(0.25)),
            float(valores.median()),
            float(valores.quantile(0.75)),
            float(valores.max()),
        ])
    return categorias, cajas


def mejores_municipios(df: pd.DataFrame, columna: str, n: int = 15) -> pd.Series:
    """Los n municipios con valor más alto de la variable, indexados por nombre."""
    datos = df.dropna(subset=[columna])
    return datos.nlargest(n, columna).set_index("municipio")[columna]


def correlaciones(df: pd.DataFrame, columnas: list[str]) -> pd.DataFrame:
    """Matriz de correlación de Spearman (no exige normalidad ni relación lineal)."""
    return df[columnas].corr(method="spearman")


def puntos_mapa_calor(matriz: pd.DataFrame) -> tuple[list[str], list[list[float | int]]]:
    """Etiquetas y puntos [columna, fila, valor] para un mapa de calor de ECharts."""
    columnas = [str(c) for c in matriz.columns]
    puntos: list[list[float | int]] = []
    for fila in range(len(columnas)):
        for columna in range(len(columnas)):
            valor = matriz.iat[fila, columna]
            if pd.notna(valor):
                puntos.append([columna, fila, round(float(valor), 2)])
    return columnas, puntos


def reparto_estados(cpd: pd.DataFrame) -> list[dict[str, float | str]]:
    """Número de centros de datos por estado, en formato de gráfico circular."""
    conteo = cpd["estado"].value_counts()
    return [{"name": str(estado), "value": int(n)} for estado, n in conteo.items()]
