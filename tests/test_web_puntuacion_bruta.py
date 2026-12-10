"""La ficha de la web pinta la puntuación bruta si el municipio la trae y no falla si falta.

Ejecuta la función de src/web_cliente/js/porque.js con Node; si Node no está instalado, se salta.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
JS = RAIZ / "src" / "web_cliente" / "js"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node no está instalado")

PRUEBA = """
const { puntuacionBruta } = await import(%s);
const casos = JSON.parse(process.argv[1]);
console.log(JSON.stringify(casos.map((c) => puntuacionBruta(c))));
"""


def _pintar(casos):
    url = json.dumps((JS / "porque.js").as_uri())
    salida = subprocess.run(
        ["node", "--input-type=module", "-e", PRUEBA % url, json.dumps(casos)],
        capture_output=True, text=True, encoding="utf-8", check=True, cwd=RAIZ,
    )
    return json.loads(salida.stdout)


def test_pinta_la_puntuacion_redondeada_y_no_falla_si_falta():
    con, del_formula, sin_dato, vacio, sin_nada = _pintar([
        {"viabilidad": {"nota_global": 100.0, "nota_bruta": 66.6}},
        {"formula": {"nota_global": 98.0, "nota_bruta": 61.2}},
        {"viabilidad": {"nota_global": 50.0}},
        {"viabilidad": {"nota_global": 50.0, "nota_bruta": None}},
        {},
    ])
    assert "Puntuación según nuestro criterio: 67&nbsp;de&nbsp;100" in con
    assert "Media ponderada de las notas de los 9 bloques" in con
    assert "Puntuación según nuestro criterio: 61&nbsp;de&nbsp;100" in del_formula
    assert sin_dato == vacio == sin_nada == ""
    # No se presenta como probabilidad ni como «% de viabilidad».
    assert "%" not in con and "probabilidad" not in con.lower()


def test_la_linea_nueva_tiene_traduccion_al_ingles():
    ingles = (JS / "ingles.js").read_text(encoding="utf-8")
    assert "Score by our criteria: {1} out of 100" in ingles
    assert "Media ponderada de las notas de los 9 bloques. Ningún municipio" in ingles
