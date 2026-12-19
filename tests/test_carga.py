"""Pruebas de T2.2: bomba de calor en cascada, tanques y eficiencia de ida y vuelta.

Qué se verifica y por qué:
- Cotas: el COP real queda entre 1 y las cotas de Carnot y Lorenz; Lorenz > Carnot cuando hay
  deslizamiento (el sumidero se calienta 90 K: aprovecharlo es lo que mide Lorenz).
- Lorenz contra cálculo a mano con la fórmula de la ec. (3) del enunciado.
- La Tabla 2 se respeta: sumidero sobre 200 °C es un error.
- Tanques: volumen = masa/densidad y ningún tanque supera el diámetro máximo declarado.
- η_RT: la contabilidad suma; η_RT queda bajo 0,99·η_ciclo_neto y bajo el factor de Carnot de la sal
  (segunda ley); la bomba de calor mueve η_RT en menos de 1 punto (hallazgo de T2.2).
"""
import math

import pytest

from almacenamiento import bomba_calor as BC
from ciclo import carga as C
from ciclo import condensador_planta as CP
from ciclo import fuera_diseno as F
from parametros import supuesto
from propiedades import sal_solar
from propiedades.agua import PropiedadError

K0 = 273.15


@pytest.fixture(scope="module")
def base():
    cfg, _ = F.config_diseno()
    ref = F.calibrar_diseno(cfg)
    return ref, CP.calibrar_condensador(ref)


@pytest.fixture(scope="module")
def ciclos(base):
    ref, cond = base
    return {r: C.evaluar(ref, cond, r) for r in C.REPARTOS}


def test_cotas_COP():
    c = BC.cascada(110 + K0, 200 + K0)
    assert 1.0 < c.COP < c.COP_carnot < c.COP_lorenz
    assert 0.4 < c.fraccion_lorenz < 0.7   # bombas reales: 40-70 % de Lorenz (Arpagaus et al. 2018)


def test_lorenz_a_mano():
    c = BC.cascada(110 + K0, 200 + K0, 13.5 + K0)
    Tf1, Tf2 = 13.5 + K0 - supuesto("bomba_calor", "dT_mar_K"), 13.5 + K0
    Ts1, Ts2 = 110 + K0, 200 + K0
    Tfue = (Tf2 - Tf1) / math.log(Tf2 / Tf1)
    Tsum = (Ts2 - Ts1) / math.log(Ts2 / Ts1)
    assert c.COP_lorenz == pytest.approx(Tsum / (Tsum - Tfue), rel=1e-9)


def test_sumidero_sobre_200_falla():
    with pytest.raises(PropiedadError):
        BC.cascada(150 + K0, 210 + K0)


def test_tanques_volumen_y_diametro(ciclos):
    t = ciclos["ninguno"].tanques
    assert t.volumen_cal == pytest.approx(t.masa / sal_solar.densidad(565 + K0), rel=1e-12)
    assert t.D <= supuesto("almacen_sal", "D_max_tanque_m") + 1e-9


def test_contabilidad_y_segunda_ley(ciclos):
    for c in ciclos.values():
        assert c.E_carga == pytest.approx(c.E_res + c.E_bomba_sal_carga + c.E_bc + c.E_bomba_mar)
        assert 0.35 < c.eta_RT < 0.45
    c0 = ciclos["ninguno"]
    # Segunda ley (todo resistivo): el ciclo no puede convertir el calor de la sal mejor que Carnot a su T̄
    assert c0.eta_RT < 0.99 * C.factor_carnot(c0.T_media_sal)
    eta_ciclo = c0.P_neta / c0.Q_sal
    assert c0.eta_RT < 0.99 * eta_ciclo


def test_bomba_de_calor_mueve_poco_eta_RT(ciclos):
    etas = [c.eta_RT for c in ciclos.values()]
    assert max(etas) - min(etas) < 0.01
    assert ciclos["precal_CAP3"].eta_RT > ciclos["ninguno"].eta_RT   # el único lugar donde gana


def test_horas_de_carga_superan_un_dia(ciclos):
    """Hallazgo de T2.2: 8 h de descarga a ~300 MW piden > 24 h de carga a 150 MWe."""
    for c in ciclos.values():
        assert c.horas_carga() > 24.0
