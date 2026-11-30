"""
Distancias a infraestructuras eléctricas, espacios protegidos y puntos de
interconexión para cada municipio. Fuentes ya descargadas en bronze:

- Subestaciones (OSM, bronze/osm/subestaciones.json): distancia a la más
  cercana y nº en 25 km.
- Centrales de generación (OSM, bronze/osm/centrales.json): distancia a la más
  cercana, nº en 50 km y nº de renovables en 50 km. Renovable = plant:source
  solar, wind o hydro; las centrales sin esa etiqueta no cuentan como renovables.
  Acepta elementos con lat/lon o con center{lat,lon}; los que no tienen
  coordenadas se descartan (se cuentan en el log).
- Espacios protegidos (OSM, bronze/osm/protegidos.json): distancia al más
  cercano y nº en 10 km.
- Puntos de interconexión IX (PeeringDB, bronze/peeringdb/ix_es.json): solo traen
  `city`, no coordenadas. Cada IX se ubica en el centroide del municipio cuyo
  nombre coincide con su ciudad (ambos normalizados con norm_nombre: minúsculas,
  sin tildes ni artículos). Si hay municipios homónimos se usa el primero de la
  geografía. Las IX cuya ciudad no coincide con ningún municipio se descartan.
  Salida: dist_ix_km.
- Facilidades / data centers (PeeringDB, bronze/peeringdb/fac_es.json): usan
  latitude/longitude. Salida: nº en 50 km (n_fac_peeringdb_50km).

Método: distancia en línea recta sobre la esfera entre el centroide del
municipio y el elemento más cercano, con cKDTree sobre vectores unitarios (igual
que entorno.py). Antes de calcular se eliminan duplicados por id (en OSM, por
tipo + id, porque los ids de nodos, vías y relaciones pueden coincidir) y por
coordenadas idénticas (redondeo a 6 decimales). El log indica cuántos se quitan.

Si una fuente no tiene datos utilizables, sus columnas quedan nulas y el log
indica el motivo. No se imputa ningún valor.

Salida: data/silver/municipio_infra_extra.parquet
Uso: python -m src.etl.infra_extra

Limitaciones:
- Las distancias son al centro del elemento (en OSM, el centro de la vía o
  relación), no a su perímetro. En espacios protegidos grandes la distancia real
  al borde puede ser mucho menor.
- La ubicación de los IX es de precisión municipal: todos los IX de una ciudad
  quedan en el mismo punto y se deduplican por coordenadas.
- La deduplicación por coordenadas puede fusionar instalaciones distintas que
  comparten el mismo punto (por ejemplo, varios data centers en un mismo campus).
- Son fotografías de la fecha de descarga de Overpass y PeeringDB.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from config.settings import RAW_DIR, PROCESSED_DIR
from src.etl.geo import norm_nombre
from src.etl.common import logged_etl, write_parquet_atomic
from src.ingest.common import log

OUTPUT = PROCESSED_DIR / "municipio_infra_extra.parquet"
GEOGRAFIA = PROCESSED_DIR / "municipio_geografia.parquet"
R_TIERRA_KM = 6371.0088
RENOVABLES = ("solar", "wind", "hydro")
ETIQUETAS_CENTRALES = {"plant:source": "fuente"}
COLUMNAS = [
    "ine", "dist_subestacion_km", "n_subestaciones_25km", "dist_central_km",
    "n_centrales_50km", "n_centrales_renovables_50km", "dist_espacio_protegido_km",
    "n_espacios_protegidos_10km", "dist_ix_km", "n_fac_peeringdb_50km",
]


# --------------------------------------------------------------------------
# Geometría
# --------------------------------------------------------------------------
def _xyz(lat, lon) -> np.ndarray:
    la, lo = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])


def _cuerda(km: float) -> float:
    """Radio en la esfera unidad equivalente a una distancia en km sobre la superficie."""
    return 2 * np.sin(km / R_TIERRA_KM / 2)


def _a_km(cuerda: np.ndarray) -> np.ndarray:
    return 2 * R_TIERRA_KM * np.arcsin(np.clip(cuerda / 2, 0, 1))


def _arbol(pts: pd.DataFrame) -> cKDTree:
    return cKDTree(_xyz(pts.lat, pts.lon))


def _distancia_km(muni: pd.DataFrame, pts: pd.DataFrame) -> np.ndarray:
    d, _ = _arbol(pts).query(_xyz(muni.lat, muni.lon))
    return np.round(_a_km(d), 2)


def _contar(muni: pd.DataFrame, pts: pd.DataFrame, radio_km: float) -> pd.array:
    if pts.empty:
        return pd.array(np.zeros(len(muni), dtype=int), dtype="Int64")
    n = _arbol(pts).query_ball_point(_xyz(muni.lat, muni.lon), _cuerda(radio_km), return_length=True)
    return pd.array(n, dtype="Int64")


# --------------------------------------------------------------------------
# Lectura y limpieza de fuentes
# --------------------------------------------------------------------------
def _filas_osm(elementos: list, etiquetas: dict) -> tuple[list[dict], int]:
    """Extrae id, lat y lon de cada elemento OSM (lat/lon directos o center). Cuenta los sin coordenadas."""
    filas, sin_coords = [], 0
    for e in elementos:
        c = e.get("center") or e
        lat, lon = c.get("lat"), c.get("lon")
        if lat is None or lon is None:
            sin_coords += 1
            continue
        tags = e.get("tags") or {}
        fila = {"id": f"{e.get('type')}/{e.get('id')}", "lat": float(lat), "lon": float(lon)}
        for tag, col in etiquetas.items():
            fila[col] = tags.get(tag)
        filas.append(fila)
    return filas, sin_coords


def _deduplicar(df: pd.DataFrame, nombre: str) -> pd.DataFrame:
    """Quita duplicados por id y después por coordenadas idénticas (6 decimales)."""
    df = df.astype({"lat": float, "lon": float})
    n = len(df)
    df = df.drop_duplicates("id")
    por_id = n - len(df)
    dup_coords = df[["lat", "lon"]].round(6).duplicated().to_numpy()
    df = df[~dup_coords]
    log.info("%s: %d con coordenadas; quitados %d duplicados por id y %d por coordenadas; quedan %d",
             nombre, n, por_id, int(dup_coords.sum()), len(df))
    return df.reset_index(drop=True)


def _cargar_osm(nombre: str, etiquetas: dict | None = None) -> pd.DataFrame | None:
    etiquetas = etiquetas or {}
    p = RAW_DIR / "osm" / f"{nombre}.json"
    if not p.exists():
        log.warning("%s: no existe %s (python -m src.ingest.osm)", nombre, p)
        return None
    elementos = json.loads(p.read_text(encoding="utf-8")).get("elements", [])
    filas, sin_coords = _filas_osm(elementos, etiquetas)
    log.info("%s: %d elementos, %d con coordenadas, %d sin coordenadas descartados",
             nombre, len(elementos), len(filas), sin_coords)
    return _deduplicar(pd.DataFrame(filas, columns=["id", "lat", "lon", *etiquetas.values()]), nombre)


def _leer_peeringdb(nombre: str) -> pd.DataFrame | None:
    p = RAW_DIR / "peeringdb" / f"{nombre}.json"
    if not p.exists():
        log.warning("%s: no existe %s (python -m src.ingest.peeringdb)", nombre, p)
        return None
    df = pd.DataFrame(json.loads(p.read_text(encoding="utf-8")).get("data", []))
    return df if not df.empty else None


def _puntos_fac() -> pd.DataFrame | None:
    df = _leer_peeringdb("fac_es")
    if df is None:
        return None
    total = len(df)
    con = pd.DataFrame({
        "id": df["id"].astype(str),
        "lat": pd.to_numeric(df["latitude"], errors="coerce"),
        "lon": pd.to_numeric(df["longitude"], errors="coerce"),
    }).dropna(subset=["lat", "lon"])
    log.info("fac_es: %d registros, %d con coordenadas (%d sin coordenadas)",
             total, len(con), total - len(con))
    return _deduplicar(con, "fac_es")


def _claves(nombre) -> list[str]:
    """Variantes normalizadas de un nombre de municipio ("Elx / Elche" -> elx, elche)."""
    return sorted({norm_nombre(p) for p in str(nombre).split("/") if p.strip()})


def _ix_en_municipios(ix: pd.DataFrame, muni: pd.DataFrame) -> pd.DataFrame:
    """Asigna a cada IX el centroide del municipio con el mismo nombre que su ciudad."""
    tabla = muni[["municipio", "lat", "lon"]].assign(clave=muni.municipio.map(_claves)).explode("clave")
    homonimos = set(tabla.loc[tabla["clave"].duplicated(), "clave"])
    primero = tabla.drop_duplicates("clave")[["clave", "municipio", "lat", "lon"]]
    ix = ix.assign(clave=ix["city"].fillna("").map(norm_nombre))
    m = ix.merge(primero, on="clave", how="left")
    sin = sorted(set(m.loc[m["lat"].isna(), "city"].fillna("").astype(str)))
    if sin:
        log.warning("IX descartadas, ciudad sin municipio coincidente: %s", sin)
    usados = m.dropna(subset=["lat"])
    usa_homonimo = sorted(set(usados.loc[usados["clave"].isin(homonimos), "municipio"]))
    if usa_homonimo:
        log.info("IX en ciudades con municipios homónimos (se usa el primero de la geografía): %s",
                 usa_homonimo)
    return usados.assign(id=usados["id"].astype(str))[["id", "lat", "lon"]]


def _puntos_ix(muni: pd.DataFrame) -> pd.DataFrame | None:
    df = _leer_peeringdb("ix_es")
    if df is None:
        return None
    df = df.drop_duplicates("id")
    usados = _ix_en_municipios(df, muni)
    log.info("ix_es: %d IX, %d ubicadas por ciudad", len(df), len(usados))
    if usados.empty:
        return None
    return _deduplicar(usados, "ix_es")


def _geografia() -> pd.DataFrame:
    geo = pd.read_parquet(GEOGRAFIA)
    geo["ine"] = geo["ine"].astype("string")
    return geo[["ine", "municipio", "lat", "lon"]].reset_index(drop=True)


# --------------------------------------------------------------------------
# Cálculo por municipio
# --------------------------------------------------------------------------
def _usable(pts: pd.DataFrame | None, columna: str, motivos: dict) -> bool:
    if pts is None:
        motivos[columna] = "fuente no descargada o sin fichero en bronze"
    elif pts.empty:
        motivos[columna] = "fuente sin elementos utilizables"
    return pts is not None and not pts.empty


def _nulo(n: int) -> tuple[np.ndarray, pd.array]:
    return np.full(n, np.nan), pd.array([pd.NA] * n, dtype="Int64")


@logged_etl("infra_extra", "osm+peeringdb",
            [RAW_DIR / "osm", RAW_DIR / "peeringdb"], [OUTPUT])
def run() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    muni = _geografia()
    n = len(muni)
    out = muni[["ine"]].reset_index(drop=True)
    motivos: dict[str, str] = {}

    # Subestaciones
    subs = _cargar_osm("subestaciones")
    if _usable(subs, "dist_subestacion_km", motivos):
        out["dist_subestacion_km"] = _distancia_km(muni, subs)
        out["n_subestaciones_25km"] = _contar(muni, subs, 25)
    else:
        out["dist_subestacion_km"], out["n_subestaciones_25km"] = _nulo(n)

    # Centrales (las renovables son un subconjunto por plant:source)
    cent = _cargar_osm("centrales", ETIQUETAS_CENTRALES)
    if _usable(cent, "dist_central_km", motivos):
        out["dist_central_km"] = _distancia_km(muni, cent)
        out["n_centrales_50km"] = _contar(muni, cent, 50)
        ren = cent[cent["fuente"].isin(RENOVABLES)]
        out["n_centrales_renovables_50km"] = _contar(muni, ren, 50)
        log.info("Centrales: %d sin plant:source; fuentes: %s", int(cent["fuente"].isna().sum()),
                 cent["fuente"].value_counts(dropna=False).head(8).to_dict())
    else:
        out["dist_central_km"], out["n_centrales_50km"] = _nulo(n)
        out["n_centrales_renovables_50km"] = _nulo(n)[1]

    # Espacios protegidos
    prot = _cargar_osm("protegidos")
    if _usable(prot, "dist_espacio_protegido_km", motivos):
        out["dist_espacio_protegido_km"] = _distancia_km(muni, prot)
        out["n_espacios_protegidos_10km"] = _contar(muni, prot, 10)
    else:
        out["dist_espacio_protegido_km"], out["n_espacios_protegidos_10km"] = _nulo(n)

    # Puntos de interconexión IX (ubicados por ciudad)
    ix = _puntos_ix(muni)
    if _usable(ix, "dist_ix_km", motivos):
        out["dist_ix_km"] = _distancia_km(muni, ix)
    else:
        out["dist_ix_km"] = _nulo(n)[0]

    # Facilidades PeeringDB con coordenadas
    fac = _puntos_fac()
    if _usable(fac, "n_fac_peeringdb_50km", motivos):
        out["n_fac_peeringdb_50km"] = _contar(muni, fac, 50)
    else:
        out["n_fac_peeringdb_50km"] = _nulo(n)[1]

    if motivos:
        log.warning("Columnas sin datos utilizables (quedan nulas): %s", motivos)
    if len(out) != n or out["ine"].nunique() != n:
        raise ValueError("La salida no tiene exactamente un registro por municipio de la geografía")

    out = out[COLUMNAS]
    write_parquet_atomic(out, OUTPUT)
    vacios = {c: int(out[c].isna().sum()) for c in COLUMNAS[1:] if out[c].isna().any()}
    log.info("Infra extra: %d municipios, columnas %s. Vacíos: %s", len(out), COLUMNAS[1:], vacios)
    log.info("Resumen:\n%s", out[COLUMNAS[1:]].describe().round(2).T[["min", "50%", "max"]])


if __name__ == "__main__":
    run()
