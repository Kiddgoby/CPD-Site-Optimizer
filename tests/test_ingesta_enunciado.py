"""Tests de las ingestas añadidas para los datos del enunciado (sin red)."""
from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.ingest import (banda_ancha, clima_historico, common, ine_extra, run_all)


class FiltrosIneTests(unittest.TestCase):
    def test_padron_solo_ambos_sexos_municipios_y_desde_2015(self):
        self.assertTrue(ine_extra.keep_padron(
            "Total;17 Girona;17001 Agullana;De 65 a 69 años;1 de enero de 2022;55"))
        self.assertFalse(ine_extra.keep_padron(  # fila de provincia (sin municipio)
            "Total;17 Girona;;Todas las edades;1 de enero de 2022;793.478"))
        self.assertFalse(ine_extra.keep_padron(
            "Hombres;17 Girona;17001 Agullana;De 65 a 69 años;1 de enero de 2022;30"))
        self.assertFalse(ine_extra.keep_padron(
            "Total;17 Girona;17001 Agullana;De 65 a 69 años;1 de enero de 2014;50"))
        # Segovia (33570) no trae la columna Provincias
        self.assertTrue(ine_extra.keep_padron(
            "Total;40183 San Miguel de Bernuy;De 75 a 79 años;1 de enero de 2022;12"))
        self.assertFalse(ine_extra.keep_padron(
            "Hombres;40183 San Miguel de Bernuy;De 75 a 79 años;1 de enero de 2022;6"))

    def test_ree_co2_valida_respuesta_directa_y_envuelta(self):
        from src.ingest import ree_co2
        with tempfile.TemporaryDirectory() as temp:
            directa = Path(temp) / "a.json"
            directa.write_text(json.dumps({"data": {"id": "gen7"}, "included": [{"x": 1}]}),
                               encoding="utf-8")
            envuelta = Path(temp) / "b.json"
            envuelta.write_text(json.dumps({"ccaa": "X", "data": {"included": [{"x": 1}]}}),
                                encoding="utf-8")
            vacia = Path(temp) / "c.json"
            vacia.write_text(json.dumps({"data": {"id": "gen7"}}), encoding="utf-8")
            self.assertTrue(ree_co2._valid(directa))
            self.assertTrue(ree_co2._valid(envuelta))
            self.assertFalse(ree_co2._valid(vacia))

    def test_educacion_y_dirce(self):
        self.assertTrue(ine_extra.keep_educacion_500(
            "01001 Alegría-Dulantzi;Total;15 y más años;Educación superior;2024;800"))
        self.assertFalse(ine_extra.keep_educacion_500(
            "01001 Alegría-Dulantzi;Total;De 20 a 24 años;Total;2024;150"))
        self.assertTrue(ine_extra.keep_educacion_50("01006 Armiñón;Total;Total;2024;215"))
        self.assertFalse(ine_extra.keep_educacion_50("01006 Armiñón;Mujeres;Total;2024;100"))
        self.assertTrue(ine_extra.keep_dirce(
            "Total Nacional;01 Araba/Álava;01001 Alegría-Dulantzi;Total;2025;147"))
        self.assertFalse(ine_extra.keep_dirce("Total Nacional;;;Total;2025;3.310.824"))


class ParaleloTests(unittest.TestCase):
    def test_run_parallel_devuelve_los_fallidos_y_no_para(self):
        hechos = []
        lock = threading.Lock()

        def tarea(n):
            if n == 3:
                raise ValueError("falla")
            with lock:
                hechos.append(n)

        fallidos = common.run_parallel(tarea, range(6), workers=3, label="test")
        self.assertEqual(fallidos, [3])
        self.assertEqual(sorted(hechos), [0, 1, 2, 4, 5])

    def test_manifiesto_sin_lineas_mezcladas_con_hilos(self):
        with tempfile.TemporaryDirectory() as temp:
            manifest = Path(temp) / "_manifest.jsonl"
            with patch.object(common, "MANIFEST", manifest):
                common.run_parallel(lambda i: common._append_manifest({"i": i, "x": "y" * 500}),
                                    range(200), workers=8)
            lineas = manifest.read_text(encoding="utf-8").splitlines()
        self.assertEqual(sorted(json.loads(l)["i"] for l in lineas), list(range(200)))

    def test_watermarks_concurrentes_no_se_pierden(self):
        with tempfile.TemporaryDirectory() as temp:
            wm = Path(temp) / "_watermarks.json"
            with patch.object(common, "WATERMARKS", wm):
                common.run_parallel(lambda i: common.write_watermark(f"s{i}", str(i)),
                                    range(60), workers=8)
                datos = json.loads(wm.read_text(encoding="utf-8"))
        self.assertEqual(len(datos), 60)


class DescargaFiltradaTests(unittest.TestCase):
    def test_filtra_en_streaming_y_conserva_cabecera(self):
        respuesta = MagicMock(status_code=200)
        respuesta.iter_lines.return_value = [
            "﻿A;B".encode("utf-8"), b"1;x", b"2;y", "3;ñ".encode("utf-8")]
        respuesta.__enter__.return_value = respuesta
        with patch.object(common.requests, "get", return_value=respuesta):
            lineas = common.download_filtered_lines("http://x", lambda l: not l.startswith("2"))
        self.assertEqual(lineas, ["A;B", "1;x", "3;ñ"])

    def test_error_4xx_no_se_reintenta(self):
        respuesta = MagicMock(status_code=404)
        respuesta.__enter__.return_value = respuesta
        with patch.object(common.requests, "get", return_value=respuesta) as get:
            with self.assertRaises(common.APIRequestError):
                common.download_filtered_lines("http://x", lambda l: True)
        self.assertEqual(get.call_count, 1)


class OrquestadorTests(unittest.TestCase):
    def test_nuevas_registradas_y_cadena_osm_en_orden(self):
        for nombre in run_all.NUEVAS:
            self.assertIn(nombre, run_all.SOURCES)
        grupos = run_all.grupos_de_ejecucion(
            ["ine", "osm", "clima_historico", "osm_pbf", "aqueduct"])
        self.assertEqual(grupos[0], ["osm_pbf", "osm", "clima_historico"])
        self.assertIn(["ine"], grupos)
        self.assertIn(["aqueduct"], grupos)

    def test_clima_historico_30_anios(self):
        self.assertEqual(clima_historico.ANIO_FIN - clima_historico.ANIO_INI + 1, 30)

    def test_banda_ancha_elige_el_informe_mas_reciente(self):
        html = ('<a href="/docs/Cobertura_BA_Espa%C3%B1a_2021-2024_X.xlsx">a</a>'
                '<a href="/docs/Cobertura_BA_Espa%C3%B1a_2021-2025_X.xlsx">b</a>')
        with patch.object(banda_ancha, "http_get", return_value=MagicMock(text=html)):
            url = banda_ancha.url_mas_reciente()
        self.assertTrue(url.endswith("2021-2025_X.xlsx"))
        self.assertTrue(url.startswith("https://digital.gob.es/"))


if __name__ == "__main__":
    unittest.main()
