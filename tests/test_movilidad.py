import pandas as pd
import pytest

from src.etl import movilidad


def test_nacimiento_separa_origen_espanol_y_extranjero(tmp_path, monkeypatch):
    monkeypatch.setattr(movilidad, "ENTRADA", tmp_path)
    filas = pd.DataFrame({
        "Municipios": ["09059 Burgos"] * 4,
        "Sexo": ["Total"] * 4,
        "Edad": ["Todas las edades"] * 4,
        movilidad.CATEGORIA: ["Total", movilidad.EN_MUNICIPIO, movilidad.EXTRANJERO, "Total"],
        "Periodo": ["2025", "2025", "2025", "2024"],
        "Total": ["1.000", "600", "150", "900"],
    })
    filas.to_csv(tmp_path / movilidad.NACIMIENTO, sep=";", index=False)
    datos = movilidad.nacimiento()
    assert datos.index.tolist() == ["09059"]
    assert datos.iloc[0].tolist() == [25.0, 15.0]


def test_empleo_usa_total_censal_y_no_inventa_celdas_ocultas(tmp_path, monkeypatch):
    monkeypatch.setattr(movilidad, "ENTRADA", tmp_path)
    for archivo, municipios, total in (
        ("ocupados_69991.csv", ["09059 Burgos"], ["100"]),
        ("ocupados_70001.csv", ["01006 Armiñón"], ["20"]),
    ):
        pd.DataFrame({"Municipio": municipios, "Sexo": ["Total"], "Ocupación": ["Total"],
                      "Periodo": ["2024"], "Total": total}).to_csv(tmp_path / archivo, sep=";", index=False)
    matriz = pd.DataFrame([
        ["09", "059", "09", "059", "30"],
        ["09", "059", "50", "297", "50"],
        ["01", "006", "09", "059", "5"],
    ])
    monkeypatch.setattr(movilidad.pd, "read_excel", lambda *args, **kwargs: matriz.copy())
    datos = movilidad.empleo_local()
    assert datos["09059"] == pytest.approx(30)
    assert pd.isna(datos["01006"])
