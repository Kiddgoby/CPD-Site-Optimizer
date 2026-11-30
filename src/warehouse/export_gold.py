"""
Genera las tablas de la capa GOLD que lee el dashboard de Streamlit.

El dashboard no hace ingeniería de datos: uniones, nombres de provincia y
CCAA, agregados de precios y demanda, etc. salen ya listos de aquí.

Salidas en data/gold/ (Parquet, contrato fijo que usa el dashboard):
- dash_municipios.parquet: vw_features_municipio + cod_provincia, cod_ccaa,
  clima e infraestructura extra (una fila por municipio, 8.135).
- dash_cpd.parquet: cada CPD con su municipio, provincia y CCAA.
- dash_nudos.parquet: nudos de REE con el municipio con centroide más cercano.
- dash_poblacion_serie.parquet: población por municipio y año.
- dash_precio_mensual.parquet: precio medio, mínimo y máximo por mes (PVPC y spot).
- dash_precio_perfil_horario.parquet: precio medio del año por hora local.
- dash_demanda_mensual.parquet: demanda mensual de REE en MWh y GWh.
- dash_ccaa_energia.parquet: generación y demanda anual por CCAA, con GWh.

Requisitos: haber ejecutado la ETL (python -m src.etl.<script>) y
python -m src.warehouse.build (necesita data/gold/cpd_warehouse.duckdb).

Cada Parquet se escribe de forma atómica: primero <nombre>.parquet.tmp, se
vuelve a leer y se comprueban filas, columnas y claves. Si algo falla, se
lanza una excepción y el archivo anterior no se sustituye.

Uso: python -m src.warehouse.export_gold
"""
from __future__ import annotations

import os
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from config.settings import PROCESSED_DIR, WAREHOUSE_DIR
from src.etl.geo import distancias_km
from src.ingest.common import log

DB_PATH = WAREHOUSE_DIR / "cpd_warehouse.duckdb"
MUNICIPIOS_ESPERADOS = 8135
ESTADOS_OPERATIVOS = ("operativo", "operativo_sin_verificar")
CODE_COLUMNS = ("ine", "cod_provincia", "cod_ccaa", "cod_subestacion")

# Parquet de la capa silver que consume este script
ENTRADAS_SILVER = (
    "municipio_clima", "municipio_infra_extra", "municipio_poblacion_serie",
    "ree_precio_hora", "ree_demanda_mensual", "ree_ccaa_anual",
)


def _ruta_silver(nombre: str) -> Path:
    return PROCESSED_DIR / f"{nombre}.parquet"


def _sql_ruta(path: Path) -> str:
    return "'" + path.as_posix().replace("'", "''") + "'"


def _comprobar_entradas() -> None:
    faltan = [str(_ruta_silver(n)) for n in ENTRADAS_SILVER if not _ruta_silver(n).exists()]
    if not DB_PATH.exists():
        faltan.append(str(DB_PATH))
    if faltan:
        raise FileNotFoundError(
            "Faltan entradas de la capa GOLD: " + ", ".join(faltan)
            + ". Ejecuta la ETL y luego: python -m src.warehouse.build"
        )


def _estado_grupo(estado: pd.Series) -> pd.Series:
    """'operativo' para operativo y operativo_sin_verificar; el resto se mantiene."""
    return estado.where(~estado.isin(ESTADOS_OPERATIVOS), "operativo")


def _sql_precio_mensual(origen: str) -> str:
    """Agregado mensual (mes local) por tipo de precio. origen: tabla o read_parquet(...)."""
    return f"""
        SELECT CAST(date_trunc('month', fecha) AS DATE) AS mes,
               tipo,
               ROUND(avg(precio_eur_mwh), 2) AS precio_medio,
               ROUND(min(precio_eur_mwh), 2) AS precio_min,
               ROUND(max(precio_eur_mwh), 2) AS precio_max,
               count(*) AS n_horas
        FROM {origen}
        WHERE precio_eur_mwh IS NOT NULL
        GROUP BY 1, 2
        ORDER BY 1, 2"""


def _sql_perfil_horario(origen: str) -> str:
    """Precio medio del año para cada hora local y tipo de precio."""
    return f"""
        SELECT CAST(year(fecha) AS INTEGER) AS anio,
               tipo,
               CAST(hora_local AS INTEGER) AS hora_local,
               ROUND(avg(precio_eur_mwh), 2) AS precio_medio
        FROM {origen}
        WHERE precio_eur_mwh IS NOT NULL
        GROUP BY 1, 2, 3
        ORDER BY 1, 2, 3"""


def _escribir(df: pd.DataFrame, nombre: str, filas: int, claves: tuple[str, ...] = (),
              vigilar: tuple[str, ...] = ()) -> None:
    """Escritura atómica de data/gold/<nombre>.parquet con validación tras releer."""
    WAREHOUSE_DIR.mkdir(parents=True, exist_ok=True)
    destino = WAREHOUSE_DIR / f"{nombre}.parquet"
    tmp = destino.with_name(destino.name + ".tmp")
    tmp.unlink(missing_ok=True)
    try:
        df.to_parquet(tmp, engine="pyarrow", index=False)
        leido = pd.read_parquet(tmp, engine="pyarrow")
        if len(leido) != filas:
            raise RuntimeError(f"{nombre}: {len(leido)} filas, se esperaban {filas}")
        if list(leido.columns) != list(df.columns):
            raise RuntimeError(f"{nombre}: las columnas no coinciden tras escribir")
        if claves and leido.duplicated(subset=list(claves)).any():
            raise RuntimeError(f"{nombre}: claves {claves} duplicadas")
        os.replace(tmp, destino)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise

    unicas = f", claves {claves} únicas" if claves else ""
    log.info("%-28s %7d filas x %2d columnas%s", nombre, len(leido), leido.shape[1], unicas)
    for col in vigilar:
        pct = 100 * leido[col].isna().mean()
        log.info("    vacíos %-28s %6.2f %%", col, pct)


def _fijar_codigos(df: pd.DataFrame) -> pd.DataFrame:
    for col in CODE_COLUMNS:
        if col in df.columns:
            df[col] = df[col].astype("string")
    return df


def _exportar_municipios(gold: duckdb.DuckDBPyConnection, geo: pd.DataFrame) -> None:
    vista = gold.execute("SELECT * FROM vw_features_municipio").df()
    mun = vista.merge(geo[["ine", "cod_provincia", "cod_ccaa"]], on="ine",
                      how="left", validate="one_to_one")

    extra = pd.read_parquet(_ruta_silver("municipio_clima")).merge(
        pd.read_parquet(_ruta_silver("municipio_infra_extra")), on="ine",
        how="outer", validate="one_to_one")
    repetidas = [c for c in extra.columns if c != "ine" and c in mun.columns]
    if repetidas:
        log.info("Columnas de clima/infra ya presentes en la vista (se conserva la vista): %s",
                 ", ".join(repetidas))
    nuevas = [c for c in extra.columns if c != "ine" and c not in mun.columns]
    mun = mun.merge(extra[["ine"] + nuevas], on="ine", how="left", validate="one_to_one")

    if mun["ine"].isna().any() or mun["ine"].duplicated().any():
        raise RuntimeError("dash_municipios: ine nulo o duplicado")
    if mun[["cod_provincia", "cod_ccaa"]].isna().any().any():
        raise RuntimeError("dash_municipios: municipios sin cod_provincia o cod_ccaa")
    mun = _fijar_codigos(mun)
    _escribir(mun, "dash_municipios", MUNICIPIOS_ESPERADOS, claves=("ine",),
              vigilar=("ine", "cod_provincia", "cod_ccaa", "lat", "lon", "poblacion",
                       "renta_neta_hogar", "dist_subestacion_km"))


def _exportar_cpd(gold: duckdb.DuckDBPyConnection, geo: pd.DataFrame) -> None:
    cpd = gold.execute("""
        SELECT id_cpd, nombre, operador, tipo, estado, potencia_it_mw, lat, lon, ine
        FROM fact_cpd""").df()
    filas = len(cpd)
    cpd = cpd.merge(geo[["ine", "municipio", "provincia", "ccaa"]], on="ine",
                    how="left", validate="many_to_one")
    sin_geo = cpd[["provincia", "ccaa"]].isna().any(axis=1)
    if sin_geo.any():
        raise RuntimeError(f"dash_cpd: {int(sin_geo.sum())} CPD sin provincia o CCAA")
    cpd["tipo"] = cpd["tipo"].fillna("desconocido")
    cpd["estado_grupo"] = _estado_grupo(cpd["estado"])
    cpd = cpd[["id_cpd", "nombre", "operador", "tipo", "estado", "estado_grupo",
               "potencia_it_mw", "lat", "lon", "ine", "municipio", "provincia", "ccaa"]]
    cpd = _fijar_codigos(cpd)
    _escribir(cpd, "dash_cpd", filas, claves=("id_cpd",),
              vigilar=("lat", "lon", "potencia_it_mw", "municipio"))


def _asignar_municipio_cercano(nudos: pd.DataFrame, geo: pd.DataFrame) -> pd.DataFrame:
    """ine/municipio/provincia del municipio con centroide más cercano DE LA MISMA CCAA.

    Sin coordenadas, o si la CCAA no tiene municipios, quedan nulos.
    """
    n = len(nudos)
    lat = nudos["lat"].to_numpy(dtype=float)
    lon = nudos["lon"].to_numpy(dtype=float)
    ccaa_nudo = nudos["ccaa"].to_numpy(dtype=object)
    ine = np.full(n, None, dtype=object)
    municipio = np.full(n, None, dtype=object)
    provincia = np.full(n, None, dtype=object)

    for ccaa in pd.unique(nudos["ccaa"].dropna()):
        ref = geo[geo["ccaa"] == ccaa].reset_index(drop=True)
        if ref.empty:
            log.warning("CCAA '%s' sin municipios: sus nudos quedan sin municipio", ccaa)
            continue
        candidatos = np.flatnonzero((ccaa_nudo == ccaa) & ~np.isnan(lat) & ~np.isnan(lon))
        for ini in range(0, len(candidatos), 200):
            bloque = candidatos[ini:ini + 200]
            d = distancias_km(lat[bloque], lon[bloque],
                              ref["lat"].to_numpy(), ref["lon"].to_numpy())
            pos = d.argmin(axis=1)
            ine[bloque] = ref["ine"].to_numpy(dtype=object)[pos]
            municipio[bloque] = ref["municipio"].to_numpy(dtype=object)[pos]
            provincia[bloque] = ref["provincia"].to_numpy(dtype=object)[pos]

    nudos["ine"] = pd.Series(ine, index=nudos.index, dtype="object").astype("string")
    nudos["municipio"] = municipio
    nudos["provincia"] = provincia
    return nudos


def _validar_nudos_en_ccaa(nudos: pd.DataFrame, geo: pd.DataFrame) -> None:
    """Lanza excepción si un nudo con municipio tiene una provincia fuera de su CCAA."""
    ccaa_de_provincia = geo.drop_duplicates("provincia").set_index("provincia")["ccaa"]
    asignados = nudos[nudos["provincia"].notna()]
    ccaa_esperada = asignados["provincia"].map(ccaa_de_provincia)
    fuera = asignados[ccaa_esperada != asignados["ccaa"]]
    if len(fuera):
        ejemplos = fuera[["id_nudo", "ccaa", "provincia"]].head(5).to_dict("records")
        raise RuntimeError(
            f"dash_nudos: {len(fuera)} nudos con provincia fuera de su CCAA, ej.: {ejemplos}")


def _exportar_nudos(gold: duckdb.DuckDBPyConnection, geo: pd.DataFrame, ccaa_ref: set) -> None:
    nudos = gold.execute("""
        SELECT id_nudo, nudo, ccaa, tension_kv, cap_disp_cep_ch_mw AS mw_libres,
               nudo_concurso, lat, lon
        FROM nudo_ree""").df()
    filas = len(nudos)
    fuera = sorted(set(nudos["ccaa"].dropna()) - ccaa_ref)
    if fuera:
        raise RuntimeError(f"dash_nudos: nombres de CCAA que no están en dim_ccaa: {fuera}")
    nudos = _asignar_municipio_cercano(nudos, geo)
    _validar_nudos_en_ccaa(nudos, geo)
    nudos = nudos[["id_nudo", "nudo", "ccaa", "tension_kv", "mw_libres", "nudo_concurso",
                   "lat", "lon", "ine", "municipio", "provincia"]]
    _escribir(nudos, "dash_nudos", filas, claves=("id_nudo",),
              vigilar=("lat", "ine", "municipio", "mw_libres"))


def _exportar_poblacion(geo: pd.DataFrame) -> None:
    serie = pd.read_parquet(_ruta_silver("municipio_poblacion_serie"))
    pob = serie.merge(geo[["ine", "municipio", "provincia", "ccaa"]], on="ine",
                      how="left", validate="many_to_one")
    pob = pob[["ine", "anio", "poblacion", "municipio", "provincia", "ccaa"]]
    pob = _fijar_codigos(pob)
    _escribir(pob, "dash_poblacion_serie", len(serie), claves=("ine", "anio"),
              vigilar=("poblacion", "municipio"))


def _exportar_precios(silver: duckdb.DuckDBPyConnection) -> None:
    origen = f"read_parquet({_sql_ruta(_ruta_silver('ree_precio_hora'))})"
    total = silver.execute(f"SELECT count(*) FROM {origen}").fetchone()[0]

    mensual = silver.execute(_sql_precio_mensual(origen)).df()
    mensual["mes"] = pd.to_datetime(mensual["mes"]).dt.date
    _escribir(mensual, "dash_precio_mensual", len(mensual), claves=("mes", "tipo"))

    perfil = silver.execute(_sql_perfil_horario(origen)).df()
    _escribir(perfil, "dash_precio_perfil_horario", len(perfil), claves=("anio", "tipo", "hora_local"))
    log.info("    precios horarios de origen: %d (pvpc y spot)", total)


def _exportar_demanda(silver: duckdb.DuckDBPyConnection) -> None:
    origen = f"read_parquet({_sql_ruta(_ruta_silver('ree_demanda_mensual'))})"
    dem = silver.execute(f"""
        SELECT CAST(mes AS DATE) AS mes, demanda_mwh,
               ROUND(demanda_mwh / 1000, 1) AS demanda_gwh
        FROM {origen}
        ORDER BY mes""").df()
    _escribir(dem, "dash_demanda_mensual", len(dem), claves=("mes",), vigilar=("demanda_mwh",))


def _exportar_ccaa(silver: duckdb.DuckDBPyConnection) -> None:
    origen = f"read_parquet({_sql_ruta(_ruta_silver('ree_ccaa_anual'))})"
    total = silver.execute(f"SELECT count(*) FROM {origen}").fetchone()[0]
    ccaa = silver.execute(f"""
        SELECT *, ROUND(valor_mwh / 1000, 1) AS valor_gwh
        FROM {origen}
        ORDER BY cod_ccaa, anio, grupo, indicador""").df()
    _escribir(_fijar_codigos(ccaa), "dash_ccaa_energia", total,
              vigilar=("valor_mwh",))


def run() -> None:
    _comprobar_entradas()
    silver = duckdb.connect()
    gold = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        geo = gold.execute("""
            SELECT g.ine, g.municipio, g.lat, g.lon, g.cod_provincia,
                   p.provincia, p.cod_ccaa, c.ccaa
            FROM dim_geografia g
            JOIN dim_provincia p USING (cod_provincia)
            JOIN dim_ccaa c ON c.cod_ccaa = p.cod_ccaa""").df()
        n_geo = gold.execute("SELECT count(*) FROM dim_geografia").fetchone()[0]
        if len(geo) != n_geo:
            raise RuntimeError(f"Uniones de geografía incompletas: {len(geo)} de {n_geo} municipios")
        ccaa_ref = set(gold.execute("SELECT ccaa FROM dim_ccaa").df()["ccaa"])

        _exportar_municipios(gold, geo)
        _exportar_cpd(gold, geo)
        _exportar_nudos(gold, geo, ccaa_ref)
        _exportar_poblacion(geo)
        _exportar_precios(silver)
        _exportar_demanda(silver)
        _exportar_ccaa(silver)
    finally:
        gold.close()
        silver.close()
    log.info("Capa GOLD de dashboard generada en %s", WAREHOUSE_DIR)


if __name__ == "__main__":
    run()
