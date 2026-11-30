"""
Construye el Data Warehouse en DuckDB a partir del Parquet de data/silver.

Esquema en estrella (ver schema.sql y docs/02_data_warehouse.md):
- fact_municipio: una fila por municipio (código INE de 5 dígitos), con la
  etiqueta del modelo (tiene_cpd_operativo).
- Dimensiones: geografía (municipio -> provincia -> CCAA, con la regulación
  y el CO2 por MWh de cada CCAA), red eléctrica, competencia, clima (último
  año y 30 años), agua, socioeconómica (con empresas), demografía, riesgos
  (sismicidad, NCSE-02, inundaciones, incendios), conectividad (con fibra y 5G)
  y entorno.
- Tablas con otro grano: fact_cpd (cada CPD) y nudo_ree (cada nudo de REE).
- Vista vw_features_municipio: todo unido en una tabla plana para el modelo.

Comprobaciones antes de dar por buena la carga (si alguna falla, el
.duckdb anterior no se toca):
- Todas las tablas por municipio tienen exactamente los mismos municipios
  que la geografía, y la vista final también (no se pierde ninguno al unir).
- Las claves foráneas las valida DuckDB al insertar.

Requisitos: haber ejecutado la ETL (python -m src.etl.<script>) para
geografia, socioeconomico, sismicidad, ree_nudos, cpd_espana, variables_extra,
entorno, clima, infra_extra, clima_historico, estres_hidrico, banda_ancha,
demografia_empresas, co2_electricidad, peligrosidad_sismica e incendios.

Salida: data/gold/cpd_warehouse.duckdb y data/gold/features.parquet
Uso: python -m src.warehouse.build
"""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import duckdb

from config.settings import PROCESSED_DIR, WAREHOUSE_DIR, DATA_DIR
from src.etl.common import logged_etl
from src.ingest.common import log

DB_PATH = WAREHOUSE_DIR / "cpd_warehouse.duckdb"
FEATURES_PATH = WAREHOUSE_DIR / "features.parquet"
SCHEMA = Path(__file__).with_name("schema.sql")
MUNICIPIOS_ESPERADOS = 8135   # referencia de la ETL actual (municipios con código INE en OSM)

# Vista temporal -> (Parquet, script de la ETL que lo genera)
FUENTES = {
    "src_geo": (PROCESSED_DIR / "municipio_geografia.parquet", "geografia"),
    "src_socio": (PROCESSED_DIR / "municipio_socioeconomico.parquet", "socioeconomico"),
    "src_sismo": (PROCESSED_DIR / "municipio_sismicidad.parquet", "sismicidad"),
    "src_red": (PROCESSED_DIR / "municipio_capacidad_red.parquet", "ree_nudos"),
    "src_nudos": (PROCESSED_DIR / "ree_nudos_capacidad.parquet", "ree_nudos"),
    "src_comp": (PROCESSED_DIR / "municipio_competencia_cpd.parquet", "cpd_espana"),
    "src_cpd": (PROCESSED_DIR / "cpd_espana.parquet", "cpd_espana"),
    "src_extra": (PROCESSED_DIR / "municipio_variables_extra.parquet", "variables_extra"),
    "src_entorno": (PROCESSED_DIR / "municipio_entorno.parquet", "entorno"),
    "src_reg": (DATA_DIR / "reference" / "regulacion_ccaa.csv", None),
    "src_clima": (PROCESSED_DIR / "municipio_clima.parquet", "clima"),
    "src_infra": (PROCESSED_DIR / "municipio_infra_extra.parquet", "infra_extra"),
    "src_clima30": (PROCESSED_DIR / "municipio_clima_historico.parquet", "clima_historico"),
    "src_agua": (PROCESSED_DIR / "municipio_estres_hidrico.parquet", "estres_hidrico"),
    "src_banda": (PROCESSED_DIR / "municipio_banda_ancha.parquet", "banda_ancha"),
    "src_edad": (PROCESSED_DIR / "municipio_envejecimiento.parquet", "demografia_empresas"),
    "src_edu": (PROCESSED_DIR / "municipio_educacion.parquet", "demografia_empresas"),
    "src_emp": (PROCESSED_DIR / "municipio_empresas.parquet", "demografia_empresas"),
    "src_sismo_of": (PROCESSED_DIR / "municipio_peligrosidad_sismica.parquet", "peligrosidad_sismica"),
    "src_fuego": (PROCESSED_DIR / "municipio_incendios.parquet", "incendios"),
    "src_co2": (PROCESSED_DIR / "ree_co2_ccaa.parquet", "co2_electricidad"),
}
# Tabla -> SELECT que la alimenta (se inserta por nombre de columna)
CARGAS = {
    "dim_ccaa": """
        SELECT g.cod_ccaa, g.ccaa,
               r.puntuacion_regulatoria_1a5 AS puntuacion_regulatoria,
               coalesce(r.notas ILIKE '%provisional%', TRUE) AS regulacion_provisional,
               r.ley_agilizacion_proyectos,
               CAST(r.incentivos_fiscales_cpd AS VARCHAR) AS incentivos_fiscales_cpd,
               r.plazo_tramitacion_meses,
               CAST(r.restricciones_agua AS VARCHAR) AS restricciones_agua,
               r.fuente_url, r.notas,
               co.anio AS anio_co2, co.factor_kgco2_mwh AS co2_kg_mwh,
               co.pct_generacion_sin_emisiones
        FROM (SELECT DISTINCT cod_ccaa, ccaa FROM src_geo) g
        LEFT JOIN src_reg r ON r.ccaa = g.ccaa
        LEFT JOIN (SELECT * FROM src_co2 WHERE anio = (SELECT max(anio) FROM src_co2)) co
               ON co.cod_ccaa = g.cod_ccaa""",
    "dim_provincia": "SELECT DISTINCT cod_provincia, provincia, cod_ccaa FROM src_geo",
    "dim_geografia": "SELECT ine, municipio, cod_provincia, lat, lon FROM src_geo",
    "dim_red_electrica": """
        SELECT r.* EXCLUDE (municipio), i.dist_subestacion_km, i.n_subestaciones_25km,
               i.dist_central_km, i.n_centrales_50km, i.n_centrales_renovables_50km
        FROM src_red r LEFT JOIN src_infra i USING (ine)""",
    "dim_competencia": """
        SELECT * EXCLUDE (municipio, n_cpd_operativos, mw_cpd_operativos, tiene_cpd_operativo)
        FROM src_comp""",
    # Los metadatos (año, periodo, distancia al punto de la rejilla) se quedan en silver
    "dim_clima": """
        SELECT e.ine, e.indice_aridez, e.dias_tmedia_menor_18,
               c.temp_media_anual_c, c.temp_max_anual_c, c.dias_tmax_mayor_30,
               c.humedad_media_pct, c.viento_medio_kmh, c.precipitacion_anual_mm,
               h.temp_media_30a_c, h.tmax_record_c, h.tmin_record_c,
               h.dias_tmax_mayor_30_anual, h.dias_tmax_mayor_35_anual, h.noches_tropicales_anual,
               h.dias_tmedia_menor_18_anual, h.tendencia_temp_c_decada,
               h.precipitacion_media_anual_mm, h.humedad_media_pct AS humedad_media_30a_pct,
               h.viento_medio_ms AS viento_medio_30a_ms, h.pct_meses_sequia_spi12,
               h.max_meses_seguidos_sequia, h.spi12_minimo
        FROM src_extra e
        LEFT JOIN src_clima c USING (ine)
        LEFT JOIN src_clima30 h USING (ine)""",
    "dim_agua": """
        SELECT ine, bws_raw, bws_score, bws_cat, drr_score, drr_cat,
               riesgo_hidrico_score, riesgo_hidrico_cat
        FROM src_agua""",
    "dim_demografia": """
        SELECT g.ine, a.pct_menores_15, a.pct_65_mas, a.pct_80_mas, a.indice_envejecimiento,
               a.var_pct_65_mas_pp, d.pct_estudios_superiores, d.pct_secundaria_2a_etapa,
               d.pct_secundaria_1a_etapa, d.pct_primaria_o_inferior
        FROM src_geo g
        LEFT JOIN src_edad a USING (ine)
        LEFT JOIN src_edu d USING (ine)""",
    "dim_socioeconomica": """
        SELECT s.* EXCLUDE (municipio), e.valor_tasado_eur_m2, e.valor_tasado_origen,
               m.empresas_total, m.empresas_industria, m.empresas_tic,
               m.pct_empresas_industria, m.pct_empresas_tic, m.var_empresas_5a_pct,
               m.empresas_por_1000_hab
        FROM src_socio s JOIN src_extra e USING (ine)
        LEFT JOIN src_emp m USING (ine)""",
    "dim_riesgos": """
        SELECT e.ine, e.pct_inundable_t100, e.pct_inundable_t500, s.* EXCLUDE (ine, municipio),
               o.ab_ncse02_g, o.k_ncse02, o.ncse02_listado, o.pga475_g,
               f.n_incendios, f.ha_quemadas, f.n_incendios_10km, f.ha_quemadas_10km,
               f.ha_quemadas_10km_anual
        FROM src_extra e JOIN src_sismo s USING (ine)
        LEFT JOIN src_sismo_of o USING (ine)
        LEFT JOIN src_fuego f USING (ine)""",
    "dim_conectividad": """
        SELECT e.ine, e.amarre_cable_cercano, e.dist_amarre_cable_km, e.cables_intl_amarre_cercano,
               e.amarres_cable_100km, e.dist_universidades_km, e.n_universidades_30km,
               e.dist_bomberos_km, e.n_bomberos_30km,
               i.dist_ix_km, i.n_fac_peeringdb_50km,
               b.pct_ftth, b.pct_100mbps, b.pct_1gbps, b.pct_4g, b.pct_5g, b.pct_5g_3_5ghz,
               b.pct_inalambrico_fijo, b.pct_ftth_anio_anterior
        FROM src_extra e
        LEFT JOIN src_infra i USING (ine)
        LEFT JOIN src_banda b USING (ine)""",
    "dim_entorno": """
        SELECT n.* EXCLUDE (municipio), i.dist_espacio_protegido_km, i.n_espacios_protegidos_10km
        FROM src_entorno n LEFT JOIN src_infra i USING (ine)""",
    "fact_municipio": """
        SELECT g.ine, g.cod_provincia, g.cod_ccaa,
               c.tiene_cpd_operativo::BOOLEAN AS tiene_cpd_operativo,
               c.n_cpd_operativos, c.mw_cpd_operativos
        FROM src_geo g JOIN src_comp c USING (ine)""",
    # Los CPD que no se pudieron asignar a un municipio conocido quedan con ine vacío
    "fact_cpd": """
        SELECT row_number() OVER () AS id_cpd,
               c.* EXCLUDE (ine, municipio, ccaa),
               CASE WHEN g.ine IS NOT NULL THEN c.ine END AS ine
        FROM src_cpd c LEFT JOIN src_geo g ON g.ine = c.ine""",
    "nudo_ree": "SELECT row_number() OVER () AS id_nudo, * FROM src_nudos",
}
TABLAS_MUNICIPIO = ["dim_geografia", "dim_red_electrica", "dim_competencia", "dim_clima",
                    "dim_agua", "dim_socioeconomica", "dim_demografia", "dim_riesgos",
                    "dim_conectividad", "dim_entorno", "fact_municipio"]


def _sql_texto(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def _registrar_fuentes(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Load each Silver Parquet file and the reference CSV into temp tables."""
    filas = {}
    for vista, (path, etl) in FUENTES.items():
        if not path.exists():
            como = f"python -m src.etl.{etl}" if etl else "el fichero de referencia del repo"
            raise FileNotFoundError(f"Falta {path}. Genéralo con: {como}")
        if path.suffix.lower() == ".csv":
            reader = f"read_csv({_sql_texto(path.as_posix())}, header = true)"
        else:
            reader = f"read_parquet({_sql_texto(path.as_posix())})"
        con.execute(f"CREATE TEMP TABLE {vista} AS SELECT * FROM {reader}")
        filas[vista] = con.execute(f"SELECT count(*) FROM {vista}").fetchone()[0]
    return filas


def _comprobar(con: duckdb.DuckDBPyConnection, filas_fuente: dict[str, int]) -> None:
    n_geo = con.execute("SELECT count(*) FROM dim_geografia").fetchone()[0]
    errores = []
    if n_geo != filas_fuente["src_geo"]:
        errores.append(f"dim_geografia tiene {n_geo} filas y el Parquet {filas_fuente['src_geo']}")
    for t in TABLAS_MUNICIPIO + ["vw_features_municipio"]:
        n = con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
        faltan = con.execute(f"SELECT count(*) FROM dim_geografia g ANTI JOIN {t} t USING (ine)").fetchone()[0]
        if n != n_geo or faltan:
            errores.append(f"{t}: {n} filas, {faltan} municipios de la geografía sin fila")
    sin_reg = con.execute("SELECT list(ccaa) FROM dim_ccaa WHERE puntuacion_regulatoria IS NULL").fetchone()[0]
    if sin_reg:
        errores.append(f"CCAA sin fila en regulacion_ccaa.csv (¿nombre distinto?): {sin_reg}")
    if errores:
        raise RuntimeError("Comprobaciones fallidas:\n  - " + "\n  - ".join(errores))
    if n_geo != MUNICIPIOS_ESPERADOS:
        log.warning("Hay %d municipios y se esperaban %d: revisa si OSM ha cambiado", n_geo, MUNICIPIOS_ESPERADOS)
    log.info("OK: las %d tablas por municipio y la vista tienen los %d municipios",
             len(TABLAS_MUNICIPIO), n_geo)


def _informe(con: duckdb.DuckDBPyConnection) -> None:
    for t, n in con.execute("SELECT tabla, filas FROM meta_carga ORDER BY tabla").fetchall():
        log.info("  %-20s %6d filas", t, n)
    df = con.execute("SELECT * FROM vw_features_municipio").df()
    vacios = df.isna().sum()
    vacios = vacios[vacios > 0].sort_values(ascending=False)
    log.info("Vista vw_features_municipio: %d filas x %d columnas", *df.shape)
    for col, n in vacios.items():
        log.info("  vacíos %-28s %5d (%.1f %%)", col, n, 100 * n / len(df))
    sin_ine = con.execute("SELECT count(*) FROM fact_cpd WHERE ine IS NULL").fetchone()[0]
    if sin_ine:
        log.info("fact_cpd: %d CPD sin municipio asignado", sin_ine)
    prov = con.execute("SELECT count(*) FROM dim_ccaa WHERE regulacion_provisional").fetchone()[0]
    if prov:
        log.warning("Regulación: %d de 19 CCAA con puntuación provisional (sin validar)", prov)


def _exportar_features(con: duckdb.DuckDBPyConnection) -> Path:
    """Export and validate the final feature view to an adjacent temporary file."""
    tmp = FEATURES_PATH.with_name(FEATURES_PATH.name + ".tmp")
    tmp.unlink(missing_ok=True)
    target = _sql_texto(tmp.as_posix())
    con.execute(f"COPY (SELECT * FROM vw_features_municipio) TO {target} (FORMAT PARQUET)")
    expected = con.execute("SELECT count(*) FROM vw_features_municipio").fetchone()[0]
    actual, municipios, invalid_ine = con.execute(
        f"SELECT count(*), count(DISTINCT ine), "
        f"count(*) FILTER (WHERE ine IS NULL OR length(CAST(ine AS VARCHAR)) <> 5) "
        f"FROM read_parquet({target})"
    ).fetchone()
    expected_columns = [row[0] for row in con.execute(
        "DESCRIBE SELECT * FROM vw_features_municipio"
    ).fetchall()]
    exported_columns = [row[0] for row in con.execute(
        f"DESCRIBE SELECT * FROM read_parquet({target})"
    ).fetchall()]
    if (actual != expected or municipios != expected or invalid_ine
            or exported_columns != expected_columns):
        tmp.unlink(missing_ok=True)
        raise RuntimeError(
            "features.parquet validation failed: "
            f"rows={actual}/{expected}, unique_ine={municipios}, "
            f"invalid_ine={invalid_ine}, columns_match={exported_columns == expected_columns}"
        )
    return tmp


@logged_etl("build_warehouse", "silver",
            [PROCESSED_DIR, DATA_DIR / "reference" / "regulacion_ccaa.csv"],
            [DB_PATH, FEATURES_PATH])
def run() -> None:
    WAREHOUSE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = DB_PATH.with_suffix(".duckdb.tmp")
    features_tmp = FEATURES_PATH.with_name(FEATURES_PATH.name + ".tmp")
    tmp.unlink(missing_ok=True)
    con = duckdb.connect(str(tmp))
    try:
        filas_fuente = _registrar_fuentes(con)
        con.execute(SCHEMA.read_text(encoding="utf-8"))
        ahora = datetime.now()
        for tabla, select in CARGAS.items():
            con.execute(f"INSERT INTO {tabla} BY NAME {select}")
            n = con.execute(f"SELECT count(*) FROM {tabla}").fetchone()[0]
            origen = ", ".join(p.name for v, (p, _) in FUENTES.items() if v in select)
            con.execute("INSERT INTO meta_carga VALUES (?, ?, ?, ?)", [tabla, origen, n, ahora])
        _comprobar(con, filas_fuente)
        _informe(con)
        features_tmp = _exportar_features(con)
    except Exception:
        con.close()
        tmp.unlink(missing_ok=True)
        features_tmp.unlink(missing_ok=True)
        raise
    con.close()
    try:
        os.replace(tmp, DB_PATH)
    except PermissionError as e:
        features_tmp.unlink(missing_ok=True)
        raise PermissionError(f"No se puede sustituir {DB_PATH}: ciérralo si está abierto "
                              f"en otro programa (DBeaver, otro Python...). La versión nueva "
                              f"está en {tmp}") from e
    try:
        os.replace(features_tmp, FEATURES_PATH)
    except OSError as e:
        features_tmp.unlink(missing_ok=True)
        raise OSError(f"El almacén se actualizó, pero no se pudo sustituir {FEATURES_PATH}; "
                      f"el Parquet anterior se conserva") from e
    log.info("Data Warehouse creado: %s (%.1f MB)", DB_PATH, DB_PATH.stat().st_size / 2**20)


if __name__ == "__main__":
    run()
