"""Correlaciones de costo e ingeniería económica básica (T3.2; base para el CAPEX del Hito 4).

Todos los costos salen en USD de 2023 (CEPCI 797,9). El índice CEPCI corrige la inflación de los
equipos de proceso: C(2023) = C(ref)·CEPCI(2023)/CEPCI(ref).

Intercambiadores (Seider et al., cap. 22, con el método de módulo de Guthrie)
-----------------------------------------------------------------------------
    C_P(CS) = exp(a - b ln A + c ln² A)            acero al carbono, baja presión, A en pie²
    C_BM    = C_P(CS)·[F_BM + (F_P·F_M - 1)]       instalado
El material y la presión encarecen el equipo, no su montaje: por eso F_P·F_M multiplica solo al costo
de compra y no al factor de módulo completo. La correlación es la única parte del código que usa
unidades inglesas; entra y sale en SI.

F_P viene de la presión en la carcasa. Aquí el agua a alta presión va por los tubos, que la soportan
con menos acero: usar F_P con la presión del agua es CONSERVADOR (encarece el área). Por eso el costo
de los intercambiadores es una de las variables de la sensibilidad.
"""
from __future__ import annotations

import math

from parametros import supuesto
from propiedades.agua import PropiedadError

PIE2 = 0.09290304        # m²
PSI = 6894.757           # Pa
P_ATM = 101325.0
MATERIALES = ("inox", "CrMo")


def _s(clave: str) -> float:
    return supuesto("costo_intercambiador", clave)


def factor_recuperacion_capital(tasa: float | None = None, anos: float | None = None) -> float:
    """Fracción de la inversión que se paga cada año [1/año]: i(1+i)^n / ((1+i)^n - 1)."""
    i = supuesto("economia", "tasa_descuento_frac") if tasa is None else tasa
    n = supuesto("economia", "vida_anos") if anos is None else anos
    if i < 0 or n <= 0:
        raise ValueError("La tasa no puede ser negativa y la vida debe ser positiva")
    return 1.0 / n if i == 0 else i * (1 + i) ** n / ((1 + i) ** n - 1)


def factor_presion(p: float) -> float:
    """F_P de Seider para tubo y carcasa; p absoluta [Pa]. Vale 1 bajo ~100 psig."""
    x = (p - P_ATM) / PSI / 100.0
    if x < 1.0:
        return 1.0
    return 0.9803 + 0.018 * x + 0.0017 * x**2


def costo_carcasa(A: float, p: float, material: str) -> float:
    """USD de 2023, instalado, de UNA carcasa de A [m²] (dentro del rango de la correlación)."""
    if material not in MATERIALES:
        raise ValueError(f"material desconocido: {material} (usa {MATERIALES})")
    if not _s("A_min_m2") <= A <= _s("A_max_m2") * (1 + 1e-9):
        raise PropiedadError(f"Área de carcasa {A:.1f} m² fuera del rango de la correlación")
    a2 = A / PIE2
    ln = math.log(a2)
    C_P = math.exp(_s("a") - _s("b") * ln + _s("c") * ln**2)
    F_M = _s(f"FM_{material}_a") + (a2 / 100.0) ** _s(f"FM_{material}_b")
    C_BM = C_P * (_s("F_modulo") + factor_presion(p) * F_M - 1.0)
    return C_BM * supuesto("economia", "CEPCI_base") / _s("CEPCI_correlacion")


def costo_intercambiador(A: float, p: float, material: str) -> float:
    """USD de 2023 de un servicio de A [m²], repartido en carcasas del tamaño máximo.

    El número de carcasas se trata como continuo (A/A_max). Con un número entero el costo daría un
    salto cada vez que se agrega una carcasa y el óptimo caería en uno de esos saltos, que son del
    redondeo y no del proceso. El entero se usa al diseñar la red (T3.3)."""
    if A <= 0:
        raise PropiedadError("Área no positiva")
    A_max = _s("A_max_m2")
    n = max(1.0, A / A_max)
    return n * costo_carcasa(A / n, p, material)


def n_carcasas(A: float) -> int:
    return max(1, math.ceil(A / _s("A_max_m2") - 1e-9))
