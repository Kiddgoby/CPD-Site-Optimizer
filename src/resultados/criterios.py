"""Notas por criterio (0-100) a partir de los datos de cada municipio.

No es un modelo: cada nota es la media de los percentiles de unas pocas
variables, orientadas para que más sea siempre mejor. Así la nota se lee como
«este municipio está mejor que el X % de los municipios de España» en ese criterio.

Las variables y su sentido están en VARIABLES; cambiar una es cambiar esta tabla.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.resultados.contrato import CRITERIOS

# criterio -> [(variable de dash_municipios, +1 si más es mejor / -1 si menos es mejor)]
VARIABLES: dict[str, list[tuple[str, int]]] = {
    "energia": [
        ("mw_libres_max_50km", +1),            # capacidad libre en nudos a 50 km
        ("dist_nudo_ree_km", -1),              # distancia al nudo de la red de transporte
        ("dist_nudo_100mw_km", -1),            # distancia a un nudo con 100 MW libres
        ("pct_generacion_sin_emisiones", +1),  # electricidad sin emisiones en la comunidad
    ],
    "clima": [
        ("dias_tmedia_menor_18_anual", +1),    # días aptos para enfriar con aire exterior
        ("dias_tmax_mayor_35_anual", -1),      # días de calor extremo
        ("temp_media_30a_c", -1),              # temperatura media de 30 años
    ],
    "agua": [
        ("riesgo_hidrico_score", -1),          # riesgo hídrico Aqueduct (0-5)
        ("bws_score", -1),                     # estrés hídrico de referencia (0-5)
        ("pct_meses_sequia_spi12", -1),        # % de meses en sequía (SPI-12)
    ],
    "conectividad": [
        ("dist_ix_km", -1),                    # distancia al punto neutro de intercambio
        ("pct_ftth", +1),                      # hogares con fibra
        ("n_fac_peeringdb_50km", +1),          # centros de interconexión a 50 km
        ("dist_amarre_cable_km", -1),          # distancia al amarre de cable submarino
    ],
    "riesgo": [
        ("pga475_g", -1),                      # aceleración sísmica (475 años)
        ("pct_inundable_t500", -1),            # suelo inundable (500 años)
        ("ha_quemadas_10km_anual", -1),        # hectáreas quemadas a 10 km al año
    ],
    "coste": [
        ("valor_tasado_eur_m2", -1),           # valor tasado de la vivienda (proxy del suelo)
        ("dist_industrial_km", -1),            # distancia a suelo industrial
        ("dist_autopista_km", -1),             # distancia a autopista
    ],
}

assert set(VARIABLES) == set(CRITERIOS), "VARIABLES y CRITERIOS deben tener los mismos criterios"


def percentil_orientado(serie: pd.Series, sentido: int) -> pd.Series:
    """Percentil 0-1 de cada valor; con sentido -1 se ordena al revés. Sin dato -> NaN.

    Los empates reciben el rango medio, así que la media de cualquier variable es ~0,5
    aunque muchos municipios compartan el mismo valor (p. ej. 0 % de suelo inundable).
    Invertir con `1 - rango + rango.min()` inflaba esas variables: error E3 del registro.
    """
    return serie.rank(pct=True, method="average", ascending=sentido > 0)


def variables_usadas() -> list[str]:
    """Todas las columnas de dash_municipios que hacen falta."""
    return [v for lista in VARIABLES.values() for v, _ in lista]


def calcular(municipios: pd.DataFrame) -> pd.DataFrame:
    """Devuelve ine, nota_<criterio>, fortaleza, debilidad y datos_faltantes.

    Un dato que falta se imputa con 0,5 (la mediana) para no premiar ni castigar
    al municipio, y se cuenta en datos_faltantes para poder avisarlo.
    """
    faltan = [v for v in variables_usadas() if v not in municipios.columns]
    if faltan:
        raise KeyError(f"Faltan variables en la tabla de municipios: {faltan}")

    out = pd.DataFrame({"ine": municipios["ine"].astype(str).to_numpy()})
    faltantes = np.zeros(len(municipios), dtype=int)
    for criterio, lista in VARIABLES.items():
        partes = []
        for variable, sentido in lista:
            p = percentil_orientado(municipios[variable].astype(float), sentido)
            faltantes += p.isna().to_numpy()
            partes.append(p.fillna(0.5).to_numpy())
        out[f"nota_{criterio}"] = np.round(100 * np.mean(partes, axis=0), 1)

    notas = out[[f"nota_{c}" for c in CRITERIOS]].to_numpy()
    claves = np.array(list(CRITERIOS))
    out["fortaleza"] = claves[notas.argmax(axis=1)]
    out["debilidad"] = claves[notas.argmin(axis=1)]
    out["datos_faltantes"] = faltantes
    return out
