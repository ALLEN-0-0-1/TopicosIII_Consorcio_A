"""Pruebas de T2.4: análisis exergético componente a componente.

Qué se verifica y por qué:
- Contabilidad: Ex_F,tot = ΣEx_D + ΣEx_L + E_descarga (si falta una corriente, no cierra) y
  ε global = η_RT de T2.2.
- Segunda ley: ningún equipo destruye exergía negativa, en los dos repartos.
- Validación independiente (tolerancia 0,5 %):
  * ε de las resistencias = η_res · factor de Carnot medio de la sal, con ∫cp(1 - T0/T)dT / ∫cp dT
    integrado numéricamente a partir de cp(T) (no con delta_ex del módulo de la sal).
  * Destrucción del generador de vapor = T0·S_gen con las entropías de sal y agua (Gouy-Stodola).
  * Pérdida al mar = ṁ·cp·(ΔT - T0·ln(T_s/T_e)) con cp medio del agua de mar.
  * Destrucción de la turbina AP = T0·Σṁ·(s_sal - s_ent).
- La destrucción del generador de vapor la fija la forma de la curva del agua, no el pinch: con
  pinch de 10 K la destrucción es solo unos % mayor que con el mínimo posible.
"""
import math

import pytest

from ciclo import exergia_planta as EP
from ciclo import fuera_diseno as F
from propiedades import agua_mar, sal_solar
from propiedades import exergia as X

K0 = 273.15


@pytest.fixture(scope="module")
def base():
    return EP.base()


@pytest.fixture(scope="module")
def an(base):
    return EP.analizar(*base)


def _c(a, nombre):
    return next(c for c in a.componentes if c.nombre == nombre)


def test_balance_cierra_y_eficiencia_global_es_eta_RT(an):
    assert abs(an.cierre) < 1e-9
    assert an.E_desc / an.E_carga == pytest.approx(an.ciclo.eta_RT, rel=1e-12)


@pytest.mark.parametrize("reparto", ["precal_CAP3", "ninguno"])
def test_ninguna_destruccion_negativa(base, reparto):
    a = EP.analizar(*base, reparto=reparto)
    for c in a.componentes:
        assert c.D >= -1e-9 * a.E_carga, c.nombre
        if c.eps is not None:
            assert c.eps <= 1.0 + 1e-12, c.nombre
    assert abs(a.cierre) < 1e-9


def test_resistencias_factor_de_carnot_integrado(an):
    T0 = X.EstadoMuerto.desde_parametros().T0
    T1, T2, n = an.ciclo.T_fria, 565.0 + K0, 4000
    dT = (T2 - T1) / n
    num = den = 0.0
    for i in range(n):                      # regla del punto medio
        T = T1 + (i + 0.5) * dT
        num += sal_solar.cp(T) * (1.0 - T0 / T) * dT
        den += sal_solar.cp(T) * dT
    from parametros import dato
    eps_mano = dato("consorcio_a", "resistencia", "eficiencia") * num / den
    assert _c(an, "Resistencias").eps == pytest.approx(eps_mano, rel=0.005)


def test_generador_vapor_gouy_stodola(base, an):
    """Ex_D = T0·(ΔS_agua + ΔS_sal) con entropías de CoolProp y ∫cp/T de la sal."""
    ref, cond = base
    from almacenamiento import generador_vapor as GV
    from ciclo import condensador_planta as CP
    from ciclo import carga as CG
    from propiedades import agua
    T0 = X.EstadoMuerto.desde_parametros().T0
    pp = CP.resolver_con_mar(ref, cond, 1.0, 13.5 + K0, op=CG.operacion_reparto("precal_CAP3"))
    pt = pp.turbina
    gv = GV.perfil_de_punto(pt, ref.cfg, T_fria=an.ciclo.T_fria)
    e = pt.estados
    s_sh = agua.desde_pT(pt.p_caldera, ref.cfg.T_vivo).s
    dS_agua = pt.m_vivo * (s_sh - e["agua_alimentacion"].s) + pt.m_grupo["MP1"] * (e["rh"].s - e["crh"].s)
    n, T1, T2 = 4000, gv.T_fria, gv.T_caliente
    dT = (T2 - T1) / n
    ds_sal = sum(sal_solar.cp(T1 + (i + 0.5) * dT) / (T1 + (i + 0.5) * dT) * dT for i in range(n))
    D_mano = T0 * (dS_agua - gv.m_sal * ds_sal) * an.ciclo.t_desc
    D_mod = sum(c.D for c in an.componentes if c.grupo == "generador de vapor")
    assert D_mod == pytest.approx(D_mano, rel=0.005)
    t = EP.temperaturas_medias_GV(an)
    assert t["D_gouy"] == pytest.approx(D_mod, rel=1e-9)
    assert t["T_agua"] < t["T_sal"]


def test_perdida_al_mar(base, an):
    ref, cond = base
    from ciclo import condensador_planta as CP
    from ciclo import carga as CG
    pp = CP.resolver_con_mar(ref, cond, 1.0, 13.5 + K0, op=CG.operacion_reparto("precal_CAP3"))
    d = pp.cond.diag
    cp = agua_mar.cp_medio(d.T_e, d.T_s)
    L_mano = pp.cond.m_cw * cp * ((d.T_s - d.T_e) - d.T_e * math.log(d.T_s / d.T_e)) * an.ciclo.t_desc
    assert _c(an, "Condensador").L == pytest.approx(L_mano, rel=0.005)


def test_turbina_AP_entropia(base, an):
    ref, cond = base
    from ciclo import condensador_planta as CP
    from ciclo import carga as CG
    pt = CP.resolver_con_mar(ref, cond, 1.0, 13.5 + K0, op=CG.operacion_reparto("precal_CAP3")).turbina
    T0 = X.EstadoMuerto.desde_parametros().T0
    e, m = pt.estados, pt.m_grupo
    S_gen = m["AP1"] * (e["E1"].s - e["adm"].s) + m["AP2"] * (e["crh"].s - e["E1"].s)
    assert _c(an, "Turbina AP").D == pytest.approx(T0 * S_gen * an.ciclo.t_desc, rel=0.005)


def test_resistencias_es_el_mayor_destructor(an):
    dom = an.dominantes(3)
    assert dom[0].nombre == "Resistencias"
    assert 0.35 < an.y_D(dom[0]) < 0.45


def test_corrientes_no_cambian_el_punto(base):
    """Guardar las corrientes internas no puede cambiar el balance de T1.4."""
    ref, _ = base
    pt = F.resolver_fuera_diseno(ref, 0.8)
    assert abs(pt.error_balance) < 1e-6
    assert pt.corrientes["m_c"] == pytest.approx(1.0 - sum(pt.y[k] for k in ("E1", "E2", "E3", "E4")), rel=1e-9)
