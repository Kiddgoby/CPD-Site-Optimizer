"""
Envejecimiento, nivel educativo y tejido empresarial por municipio (INE).

Entrada: data/bronze/ine_extra/ (CSV del INE ya filtrados en la ingesta):
- padron_edad/*.csv: población por municipio y edad quinquenal, 2015-2022.
- educacion/censo_66620_mun500.csv y censo_66623_mun50_500.csv: población de
  15 y más años por nivel de estudios (Censo anual 2021-2024).
- dirce/empresas_municipio_4721.csv: empresas activas por municipio y grupo CNAE.

Limpieza: números con punto de miles ("2.503") -> 2503; celdas vacías o con
secreto estadístico -> nulo; código INE = 5 primeros caracteres del municipio.
Todas las salidas tienen los 8.135 municipios de la geografía (nulos donde el
INE no publica: < 50 hab. en educación, desglose sectorial en municipios pequeños).

Salidas (data/silver/):
- municipio_envejecimiento.parquet: anio_padron_edad, poblacion_padron,
  pct_menores_15, pct_65_mas, pct_80_mas, indice_envejecimiento (65+ / <15 x 100),
  pct_65_mas_2015, var_pct_65_mas_pp (puntos desde 2015).
- municipio_educacion.parquet: anio_censo, poblacion_15_mas,
  pct_estudios_superiores, pct_secundaria_2a_etapa, pct_secundaria_1a_etapa,
  pct_primaria_o_inferior.
- municipio_empresas.parquet: anio_dirce, empresas_total, empresas_por_1000_hab,
  empresas_industria, empresas_tic (CNAE J), pct_empresas_industria,
  pct_empresas_tic, var_empresas_5a_pct.

Uso: python -m src.etl.demografia_empresas
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from config.settings import PROCESSED_DIR, RAW_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.ingest.common import DataValidationError, log

ENTRADA = RAW_DIR / "ine_extra"
PADRON = ENTRADA / "padron_edad"
EDU_500 = ENTRADA / "educacion" / "censo_66620_mun500.csv"
EDU_50 = ENTRADA / "educacion" / "censo_66623_mun50_500.csv"
DIRCE = ENTRADA / "dirce" / "empresas_municipio_4721.csv"
GEOGRAFIA = PROCESSED_DIR / "municipio_geografia.parquet"
POBLACION = PROCESSED_DIR / "municipio_poblacion_serie.parquet"
OUT_ENV = PROCESSED_DIR / "municipio_envejecimiento.parquet"
OUT_EDU = PROCESSED_DIR / "municipio_educacion.parquet"
OUT_EMP = PROCESSED_DIR / "municipio_empresas.parquet"

NIVELES = {
    "Educación superior": "superiores",
    "Segunda etapa de Educación Secundaria y Educación Postsecundaria no Superior": "secundaria_2a_etapa",
    "Primera etapa de Educación Secundaria y similar": "secundaria_1a_etapa",
    "Educación primaria e inferior": "primaria_o_inferior",
}


def numero(serie: pd.Series) -> pd.Series:
    """'2.503' -> 2503.0; '1.234,5' -> 1234.5; vacío o '..' -> NaN."""
    s = serie.astype("string").str.strip().str.replace(".", "", regex=False)
    return pd.to_numeric(s.str.replace(",", ".", regex=False), errors="coerce")


def codigo_ine(serie: pd.Series) -> pd.Series:
    return serie.astype("string").str.extract(r"^(\d{5})", expand=False)


def anio(serie: pd.Series) -> pd.Series:
    return pd.to_numeric(serie.astype("string").str.extract(r"(\d{4})\s*$", expand=False),
                         errors="coerce").astype("Int64")


def edad_inicio(grupo: str) -> float:
    """'De 65 a 69 años' -> 65; '100 y más años' -> 100; 'Todas las edades' -> NaN."""
    m = re.match(r"(?:De )?(\d+)", str(grupo))
    return float(m.group(1)) if m else np.nan


def _por_ine(geo: pd.DataFrame, datos: pd.DataFrame) -> pd.DataFrame:
    if datos["ine"].duplicated().any():
        raise DataValidationError("Códigos INE duplicados en la salida")
    return geo[["ine"]].merge(datos, on="ine", how="left")


def envejecimiento(geo: pd.DataFrame) -> pd.DataFrame:
    partes = []
    for f in sorted(PADRON.glob("*.csv")):
        t = pd.read_csv(f, sep=";", dtype=str)
        col_mun = next(c for c in t.columns if c.startswith("Municipio"))
        col_edad = next(c for c in t.columns if c.startswith("Edad"))
        partes.append(pd.DataFrame({"ine": codigo_ine(t[col_mun]), "edad": t[col_edad],
                                    "anio": anio(t["Periodo"]), "valor": numero(t["Total"])}))
    if not partes:
        raise FileNotFoundError(f"Sin padrón por edad en {PADRON}")
    p = pd.concat(partes, ignore_index=True).dropna(subset=["ine", "anio"])
    p["inicio"] = p["edad"].map(edad_inicio)
    total = p[p["edad"] == "Todas las edades"].groupby(["ine", "anio"])["valor"].sum()
    grupos = p.dropna(subset=["inicio"])

    def suma(cond):
        return grupos[cond].groupby(["ine", "anio"])["valor"].sum().reindex(total.index, fill_value=0)

    menores, mayores, mayores80 = (suma(grupos["inicio"] < 15), suma(grupos["inicio"] >= 65),
                                   suma(grupos["inicio"] >= 80))
    tabla = pd.DataFrame({"poblacion": total, "menores": menores, "mayores": mayores,
                          "mayores80": mayores80}).reset_index()
    tabla = tabla[tabla["poblacion"] > 0]
    ultimo, primero = int(tabla["anio"].max()), int(tabla["anio"].min())
    act = tabla[tabla["anio"] == ultimo].set_index("ine")
    ini = tabla[tabla["anio"] == primero].set_index("ine")
    datos = pd.DataFrame({
        "anio_padron_edad": np.int64(ultimo),
        "poblacion_padron": act["poblacion"].astype("Int64"),
        "pct_menores_15": (100 * act["menores"] / act["poblacion"]).round(2),
        "pct_65_mas": (100 * act["mayores"] / act["poblacion"]).round(2),
        "pct_80_mas": (100 * act["mayores80"] / act["poblacion"]).round(2),
        "indice_envejecimiento": (100 * act["mayores"] / act["menores"].replace(0, np.nan)).round(2),
    })
    datos[f"pct_65_mas_{primero}"] = (100 * ini["mayores"] / ini["poblacion"]).round(2)
    datos = datos.rename(columns={f"pct_65_mas_{primero}": "pct_65_mas_inicio"})
    datos["anio_inicio_serie"] = np.int64(primero)
    datos["var_pct_65_mas_pp"] = (datos["pct_65_mas"] - datos["pct_65_mas_inicio"]).round(2)
    log.info("Envejecimiento %d: %d municipios; %% 65+ mediano %.1f", ultimo, len(datos),
             datos["pct_65_mas"].median())
    return _por_ine(geo, datos.reset_index())


def educacion(geo: pd.DataFrame) -> pd.DataFrame:
    partes = []
    for f in (EDU_500, EDU_50):
        t = pd.read_csv(f, sep=";", dtype=str)
        partes.append(pd.DataFrame({"ine": codigo_ine(t.iloc[:, 0]), "nivel": t["Nivel de estudios"],
                                    "anio": anio(t["Periodo"]), "valor": numero(t["Total"])}))
    e = pd.concat(partes, ignore_index=True).dropna(subset=["ine", "anio"])
    ultimo = int(e["anio"].max())
    e = e[e["anio"] == ultimo]
    ancho = e.pivot_table(index="ine", columns="nivel", values="valor", aggfunc="sum")
    if "Total" not in ancho:
        raise DataValidationError("Educación: falta el nivel Total")
    total = ancho["Total"].where(ancho["Total"] > 0)
    datos = pd.DataFrame({"anio_censo": np.int64(ultimo), "poblacion_15_mas": total.astype("Int64")})
    for nivel, nombre in NIVELES.items():
        datos[f"pct_{nombre}" if nombre != "superiores" else "pct_estudios_superiores"] = (
            100 * ancho.get(nivel) / total).round(2)
    log.info("Educación %d: %d municipios; %% estudios superiores mediano %.1f", ultimo,
             len(datos), datos["pct_estudios_superiores"].median())
    return _por_ine(geo, datos.reset_index())


def empresas(geo: pd.DataFrame) -> pd.DataFrame:
    t = pd.read_csv(DIRCE, sep=";", dtype=str)
    d = pd.DataFrame({"ine": codigo_ine(t["Municipios"]), "grupo": t["Grupos CNAE"],
                      "anio": anio(t["Periodo"]), "valor": numero(t["Total"])}).dropna(subset=["ine", "anio"])
    ancho = d.pivot_table(index=["ine", "anio"], columns="grupo", values="valor", aggfunc="sum")
    ultimo = int(d["anio"].max())
    act = ancho.xs(ultimo, level="anio")
    previo = ancho.xs(ultimo - 5, level="anio")["Total"] if (ultimo - 5) in ancho.index.levels[1] else None
    total = act["Total"]
    datos = pd.DataFrame({
        "anio_dirce": np.int64(ultimo),
        "empresas_total": total.astype("Int64"),
        "empresas_industria": act.get("Industria").astype("Int64"),
        "empresas_tic": act.get("J Información y comunicaciones").astype("Int64"),
    })
    datos["pct_empresas_industria"] = (100 * datos["empresas_industria"] / total).astype(float).round(2)
    datos["pct_empresas_tic"] = (100 * datos["empresas_tic"] / total).astype(float).round(2)
    if previo is not None:
        datos["var_empresas_5a_pct"] = (100 * (total / previo.reindex(total.index).replace(0, np.nan) - 1)).round(2)
    if POBLACION.exists():
        pob = pd.read_parquet(POBLACION)
        anio_pob = min(ultimo, int(pob["anio"].max()))
        pob = pob[pob["anio"] == anio_pob].set_index("ine")["poblacion"]
        datos["empresas_por_1000_hab"] = (1000 * total / pob.reindex(total.index)
                                          .replace(0, np.nan)).astype(float).round(2)
    log.info("Empresas %d: %d municipios; mediana %.0f empresas", ultimo, len(datos),
             datos["empresas_total"].median())
    return _por_ine(geo, datos.reset_index())


@logged_etl("demografia_empresas", "ine_extra", [ENTRADA], [OUT_ENV, OUT_EDU, OUT_EMP])
def run() -> None:
    if not ENTRADA.exists():
        raise FileNotFoundError(f"Sin datos en {ENTRADA} (python -m src.ingest.run_all --only ine_extra)")
    geo = pd.read_parquet(GEOGRAFIA, columns=["ine"])
    geo["ine"] = geo["ine"].astype(str)
    write_parquet_atomic(envejecimiento(geo), OUT_ENV)
    write_parquet_atomic(educacion(geo), OUT_EDU)
    write_parquet_atomic(empresas(geo), OUT_EMP)


if __name__ == "__main__":
    run()
