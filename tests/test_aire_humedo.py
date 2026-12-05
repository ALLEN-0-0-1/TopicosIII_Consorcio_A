"""Validación de C2 (aire húmedo).

Fuentes independientes:
1. ASHRAE Handbook - Fundamentals (2017), cap. 1, Tabla 2 (aire saturado a 101,325 kPa), fila 20 °C:
   W_s = 0,014758 kg/kg_as, v_s = 0,8497 m³/kg_as, h_s = 57,555 kJ/kg_as. Tolerancia 0,5 %.
   (VERIFICAR A MANO en la tabla; las demás filas también sirven.)
2. Modelo ideal de ASHRAE (cap. 1, ecs. 22 y 32) con p_ws de IAPWS: W = 0,621945·p_w/(p - p_w),
   h = 1,006·t + W·(2501 + 1,86·t) kJ/kg_as. Difiere de HAPropsSI en ~0,4 % en W porque no tiene el
   "factor de mejora" (interacción aire-vapor, ~1,004 a 1 atm): está explicado, no escondido.
Además: conservación de masa y energía en mezcla y condensación.
"""
import pytest

from propiedades import agua
from propiedades import aire_humedo as A
from propiedades.agua import PropiedadError

P0 = 101325.0
TOL = 0.005


def test_tabla_ashrae_20C_saturado():
    e = A.estado_pTR(P0, 293.15, 1.0)
    assert e.W == pytest.approx(0.014758, rel=TOL)
    assert e.v == pytest.approx(0.8497, rel=TOL)
    assert e.h == pytest.approx(57.555e3, rel=TOL)


def test_modelo_ideal_ashrae_en_condicion_de_coronel():
    t, R = 13.5, 0.80
    e = A.estado_pTR(P0, t + 273.15, R)
    pw = R * agua.p_sat(t + 273.15)
    W = 0.621945 * pw / (P0 - pw)
    h = (1.006 * t + W * (2501 + 1.86 * t)) * 1e3
    assert e.W == pytest.approx(W, rel=TOL)
    assert e.h == pytest.approx(h, rel=TOL)


def test_saturado_punto_de_rocio_igual_a_T():
    e = A.estado_pTR(P0, 290.0, 1.0)
    assert e.T_dp == pytest.approx(290.0, abs=1e-3)
    assert e.T_wb == pytest.approx(290.0, abs=1e-3)


def test_condensacion_conserva_masa_y_energia():
    e1 = A.estado_pTR(P0, 286.65, 0.80)
    r = A.intercambio_calor(e1, 278.15)
    assert r.m_cond > 0
    assert e1.W == pytest.approx(r.estado.W + r.m_cond, rel=1e-12)
    h_f = agua.desde_Tx(278.15, 0.0).h
    assert e1.h + r.q == pytest.approx(r.estado.h + r.m_cond * h_f, rel=1e-12)


def test_calentamiento_sensible_W_constante():
    e1 = A.estado_pTR(P0, 286.65, 0.80)
    r = A.intercambio_calor(e1, 303.15)
    assert r.m_cond == 0.0 and r.estado.W == pytest.approx(e1.W, rel=1e-6) and r.q > 0


def test_mezcla_conserva_agua_y_energia():
    e1, e2 = A.estado_pTR(P0, 283.15, 0.9), A.estado_pTR(P0, 303.15, 0.4)
    e3, m3 = A.mezcla_adiabatica(e1, 2.0, e2, 1.0)
    assert m3 == 3.0
    assert e3.W == pytest.approx((2 * e1.W + e2.W) / 3, rel=1e-6)
    assert e3.h == pytest.approx((2 * e1.h + e2.h) / 3, rel=1e-5)


def test_errores_explicitos():
    with pytest.raises(PropiedadError):
        A.estado_pTR(P0, 150.0, 0.5)
    with pytest.raises(PropiedadError):
        A.estado_pTW(P0, 293.15, 0.05)  # sobresaturado
    with pytest.raises(PropiedadError):
        A.intercambio_calor(A.estado_pTR(P0, 293.15, 0.9), 270.0)  # condensado congelado
