"""
Series mensuales para los modelos de previsión F2-F6 (src/models/prevision.py): bronze -> silver.

Salidas (data/silver/):
- serie_precio_electricidad.parquet: precio medio mensual del mercado spot (REE,
  desde 2014; sale de ree_precio_hora.parquet, que hay que regenerar antes con
  python -m src.etl.electricidad).
- serie_co2_electricidad.parquet: factor de emisión de la generación nacional
  (kg CO2/MWh) y % de generación renovable, mes a mes desde 2015 (REE).
- serie_gas.parquet: índice MIBGAS-ES medio mensual (€/MWh) desde 2016.
- serie_agua_ipc.parquet: IPC del agua de red (base 2021 = 100) desde 2002 (INE).
- precios_empresa_eurostat.parquet: precio semestral de electricidad y gas para
  empresas (Eurostat nrg_pc_205 y nrg_pc_203), por banda de consumo e impuestos.
- clima_refrigeracion_puntos.parquet: los 150 puntos de NASA POWER mes a mes con
  lo que decide la refrigeración del CPD: temperatura media, máxima del mes,
  bulbo húmedo medio y máximo (fórmula de Stull) y días con más de 35 ºC.

La demanda mensual (F1) ya está en silver (ree_demanda_mensual.parquet).
Uso: python -m src.etl.series_modelos
"""
from __future__ import annotations

import json
import re
import unicodedata

import numpy as np
import pandas as pd

from config.settings import PROCESSED_DIR, RAW_DIR
from src.etl.clima_historico import carpeta_periodo, serie_diaria
from src.etl.common import logged_etl, write_parquet_atomic
from src.ingest.common import DataValidationError, log

PRECIO_HORA = PROCESSED_DIR / "ree_precio_hora.parquet"
CO2_DIR = RAW_DIR / "ree_co2" / "nacional_mensual"
MIBGAS_DIR = RAW_DIR / "mibgas"
IPC_AGUA = RAW_DIR / "ine_ipc" / "agua_red_IPC291827.json"
EUROSTAT_DIR = RAW_DIR / "eurostat"

OUT_PRECIO = PROCESSED_DIR / "serie_precio_electricidad.parquet"
OUT_CO2 = PROCESSED_DIR / "serie_co2_electricidad.parquet"
OUT_GAS = PROCESSED_DIR / "serie_gas.parquet"
OUT_AGUA = PROCESSED_DIR / "serie_agua_ipc.parquet"
OUT_EUROSTAT = PROCESSED_DIR / "precios_empresa_eurostat.parquet"
OUT_CLIMA = PROCESSED_DIR / "clima_refrigeracion_puntos.parquet"

UMBRAL_CALOR_C = 35.0
MIN_DIAS_MES = 25          # un mes de clima con menos días con dato no se usa
MIN_DIAS_PRECIO = 20       # ni un mes de precios con menos de 20 días
RENOVABLES = {"hidraulica", "hidroeolica", "eolica", "solar fotovoltaica", "solar termica",
              "otras renovables", "residuos renovables", "biocombustibles"}


def _norm(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", t).strip()


def _mes(fecha: str) -> pd.Timestamp:
    """'2015-01-01T00:00:00.000+01:00' -> 2015-01-01 (se ignora la zona: es el mes)."""
    return pd.Timestamp(fecha[:7] + "-01")


# ------------------------------------------------------------------ electricidad
def precio_mensual(horas: pd.DataFrame) -> pd.DataFrame:
    """Precio horario spot -> media mensual (solo meses con al menos MIN_DIAS_PRECIO días)."""
    spot = horas[horas["tipo"] == "spot"].copy()
    spot["mes"] = pd.to_datetime(spot["fecha"]).dt.to_period("M").dt.to_timestamp()
    g = spot.groupby("mes")
    out = pd.DataFrame({"precio_eur_mwh": g["precio_eur_mwh"].mean(),
                        "dias": g["fecha"].nunique(), "horas": g["precio_eur_mwh"].count()})
    out = out[out["dias"] >= MIN_DIAS_PRECIO].reset_index()
    return out.round({"precio_eur_mwh": 3})


def _valores(payload: dict) -> dict[str, pd.Series]:
    """Respuesta REData -> {título normalizado: serie mensual}."""
    series = {}
    for item in payload.get("included", []):
        vals = item["attributes"]["values"]
        series[_norm(item["attributes"]["title"])] = pd.Series(
            {_mes(v["datetime"]): v["value"] for v in vals}, dtype=float)
    return series


def co2_mensual(emisiones: list[dict], generacion: list[dict]) -> pd.DataFrame:
    """Factor de emisión (kg CO2/MWh) y % renovable de la generación nacional, mes a mes."""
    vacia = pd.Series(dtype=float)
    em = pd.concat([_valores(p).get("total tco2 eq.", vacia) for p in emisiones])
    gen = [_valores(p) for p in generacion]
    total = pd.concat([g.get("generacion total", vacia) for g in gen])
    renov = pd.concat([pd.concat([v for k, v in g.items() if k in RENOVABLES], axis=1).sum(axis=1)
                       for g in gen])
    df = pd.DataFrame({"emisiones_tco2": em.groupby(level=0).sum(),
                       "generacion_mwh": total.groupby(level=0).sum(),
                       "generacion_renovable_mwh": renov.groupby(level=0).sum()}).dropna()
    df = df[df["generacion_mwh"] > 0]
    df["factor_kgco2_mwh"] = 1000 * df["emisiones_tco2"] / df["generacion_mwh"]
    df["pct_renovable"] = 100 * df["generacion_renovable_mwh"] / df["generacion_mwh"]
    return df.rename_axis("mes").reset_index().round(3)


# ------------------------------------------------------------------ gas y agua
def _columna_indice(columnas) -> str:
    """El nombre de la columna del índice cambia: 'MIBGAS Index' (2016-2017) o 'MIBGAS-ES Index'."""
    for c in columnas:
        n = _norm(str(c))
        if n.startswith("mibgas-es index") or n.startswith("mibgas index"):
            return c
    raise DataValidationError(f"MIBGAS: no encuentro la columna del índice en {list(columnas)}")


def gas_mensual(ficheros) -> pd.DataFrame:
    """Excels anuales de MIBGAS -> índice MIBGAS-ES medio mensual."""
    diarios = []
    for f in ficheros:
        libro = pd.ExcelFile(f, engine="openpyxl")
        hoja = next((h for h in libro.sheet_names if "indic" in _norm(h) or "index" in _norm(h)), None)
        if hoja is None:
            raise DataValidationError(f"{f.name}: sin hoja de índices")
        d = pd.read_excel(libro, sheet_name=hoja)
        col = _columna_indice(d.columns)
        diarios.append(d[["Delivery day", col]].set_axis(["dia", "precio_eur_mwh"], axis=1))
    d = pd.concat(diarios)
    d["dia"] = pd.to_datetime(d["dia"], errors="coerce")
    d["precio_eur_mwh"] = pd.to_numeric(d["precio_eur_mwh"], errors="coerce")
    d = d.dropna().drop_duplicates("dia", keep="last")
    d["mes"] = d["dia"].dt.to_period("M").dt.to_timestamp()
    g = d.groupby("mes")
    out = pd.DataFrame({"precio_eur_mwh": g["precio_eur_mwh"].mean(), "dias": g["dia"].count()})
    out = out[out["dias"] >= MIN_DIAS_PRECIO].reset_index()
    return out.round({"precio_eur_mwh": 3})


def agua_mensual(payload: dict) -> pd.DataFrame:
    filas = [{"mes": pd.Timestamp(year=int(d["Anyo"]), month=int(d["FK_Periodo"]), day=1),
              "ipc_agua": float(d["Valor"])} for d in payload["Data"] if d.get("Valor") is not None]
    return pd.DataFrame(filas).sort_values("mes").drop_duplicates("mes").reset_index(drop=True)


def eurostat_tabla(payload: dict, energia: str) -> pd.DataFrame:
    """JSON-stat de Eurostat -> tabla larga (semestre, banda de consumo, impuestos, €/kWh)."""
    dims, tam = payload["id"], payload["size"]
    cats = {d: sorted(payload["dimension"][d]["category"]["index"].items(), key=lambda kv: kv[1]) for d in dims}
    filas = []
    for k, v in payload["value"].items():
        resto, pos = int(k), {}
        for d, n in zip(reversed(dims), reversed(tam)):
            pos[d] = cats[d][resto % n][0]
            resto //= n
        filas.append({"energia": energia, "semestre": pos["time"], "banda": pos["nrg_cons"],
                      "impuestos": pos["tax"], "eur_kwh": float(v)})
    return pd.DataFrame(filas).sort_values(["banda", "impuestos", "semestre"]).reset_index(drop=True)


# ------------------------------------------------------------------ clima
def bulbo_humedo(t, hr):
    """Temperatura de bulbo húmedo (ºC) con la fórmula de Stull (2011): error < 1 ºC entre
    5 % y 99 % de humedad. Es lo que limita la refrigeración evaporativa y adiabática."""
    hr = np.clip(hr, 5, 99)
    return (t * np.arctan(0.151977 * np.sqrt(hr + 8.313659)) + np.arctan(t + hr)
            - np.arctan(hr - 1.676331) + 0.00391838 * hr ** 1.5 * np.arctan(0.023101 * hr) - 4.686035)


def clima_refrigeracion(d: pd.DataFrame) -> pd.DataFrame:
    """Serie diaria de un punto -> una fila por mes con las variables de refrigeración."""
    d = d.assign(tw=bulbo_humedo(d["T2M"], d["RH2M"]))
    g = d.groupby(d.index.to_period("M"))
    out = pd.DataFrame({
        "temp_media_c": g["T2M"].mean(),
        "temp_max_mes_c": g["T2M_MAX"].max(),
        "bulbo_humedo_medio_c": g["tw"].mean(),
        "bulbo_humedo_max_c": g["tw"].max(),
        "dias_mas_35c": g["T2M_MAX"].apply(lambda s: int((s > UMBRAL_CALOR_C).sum())),
        "dias_con_dato": g["T2M"].count(),
    })
    out = out[out["dias_con_dato"] >= MIN_DIAS_MES].drop(columns="dias_con_dato")
    out.index = out.index.to_timestamp()
    return out.rename_axis("mes").reset_index()


def clima_puntos() -> pd.DataFrame:
    carpeta = carpeta_periodo()
    if carpeta is None:
        raise FileNotFoundError("Sin datos de NASA POWER (python -m src.ingest.run_all --only clima_historico)")
    tablas = []
    for f in sorted(carpeta.glob("*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        lon, lat, alt = j["geometry"]["coordinates"]
        m = clima_refrigeracion(serie_diaria(j["properties"]["parameter"]))
        tablas.append(m.assign(lat=lat, lon=lon, altitud_m=alt))
    out = pd.concat(tablas, ignore_index=True)
    num = out.select_dtypes("number").columns.difference(["lat", "lon"])
    return out.round({c: 3 for c in num})


# ------------------------------------------------------------------ run
@logged_etl("series_modelos", "ree+ree_co2+mibgas+ine_ipc+eurostat+nasa_power",
            [PRECIO_HORA, CO2_DIR, MIBGAS_DIR, IPC_AGUA, EUROSTAT_DIR],
            [OUT_PRECIO, OUT_CO2, OUT_GAS, OUT_AGUA, OUT_EUROSTAT, OUT_CLIMA])
def run() -> None:
    def leer(f):
        return json.loads(f.read_text(encoding="utf-8"))

    p = precio_mensual(pd.read_parquet(PRECIO_HORA))
    write_parquet_atomic(p, OUT_PRECIO)
    log.info("Precio eléctrico: %d meses (%s a %s)", len(p), p["mes"].min().date(), p["mes"].max().date())

    c = co2_mensual([leer(f) for f in sorted(CO2_DIR.glob("emisiones_*.json"))],
                    [leer(f) for f in sorted(CO2_DIR.glob("generacion_*.json"))])
    write_parquet_atomic(c, OUT_CO2)
    log.info("CO2: %d meses (%s a %s)", len(c), c["mes"].min().date(), c["mes"].max().date())

    g = gas_mensual(sorted(MIBGAS_DIR.glob("MIBGAS_Data_*.xlsx")))
    write_parquet_atomic(g, OUT_GAS)
    log.info("Gas: %d meses (%s a %s)", len(g), g["mes"].min().date(), g["mes"].max().date())

    a = agua_mensual(leer(IPC_AGUA))
    write_parquet_atomic(a, OUT_AGUA)
    log.info("Agua (IPC): %d meses (%s a %s)", len(a), a["mes"].min().date(), a["mes"].max().date())

    e = pd.concat([eurostat_tabla(leer(EUROSTAT_DIR / "nrg_pc_205_ES.json"), "electricidad"),
                   eurostat_tabla(leer(EUROSTAT_DIR / "nrg_pc_203_ES.json"), "gas")], ignore_index=True)
    write_parquet_atomic(e, OUT_EUROSTAT)
    log.info("Eurostat: %d filas", len(e))

    cl = clima_puntos()
    write_parquet_atomic(cl, OUT_CLIMA)
    log.info("Clima de refrigeración: %d puntos x %d meses",
             cl[["lat", "lon"]].drop_duplicates().shape[0], cl["mes"].nunique())


if __name__ == "__main__":
    run()
