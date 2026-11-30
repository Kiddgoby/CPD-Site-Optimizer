from __future__ import annotations

import pandas as pd

from src.etl import infra_extra as ie


def test_filas_osm_acepta_lat_lon_directos_y_center():
    elementos = [
        {"type": "node", "id": 1, "lat": 40.0, "lon": -3.0, "tags": {"plant:source": "solar"}},
        {"type": "way", "id": 2, "center": {"lat": 41.0, "lon": -4.0}, "tags": {"plant:source": "wind"}},
        {"type": "way", "id": 3, "tags": {"plant:source": "gas"}},
    ]
    filas, sin_coords = ie._filas_osm(elementos, {"plant:source": "fuente"})

    assert sin_coords == 1
    assert [f["id"] for f in filas] == ["node/1", "way/2"]
    assert [f["fuente"] for f in filas] == ["solar", "wind"]
    assert filas[1]["lat"] == 41.0 and filas[1]["lon"] == -4.0


def test_deduplicar_por_id_y_por_coordenadas():
    df = pd.DataFrame({
        "id": ["a", "a", "b", "c"],
        "lat": [40.0, 40.0, 40.0, 40.0000001],
        "lon": [-3.0, -3.0, -3.0, -3.0],
    })
    out = ie._deduplicar(df, "test")

    # "a" repetido se quita por id; "b" y "c" comparten coordenadas (a 6 decimales)
    assert list(out["id"]) == ["a"]


def test_conteo_y_distancia_dentro_del_radio():
    muni = pd.DataFrame({"lat": [40.0], "lon": [-3.0]})
    pts = pd.DataFrame({"lat": [40.1, 41.0], "lon": [-3.0, -3.0]})  # ~11 km y ~111 km

    assert ie._distancia_km(muni, pts)[0] == 11.12
    assert int(ie._contar(muni, pts, 25)[0]) == 1
    assert int(ie._contar(muni, pts, 200)[0]) == 2
    assert int(ie._contar(muni, pts.iloc[0:0], 25)[0]) == 0


def test_ix_se_ubica_por_ciudad_con_variantes_de_nombre():
    muni = pd.DataFrame({
        "municipio": ["Elx / Elche", "Madrid", "Elche de la Sierra"],
        "lat": [38.27, 40.42, 38.5],
        "lon": [-0.70, -3.70, -2.0],
    })
    ix = pd.DataFrame({"id": [1, 2, 3], "city": ["Elche", "Madrid", "Eirenia"]})

    out = ie._ix_en_municipios(ix, muni)

    assert set(out["id"]) == {"1", "2"}
    lat_elche = out.loc[out["id"] == "1", "lat"].iloc[0]
    assert lat_elche == 38.27
