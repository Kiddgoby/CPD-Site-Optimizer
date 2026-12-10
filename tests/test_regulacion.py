"""Riesgo regulatorio: indicadores de la comunidad y avisos del RD 1032/2026."""
from src.models import regulacion
from src.models.escenarios import REGLAS


def test_indicadores_de_la_comunidad():
    assert regulacion.indicadores_ccaa("Aragón") == {"via_rapida": True, "restriccion_sequia": False}
    assert regulacion.indicadores_ccaa("Cataluña") == {"via_rapida": False, "restriccion_sequia": True}
    assert regulacion.indicadores_ccaa("Galicia") == {"via_rapida": True, "restriccion_sequia": False}
    assert regulacion.indicadores_ccaa("Castilla-La Mancha")["via_rapida"] is False


def test_via_rapida_y_puntuacion_siguen_la_rubrica_del_csv():
    import csv
    filas = list(csv.DictReader(open(regulacion.REGULACION_CSV, encoding="utf-8")))
    assert len(filas) == 19
    for f in filas:
        assert regulacion.puntuacion_rubrica(f) == int(f["puntuacion_regulatoria_1a5"]), f["ccaa"]
        tiene = f["ccaa"] in regulacion.via_rapida_ccaa()
        assert tiene == (f["criterio_a_instrumento_aplicado"] == "1"), f["ccaa"]
        if tiene:
            assert f["fuente_url"].startswith("https://"), f["ccaa"]
        assert "provisional" not in f["notas"].lower(), f["ccaa"]


def test_criterio_en_el_indice_experto():
    assert set(REGLAS["regulacion"]) == {"n_espacios_protegidos_10km", "nudo_cercano_en_concurso",
                                         "via_rapida", "restriccion_sequia"}
    assert REGLAS["regulacion"]["via_rapida"] is True


def test_proyecto_pequeno_sin_avisos_de_red():
    avisos = regulacion.avisos(0.3, 0.4, 1.3, 0.2, 0)
    assert avisos == []


def test_proyecto_grande_ineficiente_recibe_todos_los_avisos():
    avisos = regulacion.avisos(20, 26, 1.3, 1.8, 50)
    texto = " ".join(avisos)
    assert len(avisos) == 6
    assert "PUE 1,3" in texto and "WUE 1,8" in texto and "80 %" in texto


def test_proyecto_grande_que_cumple_solo_recibe_obligaciones_de_informar():
    avisos = regulacion.avisos(20, 24, 1.2, 0.1, 90)
    assert len(avisos) == 3
