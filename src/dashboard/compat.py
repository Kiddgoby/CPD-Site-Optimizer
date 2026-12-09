"""Compatibilidad con versiones de Streamlit sin el argumento ``alt`` (texto alternativo).

``alt`` llegó en versiones recientes de Streamlit; con Python 3.9 no se puede instalar
una versión que lo tenga. Se pasa solo si la función lo acepta, así la tabla y el mapa
salen igual en las dos versiones.
"""
from __future__ import annotations

import inspect


def con_alt(funcion, *args, alt: str | None = None, **kwargs):
    if alt:
        try:
            if "alt" in inspect.signature(funcion).parameters:
                kwargs["alt"] = alt
        except (TypeError, ValueError):
            pass
    return funcion(*args, **kwargs)
