"""Validación de C5 (sal solar, correlaciones de Zavoico 2001).

Fuentes independientes (correlaciones transcritas por el grupo en comparacion_fuentesV2; VERIFICAR
los coeficientes en los PDF):
- Bauer et al. (2013), Applied Energy 111, 1114-1119, doi:10.1016/j.apenergy.2013.04.072:
  ρ = 2106 - 0,66795·t ; cp = 1540,4 + 0,030924·t ; k = 0,3804 + 3,452e-4·t (t en °C).
  Incertidumbres declaradas por la fuente: ρ ±1,5 %, cp ±7 %, k ±1,5 %.
- Janz (1988), J. Phys. Chem. Ref. Data 17 (Suppl. 2): ρ = 2,2905 - 6,7242e-4·T g/cm³ ;
  μ = 0,08720·exp(16980,40/(R·T)) mPa·s (T en K).
Rango comparado: 290-565 °C (el de uso; incluye los 10 K extrapolados bajo 300 °C).

Desviaciones sobre 0,5 % (explicadas, no escondidas):
- cp: hasta 3,6 % contra Bauer. Zavoico tiene pendiente (cp crece con T) y Bauer es casi plano.
  Está dentro de la incertidumbre de la medición de Bauer (±7 %). Efecto: el inventario de sal del
  Hito 2 tiene ±3 % de incertidumbre por esta sola causa (declarar en el informe).
- μ: hasta 15 % contra Janz. El polinomio de Zavoico es un ajuste y Janz es la evaluación crítica de
  datos. μ solo afecta caídas de presión y coeficientes de película, no los balances de energía.
- k: hasta 4,4 % contra Bauer. Afecta solo la transferencia de calor del generador de vapor.
"""
import math

import numpy as np
import pytest

from propiedades import sal_solar as S
from propiedades.agua import PropiedadError

K0 = 273.15
R = 8.314
T = np.linspace(290.0, 565.0, 56) + K0
t = T - K0
TOL = 0.005


def _max_rel(a, b):
    return float(np.max(np.abs(np.asarray(a) / np.asarray(b) - 1.0)))


def test_densidad_contra_janz_y_bauer():
    rho = [S.densidad(x) for x in T]
    assert _max_rel(rho, 1000 * (2.2905 - 6.7242e-4 * T)) < TOL
    assert _max_rel(rho, 2106 - 0.66795 * t) < TOL


def test_cp_contra_bauer_dentro_de_su_incertidumbre():
    d = _max_rel([S.cp(x) for x in T], 1540.4 + 0.030924 * t)
    assert 0.005 < d < 0.07  # mayor que 0,5 %: explicado en el docstring


def test_viscosidad_contra_janz():
    d = _max_rel([S.viscosidad(x) for x in T], 0.08720e-3 * np.exp(16980.40 / (R * T)))
    assert d < 0.15


def test_conductividad_contra_bauer():
    assert _max_rel([S.conductividad(x) for x in T], 0.3804 + 3.452e-4 * t) < 0.05


def test_delta_h_y_delta_s_son_integrales_de_cp():
    T1, T2 = 290 + K0, 565 + K0
    x = np.linspace(T1, T2, 20001)
    c = np.array([S.cp(v) for v in x])
    assert S.delta_h(T1, T2) == pytest.approx(np.trapezoid(c, x), rel=1e-8)
    assert S.delta_s(T1, T2) == pytest.approx(np.trapezoid(c / x, x), rel=1e-8)
    assert S.delta_h(T1, T2) == pytest.approx(417e3, rel=0.01)  # orden de magnitud: ~1,5 kJ/kgK · 275 K


def test_exergia_menor_que_energia():
    T0 = 13.5 + K0
    dex = S.delta_ex(290 + K0, 565 + K0, T0)
    dh = S.delta_h(290 + K0, 565 + K0)
    # factor de Carnot a la temperatura media termodinámica Δh/Δs
    Tm = dh / S.delta_s(290 + K0, 565 + K0)
    assert dex == pytest.approx(dh * (1 - T0 / Tm), rel=1e-12)
    assert 0.5 < dex / dh < 0.65


def test_rango_explicito():
    S.estado(290 + K0)
    S.estado(600 + K0)
    for malo in (280 + K0, 610 + K0, math.nan):
        with pytest.raises(PropiedadError):
            S.cp(malo)
