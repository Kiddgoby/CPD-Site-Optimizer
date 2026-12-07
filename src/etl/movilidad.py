"""Calcula origen de los residentes y empleo en su propio municipio."""
from __future__ import annotations

import pandas as pd

from config.settings import PROCESSED_DIR, RAW_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.etl.demografia_empresas import codigo_ine, numero
from src.ingest.common import DataValidationError, log
from src.ingest.ine_movilidad import ANIO_EMPLEO, ANIO_NACIMIENTO, EMPLEO, MATRIZ, NACIMIENTO, SOURCE

ENTRADA = RAW_DIR / SOURCE
SALIDA = PROCESSED_DIR / "municipio_movilidad.parquet"
CATEGORIA = "Relacion entre lugar de nacimiento y residencia"
EN_MUNICIPIO = "Mismo municipio al de residencia"
EXTRANJERO = "Nacido en el extranjero o en antiguos territorios españoles"
COLUMNAS = [
    "pct_nacidos_otro_municipio_espana",
    "pct_nacidos_extranjero",
    "pct_ocupados_trabajan_mismo_municipio",
]


def _porcentaje(numerador: pd.Series, total: pd.Series) -> pd.Series:
    """Conserva nulos y descarta recuentos incompatibles con su denominador."""
    validos = total.gt(0) & numerador.between(0, total)
    return (100 * numerador.where(validos) / total.where(validos)).round(4)


def nacimiento() -> pd.DataFrame:
    """Porcentajes de población por lugar de nacimiento, con el total censal."""
    partes = []
    columnas = ["Municipios", "Sexo", "Edad", CATEGORIA, "Periodo", "Total"]
    for bloque in pd.read_csv(ENTRADA / NACIMIENTO, sep=";", usecols=columnas,
                              dtype=str, chunksize=250_000):
        filtro = (bloque["Sexo"].eq("Total") & bloque["Edad"].eq("Todas las edades")
                  & bloque["Periodo"].eq(str(ANIO_NACIMIENTO))
                  & bloque[CATEGORIA].isin(["Total", EN_MUNICIPIO, EXTRANJERO]))
        parte = bloque.loc[filtro, ["Municipios", CATEGORIA, "Total"]].copy()
        parte["ine"] = codigo_ine(parte["Municipios"])
        partes.append(parte.dropna(subset=["ine"]))
    filas = pd.concat(partes)
    filas["Total"] = numero(filas["Total"])
    tabla = filas.pivot(index="ine", columns=CATEGORIA, values="Total")
    total, local, extranjero = tabla["Total"], tabla[EN_MUNICIPIO], tabla[EXTRANJERO]
    return pd.DataFrame({
        COLUMNAS[0]: _porcentaje(total - local - extranjero, total),
        COLUMNAS[1]: _porcentaje(extranjero, total),
    })


def empleo_local() -> pd.Series:
    """Diagonal residencia/trabajo entre todos los ocupados residentes de 16+."""
    partes = []
    for nombre in EMPLEO:
        tabla = pd.read_csv(ENTRADA / nombre, sep=";", dtype=str)
        filtro = (tabla["Sexo"].eq("Total") & tabla["Ocupación"].eq("Total")
                  & tabla["Periodo"].eq(str(ANIO_EMPLEO)))
        filas = tabla.loc[filtro, ["Total"]].copy()
        filas["ine"] = codigo_ine(tabla.loc[filtro].iloc[:, 0])
        partes.append(filas.dropna(subset=["ine"]))
    totales = pd.concat(partes).set_index("ine")["Total"].pipe(numero)
    if not totales.index.is_unique:
        raise DataValidationError("Códigos INE duplicados en los totales de ocupados")

    matriz = pd.read_excel(ENTRADA / MATRIZ, engine="calamine", sheet_name=f"C{ANIO_EMPLEO % 100}",
                           skiprows=2, header=None, usecols=[0, 2, 4, 6, 8], dtype=str)
    matriz.columns = ["prov_res", "mun_res", "prov_trab", "mun_trab", "ocupados"]
    residencia = matriz["prov_res"].str.zfill(2) + matriz["mun_res"].str.zfill(3)
    trabajo = matriz["prov_trab"].str.zfill(2) + matriz["mun_trab"].str.zfill(3)
    diagonal = residencia.eq(trabajo) & residencia.str.fullmatch(r"[0-9]{5}")
    locales = pd.to_numeric(matriz.loc[diagonal, "ocupados"], errors="coerce")
    locales.index = residencia.loc[diagonal]
    if not locales.index.is_unique:
        raise DataValidationError("Códigos INE duplicados en la diagonal de empleo")
    # La matriz solo publica celdas con al menos cinco ocupados.
    return _porcentaje(locales.reindex(totales.index), totales).rename(COLUMNAS[2])


@logged_etl("movilidad", SOURCE, [ENTRADA], [SALIDA])
def run() -> None:
    tabla = nacimiento().join(empleo_local(), how="outer").reset_index()
    write_parquet_atomic(tabla, SALIDA)
    log.info("Movilidad Silver: %d municipios, cobertura %s", len(tabla), tabla[COLUMNAS].count().to_dict())


if __name__ == "__main__":
    run()
