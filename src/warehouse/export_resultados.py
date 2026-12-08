"""Publica el contrato de recomendación que comparten la web y Streamlit."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

import pandas as pd

from config.settings import ROOT_DIR, WAREHOUSE_DIR
from src.models.regulacion import indicadores_ccaa

SALIDA = ROOT_DIR / "src/web_cliente/datos/resultados.json"
CRITERIOS = {
    "energia": ("Energía", [
        ("mw_libres_max_50km", "Capacidad máxima de un nudo a ≤ 50 km", "MW"),
        ("dist_nudo_ree_km", "Distancia al nudo más próximo", "km"),
        ("pct_generacion_sin_emisiones", "Generación sin emisiones en la comunidad", "%"),
        ("co2_kg_mwh", "Factor de generación de la comunidad", "kg CO₂/MWh"),
    ]),
    "agua": ("Agua", [("bws_score", "Estrés hídrico Aqueduct", "/ 5"),
                     ("dist_embalse_km", "Distancia al embalse más próximo", "km")]),
    "clima": ("Clima", [("temp_media_30a_c", "Temperatura media histórica", "°C"),
                       ("dias_tmax_mayor_30_anual", "Días cálidos al año", "días")]),
    "conectividad": ("Conectividad", [("pct_ftth", "Cobertura de fibra", "%"),
                                     ("dist_ix_km", "Distancia al punto de intercambio", "km")]),
    "riesgo": ("Riesgo", [("pct_inundable_t100", "Superficie inundable T100", "%"),
                         ("pga475_g", "Peligrosidad sísmica PGA", "g")]),
    "coste": ("Coste", [("valor_tasado_eur_m2", "Valor tasado de referencia", "€/m²")]),
    "regulacion": ("Regulación", [("n_espacios_protegidos_10km", "Espacios protegidos a ≤ 10 km", ""),
                                  ("nudo_cercano_en_concurso", "Nudo cercano en concurso de capacidad", ""),
                                  ("via_rapida", "Vía rápida autonómica para CPD", ""),
                                  ("restriccion_sequia", "Restricción de agua por sequía", "")]),
}
# Indicadores que no están en Gold: salen de la comunidad (src/models/regulacion.py).
DERIVADOS = {"via_rapida", "restriccion_sequia"}
CONTEXTO = [
    ("poblacion", "Población", "habitantes"),
    ("n_cpd_operativos_50km", "CPD operativos a ≤ 50 km", ""),
    ("n_cpd_cartera_50km", "CPD en cartera a ≤ 50 km", ""),
    ("valor_tasado_origen", "Ámbito del valor tasado", ""),
]


def _registros(tabla: pd.DataFrame) -> list[dict]:
    return json.loads(tabla.to_json(orient="records", force_ascii=False, date_format="iso"))


def _ine(tabla: pd.DataFrame) -> pd.DataFrame:
    ine = tabla["ine"].astype("string")
    if not ine.str.fullmatch(r"[0-9]{5}").fillna(False).all() or ine.duplicated().any():
        raise ValueError("Se necesita un INE de cinco dígitos único por municipio")
    return tabla


def _historico(gold: Path) -> dict:
    ruta = gold / "dash_precio_mensual.parquet"
    if not ruta.is_file():
        return {}
    precios = pd.read_parquet(ruta)
    precios = precios.loc[precios["tipo"].eq("spot")].copy()
    meses = pd.to_datetime(precios["mes"]).dt.to_period("M")
    completos = precios.loc[precios["n_horas"].ge(24 * meses.dt.days_in_month - 1)].copy()
    completos = completos.dropna(subset=["precio_medio"]).sort_values("mes")
    # Precio medio de cada uno de los tres últimos bloques de 12 meses completos: da el
    # rango de precio anual reciente que usa la horquilla del coste eléctrico.
    bloques = completos.tail(36)
    anuales = [
        float((b["precio_medio"] * b["n_horas"]).sum() / b["n_horas"].sum())
        for b in (bloques.iloc[i:i + 12] for i in range(len(bloques) % 12, len(bloques), 12)) if len(b) == 12
    ]
    completos = completos.tail(12)
    if completos.empty:
        return {}
    media = (completos["precio_medio"] * completos["n_horas"]).sum() / completos["n_horas"].sum()
    desde, hasta = [str(pd.Period(mes, freq="M")) for mes in completos["mes"].iloc[[0, -1]]]
    return {"precio_electricidad": {"valor": float(media), "anuales": anuales, "origen": "Histórico REE · mercado spot",
                                     "periodo": f"{desde} a {hasta} · {len(completos)} meses completos"}}


def _previsiones_factores(gold: Path) -> dict:
    previsiones = {}
    for clave, unidad in (("precio_electricidad", "€/MWh"), ("factor_emision", "kg CO2/MWh")):
        ruta = gold / f"prevision_{clave}.parquet"
        if not ruta.is_file():
            continue
        tabla = pd.read_parquet(ruta)
        bandas = [c for c in ("p10", "p90") if c in tabla]
        tabla = tabla[["ambito", "mes", "valor", *bandas, *(["origen"] if "origen" in tabla else [])]].copy()
        tabla["mes"] = pd.to_datetime(tabla["mes"]).dt.to_period("M").astype(str)
        if tabla.duplicated(["ambito", "mes"]).any():
            raise ValueError(f"Hay meses duplicados para un ámbito en {ruta.name}")
        previsiones[clave] = {
            ambito: {"ambito": ambito, "unidad": unidad,
                     "origen": str(filas["origen"].iloc[0]) if "origen" in filas else ruta.name,
                     "serie": _registros(filas.sort_values("mes")[["mes", "valor", *bandas]])}
            for ambito, filas in tabla.groupby("ambito")
        }
    return previsiones


def _comunidades(gold: Path, municipios: pd.DataFrame) -> dict:
    """Demanda eléctrica (REE, último año) y población de cada comunidad, para el impacto local."""
    poblacion = municipios.groupby("ccaa")["poblacion"].sum(min_count=1)
    salida = {ccaa: {"poblacion": float(valor), "demanda_gwh": None, "anio": None}
              for ccaa, valor in poblacion.dropna().items()}
    ruta = gold / "dash_ccaa_energia.parquet"
    if ruta.is_file():
        energia = pd.read_parquet(ruta, columns=["ccaa", "anio", "grupo", "valor_gwh"])
        demanda = energia.loc[energia["grupo"] == "demanda"].sort_values("anio").groupby("ccaa").last()
        for ccaa, fila in demanda.iterrows():
            salida.setdefault(ccaa, {"poblacion": None})
            salida[ccaa].update(demanda_gwh=float(fila["valor_gwh"]), anio=int(fila["anio"]))
    return salida


def _bloques_formula() -> dict:
    """Nombre y peso de cada bloque de la fórmula de viabilidad (src/models/viabilidad.py)."""
    from src.models.viabilidad import BLOQUES, NOTA_FLOJA, NOTA_VIABLE, PESOS
    return {"nombres": BLOQUES, "pesos": PESOS, "nota_viable": NOTA_VIABLE, "nota_floja": NOTA_FLOJA}


def _formula(gold: Path) -> dict | None:
    """Fórmula de viabilidad de cada municipio (viabilidad_municipios.parquet), por INE; None si no está."""
    ruta = gold / "viabilidad_municipios.parquet"
    if not ruta.is_file():
        return None
    from src.models.viabilidad import BLOQUES
    tabla = _ine(pd.read_parquet(ruta))
    orden = {"viable": 0, "viable con condiciones": 1, "no viable": 2}
    tabla = tabla.assign(_v=tabla["veredicto_referencia"].map(orden)) \
        .sort_values(["_v", "nota_global", "ine"], ascending=[True, False, True])
    tabla["puesto_formula"] = range(1, len(tabla) + 1)
    salida = {}
    for fila in _registros(tabla):
        salida[fila["ine"]] = {
            "nota_global": fila["nota_global"], "puesto": fila["puesto_formula"],
            "veredicto_referencia": fila["veredicto_referencia"],
            "motivos_referencia": [m for m in (fila.get("motivos") or "").split(" · ") if m],
            "fortaleza": fila.get("fortaleza"), "debilidad": fila.get("debilidad"),
            "bloques": {b: fila.get(f"nota_{b}") for b in BLOQUES if f"nota_{b}" in fila},
        }
    return salida


def construir(gold: Path, ranking: Path | None, prevision_demanda: Path | None = None) -> dict:
    """Une el ranking y los hechos municipales; las puntuaciones ausentes quedan a null."""
    columnas = [campo for _, campos in CRITERIOS.values() for campo, *_ in campos if campo not in DERIVADOS]
    columnas += [campo for campo, *_ in CONTEXTO]
    municipios = _ine(pd.read_parquet(gold / "dash_municipios.parquet",
                                      columns=["ine", "municipio", "provincia", "ccaa", "lat", "lon", *columnas]))
    derivados = pd.DataFrame([indicadores_ccaa(c) for c in municipios["ccaa"]], index=municipios.index)
    municipios = pd.concat([municipios, derivados], axis=1)
    orden = _ine(pd.read_parquet(ranking)) if ranking is not None else pd.DataFrame()
    origen = ranking.name if ranking is not None else "Población municipal · Gold"
    if ranking is None:
        modelo = "referencia_poblacion"
        orden = municipios[["ine", "poblacion"]].sort_values(["poblacion", "ine"], ascending=[False, True])
        orden["indice"] = (100 * orden["poblacion"].rank(pct=True)).round(1).fillna(0)
        orden["puesto"] = range(1, len(orden) + 1)
    elif {"fuente", "indice", "puesto"} <= set(orden.columns):
        # Tabla de resultados común (src/resultados/contrato.py): ya trae índice,
        # puesto y nota por criterio, así que se valida y se usa tal cual.
        from src.resultados import contrato
        orden = contrato.validar(orden)
        modelo = str(orden["fuente"].iloc[0])
    elif "indice_viabilidad" in orden:
        modelo = "clasificador_viabilidad"
        orden = orden.rename(columns={"indice_viabilidad": "indice"})
    elif "puntuacion_modelo" in orden:
        modelo = "catboost" if "version_modelo" not in orden else str(orden["version_modelo"].iloc[0])
        orden["indice"] = (100 * orden["puntuacion_modelo"].rank(pct=True)).round(1)
        orden = orden.sort_values(["puntuacion_modelo", "ine"], ascending=[False, True])
        orden["puesto"] = range(1, len(orden) + 1)
    else:
        raise ValueError("El ranking debe incluir indice_viabilidad o puntuacion_modelo")
    if not orden["indice"].between(0, 100).all() or sorted(orden["puesto"]) != list(range(1, len(orden) + 1)):
        raise ValueError("Índices o puestos no válidos")
    notas = [f"nota_{clave}" for clave in CRITERIOS if f"nota_{clave}" in orden]
    campos_ranking = [c for c in ("prob_cpd", "saturacion_50km", "puntuacion_ajustada", "puntuacion_modelo",
                                  *notas, "fortaleza", "debilidad") if c in orden]
    filas = municipios.merge(orden[["ine", "puesto", "indice", *campos_ranking]], on="ine",
                             how="outer", validate="one_to_one", indicator=True)
    if not (filas["_merge"] == "both").all() or filas.empty:
        raise ValueError("El ranking y Gold deben cubrir los mismos municipios")
    filas = filas.drop(columns="_merge").sort_values("puesto")
    resultados = []
    for fila in _registros(filas):
        razones = {}
        for clave, (_, campos) in CRITERIOS.items():
            razones[clave] = {campo: fila.pop(campo) for campo, *_ in campos}
        razones["contexto"] = {campo: fila.pop(campo) for campo, *_ in CONTEXTO}
        puntuaciones = {clave: fila.pop(f"nota_{clave}", None) for clave in CRITERIOS}
        resultados.append({**fila, "puntuaciones": puntuaciones, "razones": razones})

    capas = {}
    for clave, campos in {
        "nudos": ["nudo", "mw_libres", "lat", "lon"],
        "cpd": ["nombre", "estado", "lat", "lon"],
    }.items():
        tabla = pd.read_parquet(gold / f"dash_{clave}.parquet", columns=campos)
        capas[clave] = _registros(tabla.dropna(subset=["lat", "lon"]))
    # la de los métodos elegidos (src/previsiones/finales.py) y, si no está, la del módulo de demanda
    prevision = prevision_demanda or next((gold / f for f in ("prevision_demanda.parquet",
                                                             "prevision_demanda_yixin.parquet")
                                           if (gold / f).is_file()), gold / "prevision_demanda.parquet")
    if prevision_demanda is not None and not prevision.is_file():
        raise FileNotFoundError(prevision)
    previsiones = _previsiones_factores(gold)
    if prevision.is_file():
        previsiones["demanda_electrica"] = {
            "ambito": "España", "unidad": "GWh/mes", "origen": prevision.name,
            "serie": _registros(pd.read_parquet(prevision)),
        }
    formula = _formula(gold)
    if formula is not None:
        for r in resultados:
            r["formula"] = formula.get(r["ine"])
    from src.models.escenarios import cpd_mas_barato
    minimo = cpd_mas_barato({"municipios": resultados})
    return {"version": 1, "revision": uuid4().hex, "modelo": modelo, "origen": origen, "criterios": CRITERIOS,
            "presupuesto_minimo": minimo,
            "bloques_formula": _bloques_formula() if formula is not None else None,
            "contexto": CONTEXTO, "municipios": resultados, "mapa": capas,
            "previsiones": previsiones, "historico": _historico(gold),
            "comunidades": _comunidades(gold, municipios)}


def publicar(datos: dict, salida: Path) -> None:
    """Sustituye el JSON completo tras escribirlo en el mismo directorio."""
    salida.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=salida.parent, delete=False) as archivo:
        temporal = Path(archivo.name)
    try:
        temporal.write_text(json.dumps(datos, ensure_ascii=False, allow_nan=False, separators=(",", ":")),
                            encoding="utf-8")
        temporal.replace(salida)
    finally:
        temporal.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, default=WAREHOUSE_DIR)
    fuente = parser.add_mutually_exclusive_group()
    fuente.add_argument("--ranking", type=Path)
    fuente.add_argument("--referencia-poblacion", action="store_true")
    parser.add_argument("--prevision-demanda", type=Path)
    parser.add_argument("--salida", type=Path, default=SALIDA)
    args = parser.parse_args()
    try:
        ranking = None if args.referencia_poblacion else args.ranking or args.gold / "ranking_municipios.parquet"
        datos = construir(args.gold, ranking, args.prevision_demanda)
        publicar(datos, args.salida)
    except (OSError, ValueError) as error:
        parser.exit(1, f"No se pudieron publicar los resultados. {error}\n")
    print(f"{len(datos['municipios'])} municipios publicados en {args.salida}")


if __name__ == "__main__":
    main()
