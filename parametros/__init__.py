"""Carga de parámetros: datos del enunciado y supuestos declarados del consorcio.

Uso:
    from parametros import UNIDAD, CONSORCIO_A, supuesto
    UNIDAD["diseno"]["p_vapor_vivo_MPa"]      # 16.7
    supuesto("condensador", "TTD_K")         # falla si sigue pendiente
"""
from __future__ import annotations

import math
import tomllib
from pathlib import Path

_DIR = Path(__file__).parent


def _cargar(nombre: str) -> dict:
    with open(_DIR / nombre, "rb") as f:
        return tomllib.load(f)


UNIDAD = _cargar("unidad.toml")
CONSORCIO_A = _cargar("consorcio_a.toml")
SUPUESTOS = _cargar("supuestos.toml")


class SupuestoPendiente(RuntimeError):
    """Se intentó usar un supuesto que todavía no se ha definido."""


def supuesto(seccion: str, clave: str) -> float:
    """Valor de un supuesto declarado. Lanza SupuestoPendiente si aún vale "nan"."""
    entrada = SUPUESTOS[seccion][clave]
    valor = float(entrada["valor"])
    if math.isnan(valor):
        raise SupuestoPendiente(
            f"Supuesto [{seccion}].{clave} pendiente (lo define la tarea {entrada['tarea']}). "
            f"Declárelo en parametros/supuestos.toml antes de usarlo."
        )
    return valor
