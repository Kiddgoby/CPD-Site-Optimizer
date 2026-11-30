"""Tests de las ETL de los datos del enunciado y del dataset de CPD (sin red ni data/)."""
from __future__ import annotations

import unittest

import numpy as np
import pandas as pd

from src.etl import (banda_ancha, clima_historico, co2_electricidad, demografia_empresas,
                     estres_hidrico, incendios, peligrosidad_sismica)
from src.etl.geo import asignar_poligonos
from src.warehouse import cpd_caracteristicas


def cuadrado(x0, y0, lado=1.0, hueco=False):
    ext = [[x0, y0], [x0 + lado, y0], [x0 + lado, y0 + lado], [x0, y0 + lado], [x0, y0]]
    anillos = [ext]
    if hueco:
        m = lado / 4
        anillos.append([[x0 + m, y0 + m], [x0 + 3 * m, y0 + m], [x0 + 3 * m, y0 + 3 * m],
                        [x0 + m, y0 + 3 * m], [x0 + m, y0 + m]])
    return {"type": "Polygon", "coordinates": anillos}


class GeoTests(unittest.TestCase):
    def test_punto_en_poligono_con_hueco_y_cercano(self):
        geoms = [cuadrado(0, 0, hueco=True), cuadrado(2, 0),
                 {"type": "MultiPolygon", "coordinates": [cuadrado(0, 5)["coordinates"]]}]
        # (lat, lon): dentro del 0, en el hueco del 0 (más cerca de un vértice del 0),
        # dentro del 1, dentro del multipolígono 2, fuera de todo junto al 1
        lat = [0.1, 0.5, 0.5, 5.5, 0.5]
        lon = [0.1, 0.5, 2.5, 0.5, 3.2]
        idx, metodo = asignar_poligonos(lat, lon, geoms)
        self.assertEqual(list(idx), [0, 0, 1, 2, 1])
        self.assertEqual(list(metodo), ["dentro", "cercano", "dentro", "dentro", "cercano"])


class ClimaTests(unittest.TestCase):
    def test_serie_diaria_quita_menos_999(self):
        d = clima_historico.serie_diaria({"T2M": {"20200101": 5.0, "20200102": -999.0}})
        self.assertTrue(np.isnan(d.loc["2020-01-02", "T2M"]))

    def test_spi_media_cero_y_detecta_sequia(self):
        rng = np.random.default_rng(0)
        idx = pd.date_range("1996-01-01", periods=360, freq="MS")
        lluvia = pd.Series(rng.gamma(2.0, 25.0, len(idx)), index=idx)
        lluvia.iloc[300:324] = 1.0  # dos años casi sin lluvia
        s = clima_historico.spi(lluvia).dropna()
        self.assertAlmostEqual(s.iloc[:280].mean(), 0, delta=0.35)
        # Ventana de 12 meses que cae entera en la sequía (meses 312-323)
        self.assertLess(s.loc[idx[323]], -1.5)
        self.assertEqual(clima_historico.racha_maxima(pd.Series([1, 1, 0, 1, 1, 1, 0], dtype=bool)), 3)


class IneTests(unittest.TestCase):
    def test_numero_y_edad(self):
        n = demografia_empresas.numero(pd.Series(["2.503", "1.234,5", "", "..", "7"]))
        self.assertEqual(n.iloc[0], 2503)
        self.assertEqual(n.iloc[1], 1234.5)
        self.assertTrue(n.iloc[2:4].isna().all())
        self.assertEqual(demografia_empresas.edad_inicio("De 65 a 69 años"), 65)
        self.assertEqual(demografia_empresas.edad_inicio("100 y más años"), 100)
        self.assertTrue(np.isnan(demografia_empresas.edad_inicio("Todas las edades")))
        self.assertEqual(demografia_empresas.anio(pd.Series(["1 de enero de 2022"])).iloc[0], 2022)
        self.assertEqual(demografia_empresas.codigo_ine(pd.Series(["01001 Alegría"])).iloc[0], "01001")


class RiesgosTests(unittest.TestCase):
    def test_decimal_ncse(self):
        self.assertEqual(peligrosidad_sismica.decimal("(1.0)"), 1.0)
        self.assertEqual(peligrosidad_sismica.decimal("0,14"), 0.14)
        self.assertTrue(np.isnan(peligrosidad_sismica.decimal(None)))

    def test_centroide_wkt(self):
        lat, lon = incendios.centroide_wkt("MULTIPOLYGON (((-1 40,-3 40,-3 42,-1 42,-1 40)))")
        self.assertAlmostEqual(lon, -1.8)
        self.assertAlmostEqual(lat, 40.8)

    def test_aqueduct_sin_dato_a_nulo(self):
        feats = [{"properties": {"pfaf_id": 1, "bws_raw": 0.3, "bws_score": 2.7, "bws_cat": 2,
                                 "bws_label": "Medium", "drr_score": -9999, "drr_cat": -9999,
                                 "w_awr_def_tot_score": -9999, "w_awr_def_tot_cat": -9999}}]
        df = estres_hidrico.atributos(feats)
        self.assertTrue(df[["drr_score", "riesgo_hidrico_score"]].isna().all(axis=None))
        self.assertEqual(df["bws_score"].iloc[0], 2.7)


class BandaAnchaTests(unittest.TestCase):
    def test_columna_5g_no_confunde_con_5g_banda(self):
        df = pd.DataFrame(columns=["5G-Banda 3,5GHz (junio 2025)", "5G (junio 2025)", "FTTH (junio 2025)"])
        self.assertEqual(banda_ancha.columna(df, "5G", 2025), "5G (junio 2025)")
        self.assertEqual(banda_ancha.columna(df, "5G-Banda 3,5GHz", 2025), "5G-Banda 3,5GHz (junio 2025)")


class Co2Tests(unittest.TestCase):
    def test_factores_por_tecnologia(self):
        emis = pd.DataFrame({"tecnologia": ["Ciclo combinado", "Total tCO2 eq."], "grupo": None,
                             "anio": [2024, 2024], "valor": [400.0, 400.0]})
        gen = pd.DataFrame({"tecnologia": ["Ciclo combinado", "Eólica"], "grupo": None,
                            "anio": [2024, 2024], "valor": [1000.0, 5000.0]})
        f = co2_electricidad.factores_tecnologia(emis, gen)
        self.assertEqual(f.to_dict("records"), [{"tecnologia": "Ciclo combinado", "anio": 2024,
                                                  "factor_t_mwh": 0.4}])


class CpdDatasetTests(unittest.TestCase):
    def test_vecinos_y_estado(self):
        cpd = pd.DataFrame({"lat": [40.0, 40.05, 41.0, np.nan], "lon": [-3.0, -3.0, -3.0, 0.0],
                            "estado": ["operativo", "operativo_sin_verificar", "planificado", "operativo"],
                            "potencia_it_mw": [10.0, 5.0, 100.0, 1.0]})
        v = cpd_caracteristicas.vecinos_cpd(cpd)
        self.assertEqual(list(v["n_cpd_10km"].iloc[:3]), [1, 1, 0])
        self.assertEqual(v["mw_cpd_operativos_50km"].iloc[0], 5.0)  # sin contarse a sí mismo
        self.assertTrue(v.iloc[3].isna().all())
        grupos = cpd_caracteristicas.estado_grupo(cpd["estado"])
        self.assertEqual(list(grupos), ["operativo", "operativo", "planificado", "operativo"])


if __name__ == "__main__":
    unittest.main()
