"""Tests del clasificador de viabilidad (fase 4) con datos sintéticos."""
from __future__ import annotations

import unittest

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from src.models import clasificador, split


class MetricasTests(unittest.TestCase):
    def test_precision_recall_at_k(self):
        y = np.array([1, 0, 1, 0, 0, 1])
        s = np.array([0.9, 0.8, 0.7, 0.1, 0.2, 0.05])
        p, r = clasificador.precision_recall_at_k(y, s, 3)
        self.assertAlmostEqual(p, 2 / 3)
        self.assertAlmostEqual(r, 2 / 3)

    def test_metricas_incluye_azar_y_k(self):
        y = np.r_[np.ones(5), np.zeros(195)]
        s = np.r_[np.linspace(1, 0.9, 5), np.linspace(0.5, 0, 195)]
        m = clasificador.metricas(y, s)
        self.assertAlmostEqual(m["pr_auc"], 1.0)
        self.assertAlmostEqual(m["pr_auc_azar"], 0.025)
        self.assertEqual(m["recall@10"], 1.0)


class SaturacionTests(unittest.TestCase):
    def test_saturacion_entre_0_y_1(self):
        v = pd.DataFrame({"mw_cpd_operativos_50km": [0, 50, 100, np.nan],
                          "mw_cpd_cartera_50km": [0, 50, 0, np.nan],
                          "mw_libres_max_50km": [0, 100, 0, 30]})
        s = clasificador.saturacion(v)
        self.assertEqual(list(s), [0.0, 0.5, 1.0, 0.0])


class VariablesTests(unittest.TestCase):
    def test_tema(self):
        self.assertEqual(clasificador.tema("pct_5g_3_5ghz"), "Conectividad")
        self.assertEqual(clasificador.tema("log_poblacion_50km"), "Población y talento")
        self.assertEqual(clasificador.tema("log_mw_libres_max_50km"), "Energía")
        self.assertEqual(clasificador.tema("zzz"), "Otros")

    def test_predictoras_excluye_fuga_e_identificadores(self):
        df = pd.DataFrame({"ine": ["01001"], "provincia": ["A"], split.ETIQUETA: [1],
                           "n_cpd_cartera": [1], "n_fac_peeringdb_50km": [3], "x": [0.5]})
        self.assertEqual(clasificador.predictoras(df), ["x"])

    def test_predictoras_rechaza_texto(self):
        df = pd.DataFrame({"ine": ["01001"], split.ETIQUETA: [1], "x": ["texto"]})
        with self.assertRaises(Exception):
            clasificador.predictoras(df)


class ValidacionTemporalTests(unittest.TestCase):
    def test_solo_municipios_sin_cpd_y_futuro_como_positivo(self):
        df = pd.DataFrame({split.ETIQUETA: [1, 0, 0, 0, 0, 0],
                           "n_cpd_cartera": [3, 1, 0, 0, 2, 0],
                           "log_poblacion": [9, 8, 1, 2, 3, 4]})
        score = np.array([0.99, 0.9, 0.1, 0.2, 0.8, 0.3])
        t = clasificador.validacion_temporal(df, score)
        self.assertEqual(t["candidatos"], 5)        # el que ya tiene CPD queda fuera
        self.assertEqual(t["con_cpd_futuro"], 2)
        self.assertAlmostEqual(t["modelo"]["pr_auc"], 1.0)
        self.assertEqual(t["en_top_100"], 2)
        self.assertEqual(t["puesto_mediano"], 1.5)


class FueraDeMuestraTests(unittest.TestCase):
    def test_cada_municipio_puntuado_sin_ver_su_provincia(self):
        rng = np.random.default_rng(0)
        n = 600
        df = pd.DataFrame({"x": rng.normal(size=n), "provincia": rng.integers(0, 20, n).astype(str)})
        df[split.ETIQUETA] = (df["x"] + rng.normal(scale=0.5, size=n) > 1.6).astype(int)
        oof = clasificador.predicciones_fuera_de_muestra(
            LogisticRegression(class_weight="balanced"), df, ["x"])
        self.assertEqual(len(oof), n)
        self.assertFalse(np.isnan(oof).any())
        self.assertGreater(np.corrcoef(oof, df["x"])[0, 1], 0.8)


if __name__ == "__main__":
    unittest.main()
