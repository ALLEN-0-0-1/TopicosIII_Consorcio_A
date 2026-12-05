"""Pruebas de las curvas de carga (T1.6).

- Al 100 % con mar a 13,5 °C la curva pasa por el punto garantizado: 9600 kJ/kWh y 329 MW netos.
- Consumos: con la parte fija en 0 la regla es el 6 % de la bruta de T1.2 escalado con el caudal;
  con 1 son 21 MW constantes (extremos de la sensibilidad declarada).
- Física: el heat rate sube al bajar la carga y el modo deslizante es mejor que el estrangulamiento
  a carga parcial; sobre el 100 % ambos coinciden (válvulas abiertas).
"""
import pytest

from ciclo import condensador_planta as CP
from ciclo import curvas_carga as CC
from ciclo import fuera_diseno as F
from parametros import dato

K0 = 273.15


@pytest.fixture(scope="module")
def base():
    cfg, _ = F.config_diseno()
    ref = F.calibrar_diseno(cfg)
    return ref, CP.calibrar_condensador(ref)


def test_pasa_por_el_garantizado(base):
    ref, cond = base
    f = CC.punto(ref, cond, 1.0, 13.5 + K0, "deslizante")
    assert f.HR_neto_kJ_kWh == pytest.approx(dato("unidad", "diseno", "heat_rate_neto_kJ_kWh"), rel=1e-6)
    assert f.P_neta_MW == pytest.approx(350.0 * (1 - 0.06), rel=1e-6)


def test_consumos_extremos(base):
    ref, _ = base
    cfg = ref.cfg
    assert CC.consumos(cfg, 0.4, frac_fija=1.0) == pytest.approx(0.06 * 350e6)
    assert CC.consumos(cfg, 0.4, frac_fija=0.0) == pytest.approx(0.06 * 350e6 * 0.4)


def test_tendencias(base):
    ref, cond = base
    T = 13.5 + K0
    d = [CC.punto(ref, cond, m, T, "deslizante").HR_neto_kJ_kWh for m in (0.4, 0.7, 1.0)]
    e = [CC.punto(ref, cond, m, T, "estrangulamiento").HR_neto_kJ_kWh for m in (0.4, 0.7)]
    assert d[0] > d[1] > d[2]
    assert e[0] > d[0] and e[1] > d[1]
    a = CC.punto(ref, cond, 1.05, T, "deslizante")
    b = CC.punto(ref, cond, 1.05, T, "estrangulamiento")
    assert a.HR_neto_kJ_kWh == pytest.approx(b.HR_neto_kJ_kWh, rel=1e-9)
