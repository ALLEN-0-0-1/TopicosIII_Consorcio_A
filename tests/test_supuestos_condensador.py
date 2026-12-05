"""Coherencia entre la sección [condensador] de supuestos.toml y el modelo acoplado de T1.5.

Los valores de UA, caudal de mar y TTD están declarados solo para trazabilidad (el código los
calcula). Esta prueba evita que el .toml y el código se desincronicen sin que nadie lo note.
Tolerancia 0,5 % (la del proyecto); TTD con 0,05 K porque es una diferencia de temperaturas.
"""
import pytest

from ciclo import condensador_planta as CP
from ciclo import fuera_diseno as F
from parametros import supuesto, supuesto_texto
from parametros import dato
from propiedades import agua

K0 = 273.15


@pytest.fixture(scope="module")
def calibrado():
    cfg, _ = F.config_diseno()
    ref = F.calibrar_diseno(cfg)
    cond = CP.calibrar_condensador(ref)
    pp = CP.resolver_con_mar(ref, cond, 1.0, dato("unidad", "agua_mar", "T_media_C") + K0)
    return cond, pp


def test_criterio_declarado():
    assert supuesto_texto("condensador", "criterio_UA") == "A"


def test_UA_y_caudal_coinciden(calibrado):
    cond, _ = calibrado
    assert cond.UA == pytest.approx(supuesto("condensador", "UA_MW_K") * 1e6, rel=0.005)
    assert cond.m_cw == pytest.approx(supuesto("condensador", "caudal_mar_kg_s"), rel=0.005)


def test_TTD_y_Q_coinciden(calibrado):
    _, pp = calibrado
    T_mar = dato("unidad", "agua_mar", "T_media_C") + K0
    TTD = agua.T_sat(pp.p_cond) - T_mar - pp.dT_mar
    assert TTD == pytest.approx(supuesto("condensador", "TTD_K"), abs=0.05)
    assert pp.turbina.Q_cond == pytest.approx(supuesto("condensador", "Q_diseno_MW") * 1e6, rel=0.005)
