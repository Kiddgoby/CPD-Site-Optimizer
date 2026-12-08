"""Auditoría de calidad de la capa silver (data/silver/*.parquet).

Recorre todos los parquet de silver que existan en el momento de ejecutarse
(sin fallar si alguno aún no está) y mide, por tabla y por columna:

- filas, columnas y tipos;
- duplicados por clave y de fila completa (nº y %);
- % de vacíos (nulos o cadenas vacías);
- % de atípicos por la regla del IQR, con mínimo, mediana y máximo;
- comprobaciones de `ine` (5 dígitos, presente en municipio_geografia) y de
  los nombres de `ccaa` / `provincia` frente a municipio_geografia;
- huecos temporales (años, meses y horas que faltan en el rango de cada serie)
  y horas por día en los precios horarios de REE;
- drift simple: población 2015 frente a 2025 y media anual del precio por tipo.

Salidas (se sobrescriben):
- docs/calidad/calidad_columnas.csv: una fila por (tabla, columna).
- docs/04_calidad_datos.md: informe breve con resumen, estado de bronze y hallazgos.

Uso (desde la raíz del proyecto):

    .venv/Scripts/python.exe -m src.quality.audit_silver

Solo lee data/. No modifica bronze ni silver.
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

ROOT = Path(__file__).resolve().parents[2]
SILVER = ROOT / "data" / "silver"
GEOGRAFIA = SILVER / "municipio_geografia.parquet"
CSV_OUT = ROOT / "docs" / "calidad" / "calidad_columnas.csv"
MD_OUT = ROOT / "docs" / "04_calidad_datos.md"

# Clave de cada tabla silver. Las municipio_* se miden por `ine`.
CLAVES = {
    "municipio_poblacion_serie": ["ine", "anio"],
    "cpd_espana": ["fuente", "id_fuente"],
    "ree_nudos_capacidad": ["nudo"],
    "ree_precio_hora": ["datetime_utc", "tipo"],
    "ree_demanda_mensual": ["mes"],
    "ree_ccaa_anual": ["ccaa", "anio", "grupo", "indicador"],
    "ree_co2_ccaa": ["cod_ccaa", "anio"],
    "serie_precio_electricidad": ["mes"],
    "serie_co2_electricidad": ["mes"],
    "serie_gas": ["mes"],
    "serie_agua_ipc": ["mes"],
    "clima_mensual_puntos": ["lat", "lon", "mes"],
    "precio_diario": ["fecha", "tipo"],
}

# Tablas que el informe espera aunque aún no existan (se listan como pendientes).
TABLAS_ESPERADAS = [
    "municipio_poblacion_serie", "municipio_clima", "municipio_infra_extra",
    "ree_precio_hora", "ree_demanda_mensual", "ree_ccaa_anual",
    "municipio_clima_historico", "municipio_estres_hidrico", "municipio_banda_ancha",
    "municipio_envejecimiento", "municipio_educacion", "municipio_empresas",
    "ree_co2_ccaa", "municipio_peligrosidad_sismica", "municipio_incendios",
    # series de las previsiones (src/etl/series_temporales.py y src/etl/series_modelos.py)
    "clima_mensual_puntos", "precio_diario", "serie_precio_electricidad", "serie_co2_electricidad",
    "serie_gas", "serie_agua_ipc",
]

# Estado de cada carpeta de data/bronze. Verificado con grep sobre src/etl/*.py
# (lecturas de RAW_DIR / "...") y src/ingest/*.py (ficheros que escribe).
BRONZE = [
    ("cables", "Cables submarinos y amarres (amarres_es.json)",
     "municipio_variables_extra", "limpio en silver", ""),
    ("cpd_observatorio", "Directorio y fichas de CPD (Observatorio EDC)",
     "cpd_espana", "parcial",
     "`directorio.json` no lo lee ninguna ETL: cpd_espana usa solo `fichas/`"),
    ("hidrografia", "Ríos principales (rios.json)",
     "municipio_entorno", "limpio en silver", ""),
    ("ine", "INE: padrón municipal, renta (ADRH), alquiler, tablas y diccionario",
     "municipio_poblacion_serie, municipio_socioeconomico", "parcial",
     "sin uso: `alquiler/`, `adrh/`, `adrh_tablas.json`, `pobmun_*.xlsx`, `diccionario_municipios.xlsx`"),
    ("inundaciones", "Lotes de zonas inundables",
     "municipio_variables_extra", "limpio en silver", ""),
    ("openmeteo", "Clima por rejilla de puntos (Open-Meteo), por año",
     "municipio_clima, municipio_variables_extra", "limpio en silver",
     "solo se usa el año más reciente (`2025`), que es el único que hay"),
    ("osm", "Consultas Overpass: municipios, subestaciones, datacenters, etc.",
     "municipio_geografia, municipio_entorno, municipio_sismicidad, municipio_variables_extra, municipio_infra_extra, cpd_espana, ree_nudos_capacidad",
     "limpio en silver", ""),
    ("osm_pbf", "Extractos OpenStreetMap PBF de España y Canarias",
     "indirecto, a través de osm/", "limpio en silver",
     "la ingesta lo convierte en osm/*.json; no se lee directamente"),
    ("peeringdb", "PeeringDB: instalaciones (fac) e intercambios (ix)",
     "cpd_espana, municipio_infra_extra", "limpio en silver", ""),
    ("ree", "Red Eléctrica: precios horarios, demanda nacional y por CCAA",
     "ree_precio_hora (precios_hora), ree_demanda_mensual (demanda_nacional), ree_ccaa_anual (ccaa)",
     "limpio en silver", ""),
    ("ree_capacidad", "Capacidad de acceso por nudo (Excel de REE)",
     "ree_nudos_capacidad, municipio_capacidad_red", "limpio en silver", ""),
    ("sepe", "Paro registrado por municipio (CSV)",
     "municipio_socioeconomico, municipio_geografia", "limpio en silver", ""),
    ("sismicidad", "Terremotos EMSC (península y Canarias)",
     "municipio_sismicidad", "limpio en silver", ""),
    ("topografia", "Lotes de altitud y pendiente",
     "municipio_entorno, municipio_variables_extra", "limpio en silver", ""),
    ("vivienda", "Valor tasado de vivienda por municipio (Excel)",
     "municipio_variables_extra", "limpio en silver", ""),
    # Datos del enunciado descargados el 2026-11-30 (python -m src.ingest.run_all --nuevas)
    ("nasa_power", "Clima diario de 30 años (NASA POWER) en la rejilla de 150 puntos",
     "municipio_clima_historico", "limpio en silver", "calor extremo, tendencia y sequías (SPI-12)"),
    ("aqueduct", "Estrés hídrico y riesgo de sequía WRI Aqueduct 4.0 (GeoJSON)",
     "municipio_estres_hidrico", "limpio en silver", "Canarias sin drr ni riesgo global (-9999 -> nulo)"),
    ("banda_ancha", "Cobertura de fibra, 1 Gbps, 4G y 5G por municipio (Excel del ministerio)",
     "municipio_banda_ancha", "limpio en silver", "solo el último año y FTTH del anterior; 3 municipios sin dato"),
    ("ine_extra", "INE: padrón por edad 2015-2022, nivel educativo (censo) y empresas (DIRCE)",
     "municipio_envejecimiento, municipio_educacion, municipio_empresas", "limpio en silver",
     "nivel educativo sin municipios de menos de 50 hab."),
    ("ree_co2", "REE: emisiones de CO2 nacionales y mix con/sin emisiones por CCAA",
     "ree_co2_ccaa", "limpio en silver", "factor por CCAA estimado con factores nacionales por tecnología"),
    ("riesgo_sismico", "IGN: NCSE-02 por municipio y mapa de PGA 2015 (GeoJSON)",
     "municipio_peligrosidad_sismica", "limpio en silver", "NCSE-02 solo lista ab >= 0,04 g"),
    ("incendios", "EFFIS: áreas quemadas en España desde 2016 (CSV con WKT)",
     "municipio_incendios", "limpio en silver", "incendios de ~30 ha o más; 2026 excluido (incompleto)"),
    # Series de las previsiones (python -m src.ingest.run_all --only ree ree_co2 mibgas eurostat_precios ine_ipc)
    ("mibgas", "Precio diario del gas en España (MIBGAS, Excel por año)",
     "serie_gas", "limpio en silver", "media mensual del producto diario"),
    ("eurostat", "Precio de la electricidad y el gas para empresas (Eurostat, por semestre)",
     "serie_precio_electricidad (contexto), coste de operación", "parcial",
     "solo España; se usa como referencia de precio para empresas"),
    ("ine_ipc", "IPC mensual del agua de red (INE)", "serie_agua_ipc", "limpio en silver", ""),
    ("ine_movilidad", "INE: lugar de nacimiento y de trabajo de la población (censo)",
     "municipio_movilidad", "limpio en silver", "lo usa CatBoost y la fórmula de viabilidad"),
]

RE_INE = re.compile(r"\d{5}")
UMBRAL_VACIOS_HALLAZGO = 20.0   # % de vacíos a partir del cual se informa
UMBRAL_ATIPICOS_HALLAZGO = 10.0  # % de atípicos IQR a partir del cual se informa


# ---------------------------------------------------------------------------
# Funciones puras (testeables con DataFrames inventados)
# ---------------------------------------------------------------------------

def pct(n: float, total: float) -> float:
    """Porcentaje redondeado a 2 decimales; 0 si el total es 0."""
    return round(100.0 * n / total, 2) if total else 0.0


def clave_de(tabla: str) -> Optional[List[str]]:
    """Clave de una tabla silver según el mapa del proyecto (None si no tiene)."""
    if tabla in CLAVES:
        return CLAVES[tabla]
    if tabla.startswith("municipio_"):
        return ["ine"]
    return None


def es_numerica(serie: pd.Series) -> bool:
    """Numérica en sentido estadístico: números enteros o decimales, no booleanos."""
    return is_numeric_dtype(serie) and not is_bool_dtype(serie)


def mascara_vacios(serie: pd.Series) -> pd.Series:
    """Nulos y, en columnas de texto, cadenas vacías o solo espacios."""
    vacios = serie.isna()
    if not es_numerica(serie) and not is_bool_dtype(serie):
        vacios = vacios | serie.astype(str).str.strip().eq("")
    return vacios


def atipicos_iqr(serie: pd.Series) -> Tuple[int, float]:
    """Nº y % de valores fuera de [Q1 - 1,5·IQR, Q3 + 1,5·IQR] (sobre no nulos)."""
    x = pd.to_numeric(serie, errors="coerce").dropna().astype(float)
    if x.empty:
        return 0, 0.0
    q1, q3 = x.quantile(0.25), x.quantile(0.75)
    iqr = q3 - q1
    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    n = int(((x < lo) | (x > hi)).sum())
    return n, pct(n, len(x))


def duplicados_clave(df: pd.DataFrame, claves: Optional[Sequence[str]]) -> Optional[int]:
    """Filas que repiten una clave ya vista (None si la clave no existe en la tabla)."""
    if not claves or any(c not in df.columns for c in claves):
        return None
    return int(df.duplicated(subset=list(claves), keep="first").sum())


def duplicados_fila(df: pd.DataFrame) -> int:
    """Filas idénticas a una anterior."""
    return int(df.duplicated(keep="first").sum())


def check_ine(serie: pd.Series, validos: Set[str]) -> Tuple[int, int]:
    """Devuelve (nº con formato distinto de 5 dígitos, nº no presentes en validos)."""
    s = serie.dropna().astype(str)
    formato_malo = int((~s.str.fullmatch(RE_INE.pattern)).sum())
    fuera = int((~s.isin(validos)).sum())
    return formato_malo, fuera


def nombres_no_casan(serie: pd.Series, referencia: Set[str]) -> List[str]:
    """Valores distintos de la columna que no aparecen en la referencia."""
    valores = serie.dropna().astype(str).unique()
    return sorted(v for v in valores if v not in referencia)


def posicion_temporal(serie: pd.Series, freq: str) -> pd.Series:
    """Convierte una columna de tiempo en un entero consecutivo por periodo.

    freq: 'A' (año), 'M' (mes), 'D' (día) o 'H' (hora UTC). Así el rango esperado es
    simplemente max - min + 1 y los huecos salen de comparar con los únicos.
    """
    if freq == "A":
        return pd.to_numeric(serie, errors="coerce")
    fechas = pd.to_datetime(serie, errors="coerce", utc=True)
    if freq == "M":
        return (fechas.dt.year * 12 + fechas.dt.month).astype("float")
    epoca = pd.Timestamp("1970-01-01", tz="UTC")
    if freq == "D":
        return ((fechas - epoca) / pd.Timedelta(days=1)).round()
    return ((fechas - epoca) / pd.Timedelta(hours=1)).round()


def huecos_temporales(df: pd.DataFrame, grupo: Sequence[str], col: str,
                      freq: str) -> Tuple[int, int, int]:
    """Periodos que faltan dentro del rango de cada grupo.

    Devuelve (faltantes totales, grupos con algún hueco, grupos evaluados).
    """
    if col not in df.columns or any(g not in df.columns for g in grupo):
        return 0, 0, 0
    base = pd.DataFrame({"_t": posicion_temporal(df[col], freq)}, index=df.index)
    for g in grupo:
        base[g] = df[g].values
    base = base.dropna(subset=["_t"])
    base["_t"] = base["_t"].astype("int64")
    if base.empty:
        return 0, 0, 0
    iterable = base.groupby(list(grupo))["_t"] if grupo else [(None, base["_t"])]
    faltantes = con_hueco = evaluados = 0
    for _, t in iterable:
        esperados = int(t.max() - t.min()) + 1
        f = esperados - int(t.nunique())
        evaluados += 1
        if f > 0:
            faltantes += f
            con_hueco += 1
    return faltantes, con_hueco, evaluados


def horas_por_dia(df: pd.DataFrame, col: str, grupo: Optional[str]) -> Optional[Dict[str, float]]:
    """Distribución de horas distintas por día UTC (y por grupo, si lo hay)."""
    if col not in df.columns:
        return None
    t = pd.to_datetime(df[col], errors="coerce", utc=True)
    tmp = pd.DataFrame({"dia": t.dt.floor("D"), "hora": t.dt.floor("h")})
    tmp = tmp.dropna()
    if grupo and grupo in df.columns:
        tmp[grupo] = df.loc[tmp.index, grupo].values
        conteo = tmp.groupby([grupo, "dia"])["hora"].nunique()
    else:
        conteo = tmp.groupby("dia")["hora"].nunique()
    if conteo.empty:
        return None
    return {
        "dias": int(len(conteo)),
        "dias_distinto_24": int((conteo != 24).sum()),
        "pct_dias_distinto_24": pct(int((conteo != 24).sum()), len(conteo)),
        "min_horas": int(conteo.min()),
        "max_horas": int(conteo.max()),
    }


def drift_poblacion(df: pd.DataFrame, anio_ini: int = 2015, anio_fin: int = 2025) -> Optional[Dict[str, float]]:
    """Compara la población de cada municipio entre dos años."""
    if not {"ine", "anio", "poblacion"} <= set(df.columns):
        return None
    datos = df.dropna(subset=["poblacion"]).drop_duplicates(["ine", "anio"])
    p = datos.pivot(index="ine", columns="anio", values="poblacion")
    if anio_ini not in p.columns or anio_fin not in p.columns:
        return None
    p = p[[anio_ini, anio_fin]].dropna()
    p = p.astype(float)
    p = p[p[anio_ini] > 0]
    if p.empty:
        return None
    variacion = (p[anio_fin] / p[anio_ini] - 1) * 100
    return {
        "municipios": int(len(p)),
        "mediana_ini": float(p[anio_ini].median()),
        "mediana_fin": float(p[anio_fin].median()),
        "pct_pierden": pct(int((p[anio_fin] < p[anio_ini]).sum()), len(p)),
        "mediana_variacion_pct": float(variacion.median()),
    }


def columna_precio(df: pd.DataFrame) -> Optional[str]:
    """Columna de precio: la que contiene «precio», o la primera numérica."""
    for c in df.columns:
        if "precio" in c.lower() and es_numerica(df[c]):
            return c
    for c in df.columns:
        if es_numerica(df[c]):
            return c
    return None


def drift_precio_anual(df: pd.DataFrame, valor: str) -> Optional[pd.DataFrame]:
    """Media anual del precio por tipo, solo con años de cobertura casi completa."""
    if not {"datetime_utc", "tipo", valor} <= set(df.columns):
        return None
    t = pd.to_datetime(df["datetime_utc"], errors="coerce", utc=True)
    tmp = pd.DataFrame({"tipo": df["tipo"].values, "anio": t.dt.year.values,
                        "valor": pd.to_numeric(df[valor], errors="coerce").values})
    tmp = tmp.dropna(subset=["anio"])
    anual = tmp.groupby(["tipo", "anio"]).agg(media=("valor", "mean"),
                                             horas=("valor", "count")).reset_index()
    anual = anual[anual["horas"] >= 8000]  # ~ año completo (8.760 h)
    return anual.round({"media": 2})


# ---------------------------------------------------------------------------
# Auditoría de una tabla
# ---------------------------------------------------------------------------

def _texto(valor: object, dec: int = 2) -> str:
    """Número con coma decimal para el informe en castellano."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return "-"
    if isinstance(valor, float):
        return f"{valor:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return str(valor)


def auditar_columnas(tabla: str, df: pd.DataFrame, clave: Optional[List[str]],
                     n_dup_clave: Optional[int], n_dup_fila: int,
                     validos_ine: Set[str], ccaa_ref: Set[str],
                     prov_ref: Set[str]) -> List[Dict[str, object]]:
    """Una fila por columna con todas las métricas y observaciones."""
    filas = []
    total = len(df)
    for col in df.columns:
        s = df[col]
        n_vac = int(mascara_vacios(s).sum())
        numerica = es_numerica(s)
        n_at, pct_at = atipicos_iqr(s) if numerica else (None, None)
        if numerica:
            x = pd.to_numeric(s, errors="coerce").dropna().astype(float)
            minimo = float(x.min()) if len(x) else None
            mediana = float(x.median()) if len(x) else None
            maximo = float(x.max()) if len(x) else None
        else:
            minimo = mediana = maximo = None
        obs = []
        if col == "ine":
            fmt, fuera = check_ine(s, validos_ine)
            obs.append(f"ine formato_invalido={fmt} fuera_de_geografia={fuera}")
        if col in ("ccaa", "provincia"):
            ref = ccaa_ref if col == "ccaa" else prov_ref
            malos = nombres_no_casan(s, ref)
            obs.append(f"no casan con municipio_geografia ({len(malos)}): "
                       + ("|".join(malos[:10]) if malos else "ninguno"))
        filas.append({
            "tabla": tabla,
            "columna": col,
            "tipo": str(s.dtype),
            "filas": total,
            "n_vacios": n_vac,
            "pct_vacios": pct(n_vac, total),
            "es_numerica": numerica,
            "n_atipicos_iqr": n_at,
            "pct_atipicos_iqr": pct_at,
            "minimo": minimo,
            "mediana": mediana,
            "maximo": maximo,
            "valores_unicos": int(s.nunique(dropna=True)),
            "clave": "+".join(clave) if clave else "",
            "n_dup_clave": n_dup_clave,
            "pct_dup_clave": pct(n_dup_clave, total) if n_dup_clave is not None else None,
            "n_dup_fila": n_dup_fila,
            "pct_dup_fila": pct(n_dup_fila, total),
            "observacion": "; ".join(obs),
        })
    return filas


def auditar_tabla(tabla: str, df: pd.DataFrame, validos_ine: Set[str],
                  ccaa_ref: Set[str], prov_ref: Set[str]) -> Tuple[List[Dict[str, object]], Dict[str, object], List[str]]:
    """Devuelve (filas por columna, resumen de la tabla, hallazgos en texto)."""
    clave = clave_de(tabla)
    n_dup_k = duplicados_clave(df, clave)
    n_dup_f = duplicados_fila(df)
    cols = auditar_columnas(tabla, df, clave, n_dup_k, n_dup_f, validos_ine, ccaa_ref, prov_ref)
    total = len(df)

    vacios = [(c["columna"], c["pct_vacios"]) for c in cols]
    atip = [(c["columna"], c["pct_atipicos_iqr"]) for c in cols if c["pct_atipicos_iqr"] is not None]
    col_vac = max(vacios, key=lambda t: t[1]) if vacios else ("-", 0.0)
    col_at = max(atip, key=lambda t: t[1]) if atip else ("-", None)
    media_vac = round(sum(v for _, v in vacios) / len(vacios), 2) if vacios else 0.0

    resumen = {
        "tabla": tabla,
        "filas": total,
        "columnas": len(df.columns),
        "clave": "+".join(clave) if clave else "-",
        "n_dup_clave": n_dup_k,
        "pct_dup_clave": pct(n_dup_k, total) if n_dup_k is not None else None,
        "n_dup_fila": n_dup_f,
        "pct_dup_fila": pct(n_dup_f, total),
        "pct_vacios_medio": media_vac,
        "col_mas_vacios": col_vac[0],
        "pct_col_mas_vacios": col_vac[1],
        "col_mas_atipicos": col_at[0],
        "pct_col_mas_atipicos": col_at[1],
    }

    hallazgos = []
    if n_dup_k:
        hallazgos.append(f"{tabla}: {n_dup_k:,} filas ({_texto(pct(n_dup_k, total), 2)} %) repiten la clave "
                         f"{'+'.join(clave)}.".replace(",", "."))
    if n_dup_f:
        hallazgos.append(f"{tabla}: {n_dup_f} filas duplicadas de forma completa.")
    peores_vacios = sorted((c for c in cols if c["pct_vacios"] >= UMBRAL_VACIOS_HALLAZGO),
                           key=lambda c: -c["pct_vacios"])[:2]
    peores_atip = sorted((c for c in cols if (c["pct_atipicos_iqr"] or 0) >= UMBRAL_ATIPICOS_HALLAZGO),
                         key=lambda c: -c["pct_atipicos_iqr"])[:1]
    for c in peores_vacios:
        hallazgos.append(f"{tabla}.{c['columna']}: {_texto(c['pct_vacios'])} % de vacíos.")
    for c in peores_atip:
        hallazgos.append(f"{tabla}.{c['columna']}: {_texto(c['pct_atipicos_iqr'])} % de atípicos por IQR "
                         f"(mediana {_texto(c['mediana'])}, máximo {_texto(c['maximo'])}).")
    for c in cols:
        if c["columna"] in ("ccaa", "provincia") and "no casan con municipio_geografia (0)" not in c["observacion"]:
            hallazgos.append(f"{tabla}.{c['columna']}: nombres que no casan con municipio_geografia: "
                             f"{c['observacion'].split(': ', 1)[-1]}.")
        if c["columna"] == "ine":
            fmt, fuera = check_ine(df["ine"], validos_ine)
            if fmt or fuera:
                hallazgos.append(f"{tabla}.ine: {fmt} con formato distinto de 5 dígitos y {fuera} "
                                 f"fuera de municipio_geografia.")

    if "anio" in df.columns and clave and "ine" in clave:
        falt, con, n = huecos_temporales(df, ["ine"], "anio", "A")
        hallazgos.append(f"{tabla}: {falt} años faltantes en {con} de {n} municipios "
                         f"(rango de cada municipio).")
    if "mes" in df.columns:
        falt, _con, _n = huecos_temporales(df, [], "mes", "M")
        hallazgos.append(f"{tabla}: {falt} meses faltantes entre el primero y el último.")
    if "ccaa" in df.columns and "anio" in df.columns and "indicador" in df.columns:
        falt, con, n = huecos_temporales(df, ["ccaa", "grupo", "indicador"], "anio", "A")
        hallazgos.append(f"{tabla}: {falt} años faltantes en {con} de {n} series ccaa x grupo x indicador.")
    if "datetime_utc" in df.columns:
        grupo = "tipo" if "tipo" in df.columns else None
        falt, con, n = huecos_temporales(df, [grupo] if grupo else [], "datetime_utc", "H")
        hallazgos.append(f"{tabla}: {falt} horas faltantes en {con} de {n} series"
                         f"{' (por tipo)' if grupo else ''}.")
        hpd = horas_por_dia(df, "datetime_utc", grupo)
        if hpd:
            hallazgos.append(f"{tabla}: {hpd['dias_distinto_24']} de {hpd['dias']} días-serie (UTC) "
                             f"({_texto(hpd['pct_dias_distinto_24'])} %) tienen menos o más de 24 horas "
                             f"(entre {hpd['min_horas']} y {hpd['max_horas']} horas).")
        valor = columna_precio(df)
        anual = drift_precio_anual(df, valor) if valor else None
        if anual is not None and not anual.empty:
            for tipo, g in anual.groupby("tipo"):
                ini, fin = g.iloc[0], g.iloc[-1]
                hallazgos.append(f"Drift {tabla} ({valor}, {tipo}): media {int(ini['anio'])} = "
                                 f"{_texto(float(ini['media']))}, media {int(fin['anio'])} = "
                                 f"{_texto(float(fin['media']))} (solo años con >= 8.000 horas).")
    if tabla == "municipio_poblacion_serie":
        d = drift_poblacion(df)
        if d:
            hallazgos.append(f"Drift población 2015 vs 2025 ({d['municipios']:,} municipios con ambos años): "
                             f"mediana {_texto(d['mediana_ini'], 0)} -> {_texto(d['mediana_fin'], 0)}; "
                             f"pierden población el {_texto(d['pct_pierden'])} %; "
                             f"variación mediana {_texto(d['mediana_variacion_pct'])} %.".replace(",", "."))
        else:
            hallazgos.append("Drift población 2015 vs 2025: no disponible (faltan años o la columna).")
    return cols, resumen, hallazgos


# ---------------------------------------------------------------------------
# Series de las previsiones
# ---------------------------------------------------------------------------

# tabla -> (columna de fecha, frecuencia, columnas de grupo, {columna: (mínimo, máximo) físico}, meses mínimos)
# Meses mínimos: los modelos piden 36 meses de historia en el 60 % de entrenamiento -> 60 meses de serie.
SERIES: Dict[str, Tuple[str, str, List[str], Dict[str, Tuple[float, float]], int]] = {
    "serie_precio_electricidad": ("mes", "M", [], {"precio_eur_mwh": (-50, 1000)}, 60),
    "serie_co2_electricidad": ("mes", "M", [], {"factor_kgco2_mwh": (0, 1200), "pct_renovable": (0, 100)}, 60),
    "serie_gas": ("mes", "M", [], {"precio_eur_mwh": (0, 400)}, 60),
    "serie_agua_ipc": ("mes", "M", [], {"ipc_agua": (0, 300)}, 60),
    "clima_mensual_puntos": ("mes", "M", ["lat", "lon"],
                             {"temp_media_c": (-30, 45), "temp_max_media_c": (-25, 50), "precipitacion_mm": (0, 1500),
                              "humedad_media_pct": (0, 100), "dias_calor_extremo": (0, 31), "dias_free_cooling": (0, 31)},
                             120),
    "precio_diario": ("fecha", "D", ["tipo"], {"precio_medio": (-50, 1000)}, 0),
}
SALTO_MAD = 8.0   # un cambio de un periodo al siguiente mayor que 8 MAD se marca como salto


def saltos(serie: pd.Series, umbral: float = SALTO_MAD) -> int:
    """Cambios entre periodos seguidos que se salen mucho de lo normal (robusto: mediana y MAD)."""
    d = serie.astype(float).diff().dropna()
    if len(d) < 6:
        return 0
    # Escala robusta; si la serie se mueve a escalones (IPC: muchos meses sin cambio) la MAD es casi 0
    # y todo parecería un salto, así que no se baja de la mitad de la desviación típica.
    escala = max(1.4826 * (d - d.median()).abs().median(), 0.5 * d.std())
    distintos = d[d != 0]
    if len(distintos) and (d == 0).mean() > 0.5:          # serie a escalones: se mide el tamaño típico del escalón
        escala = max(escala, float(distintos.abs().median()))
    if not escala:
        return 0
    return int(((d - d.median()).abs() > umbral * escala).sum())


def auditar_serie(tabla: str, df: pd.DataFrame, hoy: Optional[pd.Timestamp] = None) -> Dict[str, object]:
    """Rango temporal, huecos, duplicados, valores imposibles, saltos y antigüedad de una serie."""
    col, freq, grupo, rangos, minimo = SERIES[tabla]
    hoy = hoy or pd.Timestamp.today().normalize()
    fechas = pd.to_datetime(df[col])
    periodos = fechas.dt.to_period(freq)
    n_periodos = int(periodos.nunique())
    falt, con, n_series = huecos_temporales(df.assign(**{col: fechas}), grupo, col, freq)
    fuera = {c: int(((df[c] < lo) | (df[c] > hi)).sum()) for c, (lo, hi) in rangos.items() if c in df}
    principal = next(iter(rangos))
    if grupo:
        n_saltos = int(df.sort_values(col).groupby(grupo)[principal].apply(saltos).sum())
    else:
        n_saltos = saltos(df.sort_values(col)[principal])
    ultimo = fechas.max()
    edad = (hoy.to_period("M") - ultimo.to_period("M")).n if pd.notna(ultimo) else None
    return {"tabla": tabla, "desde": fechas.min().date().isoformat(), "hasta": ultimo.date().isoformat(),
            "periodos": n_periodos, "series": n_series, "huecos": falt,
            "dup_clave": duplicados_clave(df, clave_de(tabla)) or 0,
            "fuera_de_rango": sum(fuera.values()), "detalle_rango": fuera, "saltos": n_saltos,
            "meses_desde_ultimo": edad, "corta": bool(minimo and freq == "M" and n_periodos < minimo),
            "minimo": minimo}


def hallazgos_series(res: List[Dict[str, object]]) -> List[str]:
    out = []
    for r in res:
        if r["corta"]:
            out.append(f"{r['tabla']}: solo {r['periodos']} meses ({r['desde']} a {r['hasta']}); los modelos "
                       f"necesitan al menos {r['minimo']} para entrenar con el 60 %.")
        if r["huecos"]:
            out.append(f"{r['tabla']}: {r['huecos']} periodos faltantes dentro de su rango.")
        if r["fuera_de_rango"]:
            out.append(f"{r['tabla']}: {r['fuera_de_rango']} valores fuera del rango físico {r['detalle_rango']}.")
        if r["meses_desde_ultimo"] is not None and r["meses_desde_ultimo"] > 2:
            out.append(f"{r['tabla']}: el último dato es de {r['hasta']} ({r['meses_desde_ultimo']} meses).")
    return out


def tabla_series_md(res: List[Dict[str, object]]) -> List[str]:
    lineas = ["", "## 6. Series de las previsiones", "",
              "Comprobaciones específicas de las series que usan la comparación de modelos y las previsiones "
              "a 10 años: periodos que faltan, duplicados por fecha, valores fuera del rango físico, saltos "
              f"bruscos (cambio de un periodo al siguiente mayor que {_texto(SALTO_MAD, 0)} veces la MAD) "
              "y antigüedad del último dato. Los saltos no son errores por sí solos (la crisis de precios de "
              "2022 es real): se señalan para revisarlos.", "",
              "| Serie | Desde | Hasta | Periodos | Huecos | Dup. fecha | Fuera de rango | Saltos | Meses desde el último | ¿Suficiente? |",
              "|---|---|---|---:|---:|---:|---:|---:|---:|---|"]
    for r in res:
        suf = f"no (< {r['minimo']} meses)" if r["corta"] else "sí"
        lineas.append(_fila_md([f"`{r['tabla']}`", r["desde"], r["hasta"], r["periodos"], r["huecos"],
                                r["dup_clave"], r["fuera_de_rango"], r["saltos"], r["meses_desde_ultimo"], suf]))
    return lineas


# ---------------------------------------------------------------------------
# Salidas
# ---------------------------------------------------------------------------

COLUMNAS_CSV = [
    "tabla", "columna", "tipo", "filas", "n_vacios", "pct_vacios", "es_numerica",
    "n_atipicos_iqr", "pct_atipicos_iqr", "minimo", "mediana", "maximo",
    "valores_unicos", "clave", "n_dup_clave", "pct_dup_clave", "n_dup_fila",
    "pct_dup_fila", "observacion",
]


def escribir_csv(filas: List[Dict[str, object]]) -> None:
    CSV_OUT.parent.mkdir(parents=True, exist_ok=True)
    with CSV_OUT.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNAS_CSV)
        w.writeheader()
        for f in filas:
            w.writerow({k: ("" if f.get(k) is None else f.get(k)) for k in COLUMNAS_CSV})


def _fila_md(valores: Iterable[object]) -> str:
    return "| " + " | ".join(str(v) for v in valores) + " |"


# Decisiones tomadas a partir de los hallazgos (se añaden tal cual al informe)
DECISIONES = [
    "- **Nombres de CCAA**: los nudos de REE traían «Comunidad Valenciana» e «Islas Baleares»; "
    "`src/etl/ree_nudos.py` los normaliza a los de la geografía. Era el único error real.",
    "- **Atípicos**: se conservan. Son valores reales de distribuciones muy sesgadas (Madrid, "
    "campus de hiperescala, nudos de 400 kV), no errores de captura. Para el modelo se usará "
    "transformación logarítmica en las variables de conteo, población y MW.",
    "- **Vacíos estructurales** (potencia de los CPD, datos de PeeringDB, margen de REE, renta "
    "mediana): no se imputan en silver porque la fuente no publica el dato. Si el modelo los "
    "necesita, se imputan solo con el conjunto de entrenamiento.",
    "- **Duplicados**: 0 por clave en todas las tablas. El precio spot llega en cuartos de hora "
    "desde oct-2025: se agrega a media horaria. El precio se guarda en UTC para que los cambios "
    "de hora no creen duplicados; los 4 días-serie con menos de 24 horas UTC son el primer y el "
    "último día de la serie.",
    "- **Municipios sin padrón** (3) y territorios sin población: se conservan con nulos para no "
    "perder ningún código INE.",
    "- **Datos del enunciado (2026-11-30)**: NASA POWER usa -999 como «sin dato» -> nulo. "
    "Aqueduct usa -9999 (Canarias, riesgo de sequía y global) -> nulo, sin imputar. La cobertura "
    "de banda ancha trae ruido de coma flotante (1,000000004): se recorta a 0-1 y se pasa a %. "
    "En la NCSE-02 los municipios no listados tienen ab < 0,04 g: se guarda 0 con "
    "`ncse02_listado = False` (no es un vacío). Los 32 municipios sin código en la capa del IGN "
    "y los centroides fuera de los polígonos (costa) se asignan por punto en polígono o por el "
    "polígono más cercano (columna `*_asignacion`). Incendios: un registro por `id` (el más "
    "actualizado) y solo años completos 2016-2025. Las cifras del INE con punto de miles se "
    "convierten a número; el secreto estadístico queda como nulo.",
]


def escribir_md(resumenes: List[Dict[str, object]], bronze_rows: List[Tuple],
                hallazgos: List[str], pendientes: List[str],
                series: Optional[List[Dict[str, object]]] = None) -> None:
    lineas = [
        "# 04 · Calidad de datos de la capa silver",
        "",
        "Auditoría de todas las tablas de `data/silver/` (filas, claves, duplicados, vacíos, "
        "atípicos por IQR, nombres, huecos temporales y drift simple). La genera "
        "`src/quality/audit_silver.py` (solo lectura sobre `data/`).",
        "",
        "Reproducir desde la raíz del proyecto:",
        "",
        "```bash",
        ".venv/Scripts/python.exe -m src.quality.audit_silver",
        "```",
        "",
        "Detalle por columna en `docs/calidad/calidad_columnas.csv`. Los atípicos usan la regla del "
        "IQR (fuera de Q1 - 1,5·IQR y Q3 + 1,5·IQR). Un atípico no es necesariamente un error: en "
        "población o precios suelen ser valores reales.",
        "",
        "## 1. Cómo se genera",
        "",
        "- Lee cada `data/silver/*.parquet` existente; ignora `_csv_antiguo/` y los temporales.",
        "- Clave por tabla: `municipio_*` por `ine`; el resto según el mapa del script.",
        "- Vacío = nulo o cadena vacía. Numéricas: mínimo, mediana y máximo.",
        "- Comprobaciones: `ine` de 5 dígitos y presente en `municipio_geografia`; `ccaa` y "
        "`provincia` frente a los nombres de `municipio_geografia`.",
        "",
        "## 2. Resumen por tabla silver",
        "",
        "| Tabla | Filas | Clave | Dup. clave | % vacíos medio | Columna con más vacíos | Columna con más atípicos |",
        "|---|---:|---|---:|---:|---|---|",
    ]
    for r in resumenes:
        dup = f"{r['n_dup_clave']} ({_texto(r['pct_dup_clave'])} %)" if r["n_dup_clave"] is not None else "-"
        vac = f"{r['col_mas_vacios']} ({_texto(r['pct_col_mas_vacios'])} %)"
        at = (f"{r['col_mas_atipicos']} ({_texto(r['pct_col_mas_atipicos'])} %)"
              if r["pct_col_mas_atipicos"] is not None else "-")
        lineas.append(_fila_md([r["tabla"], f"{r['filas']:,}".replace(",", "."), r["clave"], dup,
                                f"{_texto(r['pct_vacios_medio'])} %", vac, at]))
    if pendientes:
        lineas += ["", "Pendientes (aún no existen en silver): " + ", ".join(f"`{p}`" for p in pendientes) + "."]

    lineas += [
        "",
        "## 3. Estado de bronze",
        "",
        "Bronze no se borra ni se modifica. Esta tabla indica qué parte está limpia en silver. "
        "Las decisiones de limpieza las toma el coordinador.",
        "",
        "| Carpeta bronze | Qué es | Tabla(s) silver que la usan | Estado |",
        "|---|---|---|---|",
    ]
    for carpeta, que, tablas, estado, _nota in bronze_rows:
        lineas.append(_fila_md([f"`{carpeta}`", que, tablas, estado]))
    notas = [f"- `{c}`: {n}." for c, _q, _t, _e, n in bronze_rows if n]
    if notas:
        lineas += ["", "Notas sobre contenido no usado:", ""] + notas

    lineas += ["", "## 4. Hallazgos", ""]
    if hallazgos:
        lineas += [f"- {h}" for h in hallazgos]
    else:
        lineas.append("- Sin hallazgos por encima de los umbrales.")
    lineas += ["", "## 5. Decisiones de limpieza (2026-11-28)", ""] + DECISIONES
    if series:
        lineas += tabla_series_md(series)
    lineas.append("")
    MD_OUT.parent.mkdir(parents=True, exist_ok=True)
    MD_OUT.write_text("\n".join(lineas), encoding="utf-8")


# ---------------------------------------------------------------------------
# Programa principal
# ---------------------------------------------------------------------------

def _referencias() -> Tuple[Set[str], Set[str], Set[str]]:
    """Códigos INE, CCAA y provincias válidos según municipio_geografia."""
    if not GEOGRAFIA.exists():
        return set(), set(), set()
    g = pd.read_parquet(GEOGRAFIA)
    return (set(g["ine"].dropna().astype(str)),
            set(g["ccaa"].dropna().astype(str)),
            set(g["provincia"].dropna().astype(str)))


def main() -> int:
    if not SILVER.exists():
        print(f"No existe {SILVER}")
        return 1
    validos_ine, ccaa_ref, prov_ref = _referencias()
    if not validos_ine:
        print("Aviso: no se encuentra municipio_geografia.parquet; las comprobaciones de INE y nombres se omiten.")

    parquets = sorted(p for p in SILVER.glob("*.parquet") if "tmp" not in p.name.lower())
    todas_filas: List[Dict[str, object]] = []
    resumenes: List[Dict[str, object]] = []
    hallazgos: List[str] = []
    for ruta in parquets:
        tabla = ruta.stem
        try:
            df = pd.read_parquet(ruta)
        except Exception as exc:  # un parquet corrupto no debe parar la auditoría
            hallazgos.append(f"{tabla}: no se pudo leer ({type(exc).__name__}).")
            print(f"[omitida] {tabla}: {exc}")
            continue
        cols, resumen, hall = auditar_tabla(tabla, df, validos_ine, ccaa_ref, prov_ref)
        todas_filas.extend(cols)
        resumenes.append(resumen)
        hallazgos.extend(hall)
        print(f"[ok] {tabla}: {len(df):,} filas, {len(df.columns)} columnas".replace(",", "."))

    existentes = {p.stem for p in parquets}
    pendientes = [t for t in TABLAS_ESPERADAS if t not in existentes]
    if pendientes:
        print("Pendientes (no existen aún): " + ", ".join(pendientes))

    series = []
    for tabla in SERIES:
        ruta = SILVER / f"{tabla}.parquet"
        if ruta.exists():
            series.append(auditar_serie(tabla, pd.read_parquet(ruta)))
    hallazgos.extend(hallazgos_series(series))

    escribir_csv(todas_filas)
    escribir_md(resumenes, BRONZE, hallazgos, pendientes, series)
    print(f"Escritos: {CSV_OUT} y {MD_OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
