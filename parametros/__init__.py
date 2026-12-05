"""Carga de parámetros: datos del enunciado y supuestos declarados del consorcio.

Uso:
    from parametros import UNIDAD, CONSORCIO_A, supuesto, dato
    UNIDAD["diseno"]["p_vapor_vivo_MPa"]          # 16.7 (acceso directo al diccionario)
    dato("unidad", "diseno", "p_vapor_vivo_MPa")  # 16.7 (con error claro si la clave no existe)
    supuesto("condensador", "TTD_K")              # falla con SupuestoPendiente si vale "nan"
    supuesto_texto("condensador", "criterio_UA")  # "A" (supuestos cualitativos)

Por qué existe: las convenciones prohíben los números mágicos. Todo dato del enunciado se lee de
unidad.toml o consorcio_a.toml, y todo supuesto de supuestos.toml. Este módulo es el único punto
de lectura, para que un cambio de valor quede en un solo lugar y sea trazable.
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
_ARCHIVOS = {"unidad": UNIDAD, "consorcio_a": CONSORCIO_A}


class SupuestoPendiente(RuntimeError):
    """Se intentó usar un supuesto que todavía no se ha definido."""


def dato(archivo: str, seccion: str, clave: str) -> float:
    """Dato del enunciado. archivo = "unidad" o "consorcio_a"."""
    try:
        return float(_ARCHIVOS[archivo][seccion][clave])
    except KeyError as err:
        raise KeyError(f"No existe {archivo}.toml [{seccion}] {clave}") from err


def _entrada(seccion: str, clave: str) -> dict:
    try:
        return SUPUESTOS[seccion][clave]
    except KeyError as err:
        raise KeyError(f"No existe supuestos.toml [{seccion}] {clave}: decláralo antes de usarlo") from err


def supuesto(seccion: str, clave: str) -> float:
    """Valor de un supuesto declarado. Lanza SupuestoPendiente si aún vale "nan"."""
    entrada = _entrada(seccion, clave)
    valor = float(entrada["valor"])
    if math.isnan(valor):
        raise SupuestoPendiente(
            f"Supuesto [{seccion}].{clave} pendiente (lo define la tarea {entrada['tarea']}). "
            f"Declárelo en parametros/supuestos.toml antes de usarlo."
        )
    return valor


def supuesto_texto(seccion: str, clave: str) -> str:
    """Valor de un supuesto CUALITATIVO (p. ej. criterio_UA = "A"), devuelto como texto."""
    return str(_entrada(seccion, clave)["valor"])
