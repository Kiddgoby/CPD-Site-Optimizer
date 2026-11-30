"""
Dataset de los CPD de España con sus características y las de su entorno.

Una fila por CPD (silver/cpd_espana: Observatorio de Data Centers, PeeringDB y OSM) con:
1. Atributos propios: operador, nombre, tipo, estado (y estado_grupo), potencia IT
   (MW), coordenadas y su precisión, redes e IXP de PeeringDB, fuente y URL.
2. Variables del punto (calculadas con las coordenadas de todos los CPD):
   dist_cpd_mas_cercano_km, n_cpd_10km, n_cpd_50km, mw_cpd_operativos_50km
   (sin contar el propio CPD).
3. Variables de su municipio: todas las tablas silver municipio_* (energía, clima
   actual y de 30 años, agua, riesgos, conectividad, entorno, demografía,
   empresas...) unidas por código INE, más la población del último año.
4. Variables de su comunidad autónoma: CO2 por MWh y % de generación sin emisiones
   del último año (silver/ree_co2_ccaa).

Ojo para modelos: las variables de competencia (CPD cercanos) describen la
presencia de CPD y tienen fuga respecto a la etiqueta del clasificador; este
dataset es descriptivo (perfil de dónde están los CPD), no de entrenamiento.

Salidas:
- data/gold/cpd_caracteristicas.parquet
- data/gold/cpd_caracteristicas.csv (separador ';' y coma decimal, para Excel en español)
- docs/05_dataset_cpd.md: diccionario de variables (origen, tipo y % de valores)

Uso: python -m src.warehouse.cpd_caracteristicas
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

from config.settings import PROCESSED_DIR, ROOT_DIR, WAREHOUSE_DIR
from src.etl.common import logged_etl
from src.etl.geo import distancias_km
from src.ingest.common import DataValidationError, log

CPD = PROCESSED_DIR / "cpd_espana.parquet"
GEOGRAFIA = PROCESSED_DIR / "municipio_geografia.parquet"
POBLACION = PROCESSED_DIR / "municipio_poblacion_serie.parquet"
CO2 = PROCESSED_DIR / "ree_co2_ccaa.parquet"
OUT_PARQUET = WAREHOUSE_DIR / "cpd_caracteristicas.parquet"
OUT_CSV = WAREHOUSE_DIR / "cpd_caracteristicas.csv"
OUT_DOC = ROOT_DIR / "docs" / "05_dataset_cpd.md"
# Tablas municipales que no se unen tal cual (geografía ya va aparte; la serie de
# población tiene varias filas por municipio y se resume en una columna).
EXCLUIDAS = {"municipio_geografia", "municipio_poblacion_serie"}
OPERATIVOS = {"operativo", "operativo_sin_verificar"}

DESCRIPCIONES = {
    "id_cpd": "Identificador: fuente:id_fuente",
    "fuente": "Origen del registro (observatorio, peeringdb, osm)",
    "operador": "Empresa operadora", "nombre": "Nombre del CPD",
    "tipo": "Tipo (colocation, hiperescala, on_premise...)",
    "estado": "Estado declarado por la fuente",
    "estado_grupo": "operativo / en_construccion / planificado",
    "potencia_it_mw": "Potencia IT en MW (si la fuente la publica)",
    "lat": "Latitud del CPD", "lon": "Longitud del CPD",
    "precision_geo": "Precisión de las coordenadas (exact_address, locality...)",
    "redes_peeringdb": "Redes presentes según PeeringDB", "ixp_peeringdb": "IXP conectados según PeeringDB",
    "ine": "Código INE del municipio", "municipio": "Municipio", "provincia": "Provincia",
    "ccaa": "Comunidad autónoma",
    "dist_cpd_mas_cercano_km": "Distancia al otro CPD más cercano (km)",
    "n_cpd_10km": "Otros CPD a menos de 10 km", "n_cpd_50km": "Otros CPD a menos de 50 km",
    "mw_cpd_operativos_50km": "MW IT de otros CPD operativos a menos de 50 km",
    "poblacion_municipio": "Población del municipio (último año del padrón)",
    "co2_kg_mwh_ccaa": "kg de CO2 por MWh generado en la CCAA (último año)",
    "pct_generacion_sin_emisiones_ccaa": "% de la generación de la CCAA sin emisiones (último año)",
}


def estado_grupo(estado: pd.Series) -> pd.Series:
    e = estado.astype("string").str.lower()
    return pd.Series(np.select([e.isin(OPERATIVOS), e == "en_construccion", e == "planificado"],
                               ["operativo", "en_construccion", "planificado"], "otro"),
                     index=estado.index)


def vecinos_cpd(cpd: pd.DataFrame) -> pd.DataFrame:
    """Distancias entre CPD (sin contarse a sí mismos); NaN si no hay coordenadas."""
    ok = cpd[["lat", "lon"]].notna().all(axis=1).to_numpy()
    out = pd.DataFrame(index=cpd.index, columns=["dist_cpd_mas_cercano_km", "n_cpd_10km",
                                                 "n_cpd_50km", "mw_cpd_operativos_50km"], dtype=float)
    sub = cpd[ok]
    d = distancias_km(sub["lat"], sub["lon"], sub["lat"], sub["lon"])
    np.fill_diagonal(d, np.inf)
    mw = np.where(sub["estado"].isin(OPERATIVOS), sub["potencia_it_mw"].fillna(0), 0.0)
    out.loc[ok, "dist_cpd_mas_cercano_km"] = np.round(d.min(axis=1), 2)
    out.loc[ok, "n_cpd_10km"] = (d < 10).sum(axis=1)
    out.loc[ok, "n_cpd_50km"] = (d < 50).sum(axis=1)
    out.loc[ok, "mw_cpd_operativos_50km"] = np.round((d < 50) @ mw, 2)
    for col in ("n_cpd_10km", "n_cpd_50km"):
        out[col] = out[col].astype("Int64")
    return out


def construir() -> tuple[pd.DataFrame, dict[str, str]]:
    cpd = pd.read_parquet(CPD)
    cpd["ine"] = cpd["ine"].astype("string")
    cpd.insert(0, "id_cpd", cpd["fuente"].astype(str) + ":" + cpd["id_fuente"].astype(str))
    if cpd["id_cpd"].duplicated().any():
        raise DataValidationError("cpd_caracteristicas: id_cpd duplicado")
    cpd["estado_grupo"] = estado_grupo(cpd["estado"])
    cpd = cpd.drop(columns=["municipio", "ccaa", "metodo_municipio", "ubicacion"], errors="ignore")
    origen = {c: "cpd_espana" for c in cpd.columns}

    geo = pd.read_parquet(GEOGRAFIA, columns=["ine", "municipio", "provincia", "cod_ccaa", "ccaa"])
    geo["ine"] = geo["ine"].astype("string")
    df = cpd.merge(geo, on="ine", how="left", validate="many_to_one")
    origen.update({c: "municipio_geografia" for c in geo.columns if c != "ine"})

    vec = vecinos_cpd(df)
    df = pd.concat([df, vec], axis=1)
    origen.update({c: "calculada (coordenadas de los CPD)" for c in vec.columns})

    if POBLACION.exists():
        pob = pd.read_parquet(POBLACION)
        ultimo = pob[pob["anio"] == pob["anio"].max()][["ine", "poblacion"]]
        df = df.merge(ultimo.rename(columns={"poblacion": "poblacion_municipio"})
                      .assign(ine=lambda t: t["ine"].astype("string")), on="ine", how="left")
        origen["poblacion_municipio"] = "municipio_poblacion_serie"

    for path in sorted(PROCESSED_DIR.glob("municipio_*.parquet")):
        tabla = path.stem
        if tabla in EXCLUIDAS:
            continue
        t = pd.read_parquet(path)
        t["ine"] = t["ine"].astype("string")
        if t["ine"].duplicated().any():
            log.warning("cpd_caracteristicas: %s tiene INE duplicados; se omite", tabla)
            continue
        nuevas = [c for c in t.columns if c != "ine" and c not in df.columns]
        repetidas = [c for c in t.columns if c != "ine" and c in df.columns]
        if repetidas:
            log.info("%s: columnas ya presentes, se omiten: %s", tabla, repetidas)
        df = df.merge(t[["ine"] + nuevas], on="ine", how="left", validate="many_to_one")
        origen.update({c: tabla for c in nuevas})

    if CO2.exists():
        co2 = pd.read_parquet(CO2)
        co2 = co2[co2["anio"] == co2["anio"].max()]
        co2 = co2[["cod_ccaa", "factor_kgco2_mwh", "pct_generacion_sin_emisiones"]].rename(columns={
            "factor_kgco2_mwh": "co2_kg_mwh_ccaa",
            "pct_generacion_sin_emisiones": "pct_generacion_sin_emisiones_ccaa"})
        df = df.merge(co2, on="cod_ccaa", how="left", validate="many_to_one")
        origen.update({c: "ree_co2_ccaa" for c in co2.columns if c != "cod_ccaa"})

    if len(df) != len(cpd):
        raise DataValidationError(f"cpd_caracteristicas: {len(cpd)} CPD -> {len(df)} filas")
    return df, origen


def _escribir_atomico(df: pd.DataFrame) -> None:
    OUT_PARQUET.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT_PARQUET.with_name(OUT_PARQUET.name + ".tmp")
    df.to_parquet(tmp, index=False)
    check = pd.read_parquet(tmp)
    if len(check) != len(df) or list(check.columns) != list(df.columns):
        tmp.unlink(missing_ok=True)
        raise DataValidationError("cpd_caracteristicas: el Parquet no se ha escrito bien")
    os.replace(tmp, OUT_PARQUET)
    tmp_csv = OUT_CSV.with_name(OUT_CSV.name + ".tmp")
    df.to_csv(tmp_csv, sep=";", decimal=",", index=False, encoding="utf-8-sig")
    os.replace(tmp_csv, OUT_CSV)


def diccionario(df: pd.DataFrame, origen: dict[str, str]) -> str:
    lineas = [
        "# 05 · Dataset de CPD de España (`cpd_caracteristicas`)", "",
        "Una fila por CPD con sus características y las variables de su municipio y su "
        "comunidad autónoma. Lo genera `python -m src.warehouse.cpd_caracteristicas` "
        "(lee solo silver) en `data/gold/cpd_caracteristicas.parquet` y `.csv` "
        "(separador `;`, coma decimal).", "",
        f"- CPD: **{len(df)}** · variables: **{df.shape[1]}**",
        "- Por estado: " + ", ".join(f"{k} {v}" for k, v in df["estado_grupo"].value_counts().items()),
        "- Por tipo: " + ", ".join(f"{k} {v}" for k, v in df["tipo"].fillna("desconocido").value_counts().items()),
        f"- Con potencia IT publicada: {int(df['potencia_it_mw'].notna().sum())} "
        f"({df['potencia_it_mw'].notna().mean():.0%}); suma {df['potencia_it_mw'].sum():,.0f} MW",
        "", "> Las variables de competencia (CPD cercanos) tienen fuga respecto a la etiqueta "
        "del clasificador: el dataset es descriptivo, no de entrenamiento.", "",
        "| Variable | Origen | Tipo | % con valor | Descripción |", "|---|---|---|---:|---|",
    ]
    for c in df.columns:
        lineas.append(f"| `{c}` | {origen.get(c, '')} | {df[c].dtype} | "
                      f"{100 * df[c].notna().mean():.0f} | {DESCRIPCIONES.get(c, '')} |")
    lineas += ["", "Las variables municipales están descritas en el docstring de cada ETL "
               "(`src/etl/<tabla>.py`) y en [01_origen_datos.md](01_origen_datos.md)."]
    return "\n".join(lineas) + "\n"


@logged_etl("cpd_caracteristicas", "silver", [PROCESSED_DIR], [OUT_PARQUET])
def run() -> None:
    df, origen = construir()
    _escribir_atomico(df)
    OUT_DOC.write_text(diccionario(df, origen), encoding="utf-8")
    log.info("cpd_caracteristicas: %d CPD x %d variables -> %s", len(df), df.shape[1],
             Path(OUT_PARQUET).relative_to(ROOT_DIR))


if __name__ == "__main__":
    run()
