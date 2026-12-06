"""Validación de C7 (exergía).

- Contraste independiente: la exergía del vapor vivo con IAPWS-95 (HEOS) y con IAPWS-IF97 (otra
  formulación, la de las tablas industriales) dentro de 0,5 %.
- Contraste analítico: la exergía física del aire seco con HAPropsSI coincide con la de un gas ideal
  de cp constante, ex = cp·[(T - T0) - T0·ln(T/T0)] + R·T0·ln(p/p0), dentro de 0,5 % (Kotas 1995, ec. 2.27).
- Identidades físicas que cualquier implementación correcta debe cumplir:
  la atmósfera de referencia tiene exergía química nula; el estado muerto tiene exergía física nula;
  el agua líquida tiene exergía química nula si el aire está saturado; la exergía del calor de la sal
  es Δh·(1 - T0/T̄) con T̄ = Δh/Δs.
- Parametrización: subir T0 baja la exergía del vapor vivo (el ambiente "vale" más).
"""
import math

import pytest

from propiedades import agua
from propiedades import aire_humedo as A
from propiedades import exergia as X
from propiedades import sal_solar as S

K0 = 273.15
TOL = 0.005


@pytest.fixture(scope="module")
def em():
    return X.EstadoMuerto.desde_parametros()


def test_vapor_vivo_HEOS_vs_IF97(em):
    a = X.fisica_agua(agua.desde_pT(16.7e6, 538 + K0), em)
    try:
        agua.usar_backend("IF97")
        b = X.fisica_agua(agua.desde_pT(16.7e6, 538 + K0), em)
    finally:
        agua.usar_backend("HEOS")
    assert a == pytest.approx(b, rel=TOL)
    assert 1.4e6 < a < 1.7e6


def test_aire_seco_contra_gas_ideal(em):
    T, p = 80 + K0, em.p0
    e = A.estado_pTW(p, T, 0.0)
    ex = X.fisica_aire_humedo(e, em)
    cp = 0.5 * (A.estado_pTW(p, T, 0.0).cp + A.estado_pTW(p, em.T0, 0.0).cp)
    ideal = cp * ((T - em.T0) - em.T0 * math.log(T / em.T0))
    assert ex == pytest.approx(ideal, rel=TOL)


def test_estado_muerto_es_cero(em):
    assert X.fisica_agua(agua.desde_pT(em.p0, em.T0), em) == pytest.approx(0.0, abs=1e-6)
    assert X.fisica_agua_mar(em.T0, em=em) == pytest.approx(0.0, abs=1e-9)
    ea = A.estado_pTR(em.p0, em.T0, em.HR0)
    assert X.fisica_aire_humedo(ea, em) == pytest.approx(0.0, abs=1e-3)
    assert X.quimica_aire_humedo(ea.W, em) == pytest.approx(0.0, abs=1e-9)
    assert X.quimica_mezcla_gases(em.atmosfera, em) == pytest.approx(0.0, abs=1e-6)


def test_agua_liquida_y_aire_saturado(em):
    assert X.quimica_agua_liquida(em.con(HR0=1.0)) == pytest.approx(0.0, abs=1e-12)
    assert X.quimica_agua_liquida(em) > 0
    # aire más seco o más húmedo que el ambiente tiene exergía química positiva
    assert X.quimica_aire_humedo(0.5 * em.W0, em) > 0 and X.quimica_aire_humedo(1.5 * em.W0, em) > 0


def test_exergia_del_calor_de_la_sal(em):
    # 300 °C y no 290: Zavoico solo está definido en 300-600 °C (no se extrapola)
    T1, T2 = 300 + K0, 565 + K0
    Tm = X.T_media_termodinamica(S.delta_h(T1, T2), S.delta_s(T1, T2))
    assert X.fisica_sal(T1, T2, em) == pytest.approx(S.delta_h(T1, T2) * X.factor_carnot(Tm, em), rel=1e-12)


def test_estado_muerto_parametrizable(em):
    e = agua.desde_pT(16.7e6, 538 + K0)
    frio, caliente = X.fisica_agua(e, em.con(T0=11 + K0)), X.fisica_agua(e, em.con(T0=16.5 + K0))
    assert frio > caliente


def test_especie_sin_dato():
    from propiedades.agua import PropiedadError
    with pytest.raises(PropiedadError):
        X.quimica_especie("Xe")
