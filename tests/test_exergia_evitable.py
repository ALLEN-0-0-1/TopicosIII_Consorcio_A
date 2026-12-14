"""Pruebas de T2.5: destrucción evitable e inevitable (resistencias, GV, turbina BP).

- 0 ≤ Ex_D^UN ≤ Ex_D en los tres (lo inevitable no puede superar lo real).
- Resistencias: lo evitable es exactamente la pérdida de calor, (1 - η_res)·E_res (a mano).
- GV: lo inevitable coincide con T0·S_gen recalculado a mano con el tanque frío inevitable.
- Turbina BP: si la η inevitable fuera la real, la reconstrucción aislada de la BP debe dar la misma
  razón Ex_D/Ex_P que el análisis de T2.4 (valida el recálculo de la expansión).
"""
from unittest import mock

import pytest

from ciclo import carga as CG
from ciclo import condensador_planta as CP
from ciclo import exergia_evitable as EV
from ciclo import exergia_planta as EP
from parametros import dato, supuesto
from propiedades import agua, sal_solar
from propiedades import exergia as X

K0 = 273.15


@pytest.fixture(scope="module")
def caso():
    ref, cond = EP.base()
    a = EP.analizar(ref, cond)
    return ref, cond, a, {d.nombre: d for d in EV.dividir(ref, cond, a)}


def test_cotas(caso):
    for d in caso[3].values():
        assert 0.0 <= d.D_UN <= d.D, d.nombre


def test_resistencias_evitable_es_la_perdida(caso):
    a = caso[2]
    eta = dato("consorcio_a", "resistencia", "eficiencia")
    assert caso[3]["Resistencias"].D_AV == pytest.approx((1 - eta) * a.ciclo.E_res, rel=0.005)


def test_GV_inevitable_por_entropia(caso):
    ref, cond, a, div = caso
    T0 = X.EstadoMuerto.desde_parametros().T0
    pt = CP.resolver_con_mar(ref, cond, 1.0, 13.5 + K0, op=CG.operacion_reparto("precal_CAP3")).turbina
    T_f = EV.T_fria_UN(pt, ref.cfg, supuesto("exergia_evitable", "dT_min_GV_UN_K"))
    e = pt.estados
    s_sh = agua.desde_pT(pt.p_caldera, ref.cfg.T_vivo).s
    h_sh = agua.desde_pT(pt.p_caldera, ref.cfg.T_vivo).h
    Q = pt.m_vivo * (h_sh - e["agua_alimentacion"].h) + pt.m_grupo["MP1"] * (e["rh"].h - e["crh"].h)
    dS_w = pt.m_vivo * (s_sh - e["agua_alimentacion"].s) + pt.m_grupo["MP1"] * (e["rh"].s - e["crh"].s)
    T_h, n = 565.0 + K0, 4000
    dT = (T_h - T_f) / n
    cp_int = sum(sal_solar.cp(T_f + (i + 0.5) * dT) * dT for i in range(n))
    s_int = sum(sal_solar.cp(T_f + (i + 0.5) * dT) / (T_f + (i + 0.5) * dT) * dT for i in range(n))
    m_sal = Q / cp_int
    D_mano = T0 * (dS_w - m_sal * s_int) * a.ciclo.t_desc
    assert div["Generador de vapor"].D_UN == pytest.approx(D_mano, rel=0.005)


def test_turbina_BP_reconstruccion(caso):
    ref, cond, a, div = caso
    real = supuesto

    def falso(sec, clave):
        if (sec, clave) == ("exergia_evitable", "eta_seco_turbina_UN"):
            return ref.par.eta_seco_BP
        return real(sec, clave)

    with mock.patch.object(EV, "supuesto", falso):
        d = {x.nombre: x for x in EV.dividir(ref, cond, a)}["Turbina BP"]
    assert d.razon_UN == pytest.approx(d.D / d.P, rel=0.005)
    assert div["Turbina BP"].razon_UN < d.razon_UN
