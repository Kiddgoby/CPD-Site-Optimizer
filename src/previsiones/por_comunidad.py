"""Convierte previsiones nacionales en previsiones por comunidad autónoma.

No entrena nada: lee la salida de un modelo de previsión ya hecho (por defecto
data/gold/prevision_series.parquet) y la reparte por comunidad con reglas
explícitas, para que el simulador use la previsión de la comunidad del municipio.

- Precio de la electricidad: el mercado mayorista es único en toda España
  (MIBEL; en Baleares, Canarias, Ceuta y Melilla el consumidor paga el mismo
  precio gracias a la compensación extrapeninsular). Cada comunidad recibe la
  previsión nacional tal cual.
- Factor de emisión: cada comunidad genera con un mix distinto. Se escala la
  previsión nacional por la proporción histórica entre el factor de la
  comunidad y el factor nacional ponderado por la generación de cada comunidad
  (último año con datos en Gold). Con los datos de 2025 el factor nacional
  ponderado da 108,4 kg/MWh, igual que la media real de F3 ese año.

La entrada puede ser la de cualquier modelo si tiene las columnas
fecha, valor y, opcionalmente, p10, p90, tipo y serie (formato de
prevision_series.parquet). Con «tipo» se usan solo las filas «prevision».

Uso, desde la raíz:
    python -m src.previsiones.por_comunidad
    python -m src.previsiones.por_comunidad --entrada otra.parquet --serie-precio X --serie-co2 Y
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from config.settings import WAREHOUSE_DIR
from src.previsiones import contrato

ENTRADA = WAREHOUSE_DIR / "prevision_series.parquet"
SERIE_PRECIO = "F2_precio_electricidad"
SERIE_CO2 = "F3_co2"


def serie_nacional(entrada: pd.DataFrame, serie: str | None = None) -> pd.DataFrame:
    """Meses de previsión de una serie: mes, valor, p10, p90."""
    tabla = entrada
    if serie is not None and "serie" in tabla:
        tabla = tabla.loc[tabla["serie"] == serie]
    if "tipo" in tabla:
        tabla = tabla.loc[tabla["tipo"] == "prevision"]
    if tabla.empty:
        raise ValueError(f"No hay meses de previsión para {serie or 'la serie'}")
    salida = pd.DataFrame({"mes": pd.to_datetime(tabla["fecha"]).dt.to_period("M").dt.to_timestamp(),
                           "valor": tabla["valor"].astype(float)})
    for banda in ("p10", "p90"):
        salida[banda] = tabla[banda].astype(float).to_numpy() if banda in tabla else float("nan")
    return salida.sort_values("mes").reset_index(drop=True)


def proporcion_co2(municipios: pd.DataFrame, energia: pd.DataFrame) -> dict[str, float]:
    """Factor de la comunidad ÷ factor nacional ponderado por generación (último año)."""
    factores = municipios.drop_duplicates("ccaa").set_index("ccaa")["co2_kg_mwh"].astype(float).dropna()
    generacion = energia.loc[energia["grupo"] == "generacion"]
    anio = generacion["anio"].max()
    gwh = generacion.loc[generacion["anio"] == anio].groupby("ccaa")["valor_gwh"].sum()
    comunes = factores.index.intersection(gwh.index)
    if comunes.empty or gwh[comunes].sum() <= 0:
        raise ValueError("No hay generación por comunidad para ponderar el factor nacional")
    nacional = (factores[comunes] * gwh[comunes]).sum() / gwh[comunes].sum()
    return {ccaa: float(valor / nacional) for ccaa, valor in factores.items()}


def repartir(nacional: pd.DataFrame, proporciones: dict[str, float], origen: str) -> pd.DataFrame:
    """Una copia de la serie nacional por comunidad, multiplicada por su proporción."""
    partes = []
    for ccaa, proporcion in sorted(proporciones.items()):
        parte = nacional.copy()
        parte[["valor", "p10", "p90"]] = parte[["valor", "p10", "p90"]] * proporcion
        parte.insert(0, "ambito", ccaa)
        parte["origen"] = origen
        partes.append(parte)
    return pd.concat(partes, ignore_index=True)


def construir(entrada: pd.DataFrame, municipios: pd.DataFrame, energia: pd.DataFrame,
              serie_precio: str = SERIE_PRECIO, serie_co2: str = SERIE_CO2) -> dict[str, pd.DataFrame]:
    """Devuelve {clave: tabla por comunidad} listas para contrato.guardar()."""
    comunidades = sorted(municipios["ccaa"].dropna().unique())
    salida = {}
    precio = serie_nacional(entrada, serie_precio)
    salida["precio_electricidad"] = repartir(precio, dict.fromkeys(comunidades, 1.0),
                                             f"{serie_precio} · mercado único")
    co2 = serie_nacional(entrada, serie_co2)
    salida["factor_emision"] = repartir(co2, proporcion_co2(municipios, energia),
                                        f"{serie_co2} · escalada por el mix de la comunidad")
    return salida


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--entrada", type=Path, default=ENTRADA)
    parser.add_argument("--gold", type=Path, default=WAREHOUSE_DIR)
    parser.add_argument("--serie-precio", default=SERIE_PRECIO)
    parser.add_argument("--serie-co2", default=SERIE_CO2)
    args = parser.parse_args(argv)
    if not args.entrada.is_file():
        parser.exit(1, f"No encuentro {args.entrada}. El simulador seguirá usando el histórico.\n")
    municipios = pd.read_parquet(args.gold / "dash_municipios.parquet", columns=["ccaa", "co2_kg_mwh"])
    energia = pd.read_parquet(args.gold / "dash_ccaa_energia.parquet")
    try:
        tablas = construir(pd.read_parquet(args.entrada), municipios, energia, args.serie_precio, args.serie_co2)
        for clave, tabla in tablas.items():
            destino = contrato.guardar(tabla, clave, args.gold, set(municipios["ccaa"].dropna()))
            meses = tabla["mes"].nunique()
            print(f"{destino.name}: {tabla['ambito'].nunique()} comunidades × {meses} meses")
    except (ValueError, KeyError) as error:
        parser.exit(1, f"No se pudieron preparar las previsiones. {error}\n")


if __name__ == "__main__":
    main()
