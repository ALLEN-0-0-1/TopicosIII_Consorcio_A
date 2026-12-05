"""Validación de la Sección 5 del enunciado: saturación, vapor vivo y agua de mar contra fuentes
independientes, tolerancia 0,5 %. (El aire húmedo está en test_aire_humedo.py: ASHRAE Tabla 2,
modelo ideal de ASHRAE y, aquí, la presión de saturación de Hyland y Wexler.)

Fuentes
-------
S1. IAPWS-IF97 (Wagner et al. 2000, J. Eng. Gas Turbines Power 122(1) 150-182,
    doi:10.1115/1.483186): valores de verificación publicados en la propia formulación
    (Tabla 5 región 1, Tabla 15 región 2, Tabla 35 región 4). Son números impresos, no el código.
S2. IAPWS-95 (Wagner y Pruß 2002, J. Phys. Chem. Ref. Data 31(2) 387-535, doi:10.1063/1.1461829):
    puntos fijos (punto triple 611,657 Pa; ebullición normal 373,124 K) y el backend HEOS.
S3. Implementación IF97 de CoolProp como segundo motor, en los estados de la planta.
S4. UNESCO EOS-80, ecuación de una atmósfera (Millero y Poisson 1981, Deep-Sea Res. 28A 625-629,
    doi:10.1016/0198-0149(81)90122-9), con su valor de control ρ(35, 5 °C) = 1027,67547 kg/m³.
S5. Hyland y Wexler (1983), ASHRAE Trans. 89(2A) 500-519 (ASHRAE Fundamentals, cap. 1, ec. 6):
    presión de saturación sobre agua líquida.

VERIFICAR A MANO: los valores impresos de S1, S2 y S4 contra los documentos originales.
"""
import math

import pytest

from parametros import dato
from propiedades import aire_humedo as A
from propiedades import agua
from propiedades import agua_mar as M

TOL = 0.005
K0 = 273.15


# --- Saturación -------------------------------------------------------------------------------
@pytest.mark.parametrize("T, p_MPa", [(300.0, 0.353658941e-2), (500.0, 0.263889776e1), (600.0, 0.123443146e2)])
def test_saturacion_tabla35_IF97(T, p_MPa):
    assert agua.p_sat(T) == pytest.approx(p_MPa * 1e6, rel=TOL)


def test_saturacion_puntos_fijos_IAPWS95():
    assert agua.p_sat(273.16) == pytest.approx(611.657, rel=TOL)
    assert agua.T_sat(101325.0) == pytest.approx(373.124, rel=TOL)


@pytest.mark.parametrize("p", [5e3, 36.4e3, 0.925e6, 16.7e6])
def test_saturacion_HEOS_vs_IF97_en_la_planta(p):
    T95 = agua.T_sat(p)
    try:
        agua.usar_backend("IF97")
        T97 = agua.T_sat(p)
    finally:
        agua.usar_backend("HEOS")
    assert T95 == pytest.approx(T97, rel=TOL)


# --- Vapor vivo y líquido comprimido --------------------------------------------------------------
@pytest.mark.parametrize("T, p_MPa, h_kJ, s_kJ", [
    (500.0, 3.0, 975.542239, 2.58041912),     # Tabla 5, región 1
    (700.0, 30.0, 2631.49474, 5.17540298),    # Tabla 15, región 2 (alta presión, cerca del vivo)
    (700.0, 0.0035, 3335.68375, 10.1749996),  # Tabla 15, región 2 (casi gas ideal)
])
def test_tablas_verificacion_IF97(T, p_MPa, h_kJ, s_kJ):
    e = agua.desde_pT(p_MPa * 1e6, T)
    assert e.h == pytest.approx(h_kJ * 1e3, rel=TOL)
    assert e.s == pytest.approx(s_kJ * 1e3, rel=TOL)


def test_vapor_vivo_HEOS_vs_IF97():
    p = dato("unidad", "diseno", "p_vapor_vivo_MPa") * 1e6
    T = dato("unidad", "diseno", "T_vapor_vivo_C") + K0
    e95 = agua.desde_pT(p, T)
    try:
        agua.usar_backend("IF97")
        e97 = agua.desde_pT(p, T)
    finally:
        agua.usar_backend("HEOS")
    assert e95.h == pytest.approx(e97.h, rel=TOL)
    assert e95.s == pytest.approx(e97.s, rel=TOL)
    assert e95.v == pytest.approx(e97.v, rel=TOL)


# --- Agua de mar ------------------------------------------------------------------------------------
def _rho_eos80(S_psu: float, t: float) -> float:
    """Densidad a 1 atm de UNESCO EOS-80 (Millero y Poisson 1981). t en °C (IPTS-68 ≈ ITS-90 aquí)."""
    rw = (999.842594 + 6.793952e-2 * t - 9.095290e-3 * t**2 + 1.001685e-4 * t**3
          - 1.120083e-6 * t**4 + 6.536332e-9 * t**5)
    a = 8.24493e-1 - 4.0899e-3 * t + 7.6438e-5 * t**2 - 8.2467e-7 * t**3 + 5.3875e-9 * t**4
    b = -5.72466e-3 + 1.0227e-4 * t - 1.6546e-6 * t**2
    c = 4.8314e-4
    return rw + a * S_psu + b * S_psu**1.5 + c * S_psu**2


def test_eos80_valor_de_control():
    """Primero se valida la transcripción de la fórmula con el valor de control publicado."""
    assert _rho_eos80(35.0, 5.0) == pytest.approx(1027.67547, abs=1e-4)


@pytest.mark.parametrize("t", [10.0, 13.5, 16.5, 25.0])
def test_densidad_mar_MITSW_vs_EOS80(t):
    S_psu = 33.6  # salinidad práctica de la costa de Coronel (equivale a los 33,8 g/kg declarados)
    e = M.estado(t + K0, S=M.psu_a_fraccion_masica(S_psu))
    assert e.rho == pytest.approx(_rho_eos80(S_psu, t), rel=TOL)


@pytest.mark.parametrize("t", [10.0, 20.0, 30.0])
def test_mar_limite_agua_pura_vs_IAPWS95(t):
    """Con S = 0 el agua de mar debe ser agua pura: contraste con IAPWS-95 (fuente independiente)."""
    e = M.estado(t + K0, S=0.0)
    w = agua.desde_pT(101325.0, t + K0)
    assert e.rho == pytest.approx(1.0 / w.v, rel=TOL)


# --- Aire húmedo: tercera fuente ------------------------------------------------------------------
@pytest.mark.parametrize("t", [5.0, 13.5, 30.0])
def test_aire_saturado_vs_hyland_wexler(t):
    """W de saturación con p_ws de Hyland y Wexler (1983) y gas ideal. El factor de mejora real
    (~1,004) que HAPropsSI sí incluye queda dentro de la tolerancia."""
    T, p = t + K0, 101325.0
    ln_pws = (-5.8002206e3 / T + 1.3914993 - 4.8640239e-2 * T + 4.1764768e-5 * T**2
              - 1.4452093e-8 * T**3 + 6.5459673 * math.log(T))
    pws = math.exp(ln_pws)
    W = 0.621945 * pws / (p - pws)
    assert A.estado_pTR(p, T, 1.0).W == pytest.approx(W, rel=TOL)
