"""
Datos eléctricos de REE (API REData): bronze (JSON crudo) -> silver (Parquet limpio).

Fuentes (data/bronze/ree/, descargadas por src/ingest):
- precios_hora/AAAA_MM.json: precio horario PVPC y precio del mercado spot (ene-2024 a nov-2026).
  Desde el 1-oct-2025 el spot llega en cuartos de hora; se agregan a hora (media de los cuartos).
- demanda_nacional/AAAA.json: demanda eléctrica nacional mensual (MWh), 2014-2026.
- ccaa/{geo_id}_{tipo}.json: demanda, generación por tecnología y renovable/no renovable
  por comunidad autónoma, anual 2021-2025 (MWh).

Salidas (data/silver/):
- ree_precio_hora.parquet: datetime_utc, fecha, hora_local, tipo (pvpc|spot), precio_eur_mwh.
  La hora UTC se calcula con el offset del propio texto, así que los días de cambio de hora
  (23 o 25 horas) no generan duplicados falsos.
- ree_demanda_mensual.parquet: mes (día 1), demanda_mwh.
- ree_ccaa_anual.parquet: cod_ccaa, ccaa, anio, grupo (demanda|generacion|renovable),
  indicador, valor_mwh. Los nombres de CCAA se unen por nombre normalizado con
  data/silver/municipio_geografia.parquet. Se descarta la serie "Generación total".

Uso: .venv/Scripts/python.exe -m src.etl.electricidad
"""
from __future__ import annotations

import json
import unicodedata
from typing import Any

import pandas as pd

from config.settings import PROCESSED_DIR, RAW_DIR
from src.etl.common import logged_etl, write_parquet_atomic
from src.ingest.common import log

REE_DIR = RAW_DIR / "ree"
PRECIOS_DIR = REE_DIR / "precios_hora"
DEMANDA_DIR = REE_DIR / "demanda_nacional"
CCAA_DIR = REE_DIR / "ccaa"
GEOGRAFIA = PROCESSED_DIR / "municipio_geografia.parquet"

OUT_PRECIOS = PROCESSED_DIR / "ree_precio_hora.parquet"
OUT_DEMANDA = PROCESSED_DIR / "ree_demanda_mensual.parquet"
OUT_CCAA = PROCESSED_DIR / "ree_ccaa_anual.parquet"

TIPOS_PRECIO = {"pvpc": "pvpc", "precio mercado spot": "spot"}
GRUPO_POR_TIPO = {
    "evolucion": "demanda",
    "estructura-generacion": "generacion",
    "evolucion-renovable-no-renovable": "renovable",
}
TOTAL_GENERACION = "generacion total"
ZONA_LOCAL = "Europe/Madrid"


def normalizar_nombre(texto: str) -> str:
    """Minúsculas, sin acentos y con espacios colapsados. Se usa para unir nombres."""
    sin_acentos = "".join(c for c in unicodedata.normalize("NFKD", texto)
                          if not unicodedata.combining(c))
    return " ".join(sin_acentos.lower().split())


def _series(payload: dict[str, Any]) -> list[tuple[str, list[dict[str, Any]]]]:
    """Devuelve (titulo, valores) de cada serie de una respuesta REData.

    Algunas series traen los valores anidados en attributes.content[*].attributes.values;
    en ese caso el título es el de la subserie si lo tiene, o el de la serie padre.
    """
    salida = []
    for serie in payload.get("included", []) or []:
        attrs = serie.get("attributes", {}) or {}
        titulo = attrs.get("title") or serie.get("type") or ""
        if attrs.get("values"):
            salida.append((titulo, attrs["values"]))
        for item in attrs.get("content") or []:
            item_attrs = item.get("attributes", {}) or {}
            if item_attrs.get("values"):
                salida.append((item_attrs.get("title") or titulo, item_attrs["values"]))
    return salida


def parse_precios(payload: dict[str, Any]) -> list[tuple[str, str, float | None]]:
    """Filas (datetime con offset, tipo, precio) de un JSON mensual de precios."""
    filas = []
    for titulo, valores in _series(payload):
        tipo = TIPOS_PRECIO.get(normalizar_nombre(titulo))
        if tipo is None:
            log.info("Precios: serie descartada por no ser PVPC ni spot: %r", titulo)
            continue
        for valor in valores:
            filas.append((valor["datetime"], tipo, valor.get("value")))
    return filas


def build_precios(filas: pd.DataFrame) -> pd.DataFrame:
    """Convierte las filas crudas a la tabla silver de precios horarios.

    - datetime_utc se parsea con el offset del texto (+01:00 / +02:00).
    - Duplicados exactos (mismo instante y tipo) se eliminan antes de agregar.
    - Spot a cuartos de hora: se agrega a hora con la media de sus cuartos.
    """
    if filas.empty:
        raise ValueError("No hay precios en data/bronze/ree/precios_hora")
    df = pd.DataFrame({
        "datetime_utc": pd.to_datetime(filas["datetime_raw"], utc=True, format="ISO8601"),
        "tipo": filas["tipo"],
        "precio_eur_mwh": filas["precio_eur_mwh"].astype("float64"),
    })

    antes = len(df)
    df = df.drop_duplicates(["datetime_utc", "tipo"], keep="first")
    if antes != len(df):
        log.info("Precios: %d duplicados exactos eliminados (mismo instante y tipo)", antes - len(df))

    cuartos = ((df["tipo"] == "spot") & (df["datetime_utc"].dt.minute != 0)).sum()
    if cuartos:
        log.info("Precios: %d cuartos de hora del spot agregados a hora (media)", cuartos)
    df["datetime_utc"] = df["datetime_utc"].dt.floor("h")

    antes = len(df)
    df = df.groupby(["datetime_utc", "tipo"], as_index=False)["precio_eur_mwh"].mean()
    if antes != len(df):
        log.info("Precios: %d filas horarias fusionadas en la agregación", antes - len(df))

    local = df["datetime_utc"].dt.tz_convert(ZONA_LOCAL)
    out = pd.DataFrame({
        "datetime_utc": df["datetime_utc"],
        "fecha": local.dt.date,
        "hora_local": local.dt.hour.astype("int64"),
        "tipo": df["tipo"],
        "precio_eur_mwh": df["precio_eur_mwh"],
    })
    return out.sort_values(["datetime_utc", "tipo"]).reset_index(drop=True)


def parse_demanda(payload: dict[str, Any]) -> pd.DataFrame:
    """Demanda mensual (MWh) de un JSON anual. El texto de cada valor ya trae la fecha local."""
    series = _series(payload)
    if not series:
        return pd.DataFrame(columns=["mes", "demanda_mwh"])
    _, valores = series[0]
    mes = pd.to_datetime([v["datetime"][:10] for v in valores], format="%Y-%m-%d")
    return pd.DataFrame({
        "mes": pd.Series(mes).dt.to_period("M").dt.to_timestamp(),
        "demanda_mwh": [v.get("value") for v in valores],
    })


def build_demanda(frame: pd.DataFrame) -> pd.DataFrame:
    """Tabla silver mensual, con una fila por mes (día 1)."""
    antes = len(frame)
    df = frame.drop_duplicates("mes", keep="last")
    if antes != len(df):
        log.info("Demanda: %d meses duplicados entre ficheros eliminados", antes - len(df))
    out = pd.DataFrame({
        "mes": df["mes"].dt.date,
        "demanda_mwh": df["demanda_mwh"].astype("float64"),
    })
    return out.sort_values("mes").reset_index(drop=True)


def parse_ccaa(payload: dict[str, Any], grupo: str, cod_ccaa: str, ccaa: str) -> list[dict[str, Any]]:
    """Filas anuales de un fichero de CCAA. Descarta las series de total de generación."""
    filas = []
    for titulo, valores in _series(payload):
        indicador = titulo.strip().lower()
        if grupo == "generacion" and normalizar_nombre(titulo) == TOTAL_GENERACION:
            log.info("CCAA %s: serie de total '%s' descartada", ccaa, titulo)
            continue
        for valor in valores:
            filas.append({
                "cod_ccaa": cod_ccaa,
                "ccaa": ccaa,
                "anio": int(valor["datetime"][:4]),
                "grupo": grupo,
                "indicador": indicador,
                "valor_mwh": valor.get("value"),
            })
    return filas


def _leer_json(ruta) -> dict[str, Any]:
    return json.loads(ruta.read_text(encoding="utf-8"))


def _mapa_ccaa() -> dict[str, tuple[str, str]]:
    """Nombre normalizado -> (cod_ccaa, ccaa) según municipio_geografia.parquet."""
    geo = pd.read_parquet(GEOGRAFIA, columns=["cod_ccaa", "ccaa"]).drop_duplicates()
    mapa = {normalizar_nombre(n): (str(c), str(n)) for c, n in zip(geo["cod_ccaa"], geo["ccaa"])}
    if len(mapa) != geo["ccaa"].nunique():
        raise ValueError("Nombres de CCAA que coinciden tras normalizar en municipio_geografia")
    return mapa


def build_ccaa(mapa: dict[str, tuple[str, str]]) -> pd.DataFrame:
    """Lee todos los ficheros de CCAA y devuelve la tabla larga silver."""
    filas: list[dict[str, Any]] = []
    sin_casar: set[str] = set()
    for ruta in sorted(CCAA_DIR.glob("*.json")):
        tipo = ruta.stem.split("_", 1)[1] if "_" in ruta.stem else ""
        grupo = GRUPO_POR_TIPO.get(tipo)
        if grupo is None:
            log.warning("CCAA: fichero con tipo desconocido ignorado: %s", ruta.name)
            continue
        datos = _leer_json(ruta)
        clave = normalizar_nombre(datos.get("ccaa", ""))
        if clave not in mapa:
            sin_casar.add(str(datos.get("ccaa")))
            continue
        cod, nombre = mapa[clave]
        filas.extend(parse_ccaa(datos["data"], grupo, cod, nombre))
    if sin_casar:
        raise ValueError(f"CCAA de bronze sin casar con municipio_geografia: {sorted(sin_casar)}")

    df = pd.DataFrame(filas, columns=["cod_ccaa", "ccaa", "anio", "grupo", "indicador", "valor_mwh"])
    antes = len(df)
    df = df.drop_duplicates(["ccaa", "anio", "grupo", "indicador"], keep="last")
    if antes != len(df):
        log.info("CCAA: %d filas duplicadas por clave eliminadas", antes - len(df))
    df["valor_mwh"] = df["valor_mwh"].astype("float64")
    df["cod_ccaa"] = df["cod_ccaa"].astype(str)
    return df.sort_values(["cod_ccaa", "anio", "grupo", "indicador"]).reset_index(drop=True)


def _leer_carpeta(carpeta, patron: str) -> list[dict[str, Any]]:
    ficheros = sorted(carpeta.glob(patron))
    if not ficheros:
        raise FileNotFoundError(f"No hay ficheros {patron} en {carpeta}")
    return [_leer_json(f) for f in ficheros]


@logged_etl("electricidad", "ree", [PRECIOS_DIR, DEMANDA_DIR, CCAA_DIR, GEOGRAFIA],
            [OUT_PRECIOS, OUT_DEMANDA, OUT_CCAA])
def run() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    filas: list[tuple[str, str, float | None]] = []
    for datos in _leer_carpeta(PRECIOS_DIR, "*.json"):
        filas.extend(parse_precios(datos))
    precios = build_precios(pd.DataFrame(filas, columns=["datetime_raw", "tipo", "precio_eur_mwh"]))
    write_parquet_atomic(precios, OUT_PRECIOS)
    log.info("Precios horarios: %d filas", len(precios))

    demanda_partes = [parse_demanda(datos) for datos in _leer_carpeta(DEMANDA_DIR, "*.json")]
    demanda = build_demanda(pd.concat(demanda_partes, ignore_index=True))
    write_parquet_atomic(demanda, OUT_DEMANDA)
    log.info("Demanda mensual: %d meses", len(demanda))

    ccaa = build_ccaa(_mapa_ccaa())
    write_parquet_atomic(ccaa, OUT_CCAA)
    log.info("CCAA anual: %d filas, %d comunidades", len(ccaa), ccaa["cod_ccaa"].nunique())


if __name__ == "__main__":
    run()
