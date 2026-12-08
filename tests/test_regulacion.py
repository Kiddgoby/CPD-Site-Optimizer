"""Riesgo regulatorio: indicadores de la comunidad y avisos del RD 1032/2026."""
from src.models import regulacion
from src.models.escenarios import REGLAS


def test_indicadores_de_la_comunidad():
    assert regulacion.indicadores_ccaa("Aragón") == {"via_rapida": True, "restriccion_sequia": False}
    assert regulacion.indicadores_ccaa("Cataluña") == {"via_rapida": False, "restriccion_sequia": True}
    assert regulacion.indicadores_ccaa("Galicia") == {"via_rapida": False, "restriccion_sequia": False}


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
