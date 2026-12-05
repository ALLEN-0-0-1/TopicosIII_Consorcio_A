"""Pruebas del condensador acoplado a la turbina (T1.5).

Qué se verifica y por qué:
- La calibración cumple sus dos condiciones (5 kPa en diseño y ΔT = 8 K al 105 % en el peor mar).
- Primera ley del acople: el calor que rechaza la turbina es el que recibe el mar (MITSW).
- Contraste con T1.3: el TTD de diseño coincide con el de la hipótesis A (11,75 K) dentro de 0,5 %.
  No es idéntico porque ahora el caudal se fija con el calor del modelo acoplado y la salinidad
  declarada (33,8 g/kg en vez de 34 g/kg provisional).
- Física: p_cond sube con la temperatura del mar y con la carga.
- La búsqueda de restricciones detecta el cruce del +15 % en un mar frío (10 °C) y ninguno a 13,5 °C.
"""
import pytest

from ciclo import condensador_planta as CP
from ciclo import fuera_diseno as F
from parametros import dato
from propiedades import agua_mar as M

K0 = 273.15
TOL = 0.005


@pytest.fixture(scope="module")
def ref():
    cfg, _ = F.config_diseno()
    return F.calibrar_diseno(cfg)


@pytest.fixture(scope="module")
def cond(ref):
    return CP.calibrar_condensador(ref)


def test_calibracion_5kPa_en_diseno(ref, cond):
    pp = CP.resolver_con_mar(ref, cond, 1.0, dato("unidad", "agua_mar", "T_media_C") + K0)
    assert pp.p_cond == pytest.approx(dato("unidad", "diseno", "p_condensacion_kPa") * 1e3, rel=1e-6)


def test_calibracion_8K_a_105_en_el_peor_mar(ref, cond):
    dT = [CP.resolver_con_mar(ref, cond, 1.05, dato("unidad", "agua_mar", k) + K0).dT_mar
          for k in ("T_min_C", "T_media_C", "T_max_C")]
    assert max(dT) == pytest.approx(dato("unidad", "restricciones", "dT_agua_mar_max_K"), abs=1e-4)


def test_primera_ley_del_acople(ref, cond):
    pp = CP.resolver_con_mar(ref, cond, 0.7, 11.0 + K0)
    h_e = M.estado(pp.cond.diag.T_e, S=cond.S).h
    h_s = M.estado(pp.cond.diag.T_s, S=cond.S).h
    assert cond.m_cw * (h_s - h_e) == pytest.approx(pp.turbina.Q_cond, rel=1e-6)


def test_TTD_de_diseno_igual_a_T13(ref, cond):
    pp = CP.resolver_con_mar(ref, cond, 1.0, 13.5 + K0)
    assert pp.cond.diag.TTD == pytest.approx(11.75, rel=TOL)


def test_presion_sube_con_mar_y_con_carga(ref, cond):
    p = lambda m, T: CP.resolver_con_mar(ref, cond, m, T + K0).p_cond  # noqa: E731
    assert p(0.7, 11.0) < p(0.7, 13.5) < p(0.7, 16.5)
    assert p(0.4, 13.5) < p(0.7, 13.5) < p(1.05, 13.5)


def test_restriccion_que_se_activa_primero(ref, cond):
    frio = CP.carga_limite(ref, cond, 10.0 + K0)
    assert frio["flujo volumétrico de escape ≤ 115 %"] is not None
    assert 0.4 < frio["flujo volumétrico de escape ≤ 115 %"] < 0.8
    medio = CP.carga_limite(ref, cond, 13.5 + K0)
    assert medio["flujo volumétrico de escape ≤ 115 %"] is None
    assert medio["salto del agua de mar ≤ 8 K"] is None
