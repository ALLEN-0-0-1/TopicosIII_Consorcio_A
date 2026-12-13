"""Pruebas de T2.1: tren con extracciones desconectables, generador de vapor sal-agua y alternativas.

Qué se verifica y por qué:
- Sin desconectar nada, el tren generalizado reproduce EXACTAMENTE el de T1.4 (no se rompió el Hito 1).
- Primera ley: con extracciones cerradas y fuente externa, el balance global (calor de la sal +
  calor del almacén bajo + bombas = trabajo + calor al condensador) cierra.
- Generador de vapor: el caudal de sal cierra el balance sal-agua, y la T de la sal en el pinch se
  contrasta con un cálculo independiente a mano (cp medio), con la tolerancia declarada de 0,5 %.
- Física de las palancas: bajar el caudal, bajar T de vapor vivo, cerrar E1 o subir el tanque frío
  abren el pinch (cada una en el sentido que predice T_pinch ≈ T_fría + ΔT_sal·Q_eco/Q_total).
- Alternativas: todas las que dicen cerrar el pinch lo cierran, y ninguna pasa la humedad de 12 %.
"""
import time

import pytest

from almacenamiento import generador_vapor as GV
from ciclo import condensador_planta as CP
from ciclo import fuera_diseno as F
from ciclo import tension_central as TC
from parametros import dato
from propiedades import agua, sal_solar
from propiedades.agua import PropiedadError

K0 = 273.15
TOL = 0.005   # tolerancia declarada del proyecto para contrastes independientes


@pytest.fixture(scope="module")
def base():
    cfg, _ = F.config_diseno()
    ref = F.calibrar_diseno(cfg)
    return ref, CP.calibrar_condensador(ref)


@pytest.fixture(scope="module")
def descarga(base):
    ref, cond = base
    m0 = TC.supuesto("descarga", "caudal_admision_frac")
    return CP.resolver_con_mar(ref, cond, m0, 13.5 + K0, op=TC.operacion())


# --- Tren generalizado ---------------------------------------------------------------------------
def test_operacion_vacia_reproduce_T14(base):
    ref, _ = base
    a = F.resolver_fuera_diseno(ref, 0.8)
    b = F.resolver_fuera_diseno(ref, 0.8, op=F.OperacionTren())
    assert b.P_bruta == pytest.approx(a.P_bruta, rel=1e-12)
    assert b.Q_externo == 0.0
    for k in a.y:
        assert b.y[k] == pytest.approx(a.y[k], rel=1e-12)


@pytest.mark.parametrize("extra", [frozenset(), frozenset({"E1"}), frozenset({"E1", "E2"})])
def test_balance_global_con_extracciones_cerradas(base, extra):
    ref, _ = base
    pt = F.resolver_fuera_diseno(ref, 0.85, op=TC.operacion(extra))
    assert abs(pt.error_balance) < 1e-8
    for k in TC.apagadas_almacen() | extra:
        assert pt.y[k] == 0.0
    assert pt.Q_externo > 0


def test_cerrar_E1_enfria_el_agua_de_alimentacion_y_sube_la_potencia(base):
    ref, _ = base
    a = F.resolver_fuera_diseno(ref, 0.85, op=TC.operacion())
    b = F.resolver_fuera_diseno(ref, 0.85, op=TC.operacion(frozenset({"E1"})))
    assert b.T_agua_alim < a.T_agua_alim - 5.0
    assert b.P_bruta > a.P_bruta          # el vapor de E1 sigue expandiéndose en la turbina
    assert b.P_bruta / b.Q_vapor < a.P_bruta / a.Q_vapor   # pero el ciclo rinde menos (Carnot)


def test_extraccion_desconocida_falla():
    with pytest.raises(ValueError):
        F.OperacionTren(frozenset({"E9"}))


def test_precalentamiento_sobre_CAP3_falla_con_mensaje(base):
    ref, _ = base
    with pytest.raises(PropiedadError):
        F.resolver_fuera_diseno(ref, 0.6, op=TC.operacion())   # a 60 % el CAP3 sale bajo 195 °C


# --- Generador de vapor --------------------------------------------------------------------------
def test_balance_sal_agua(descarga, base):
    ref, _ = base
    t = descarga.turbina
    g = GV.perfil_de_punto(t, ref.cfg)
    assert g.Q_total == pytest.approx(t.Q_vapor, rel=1e-9)
    assert g.m_sal * sal_solar.delta_h(g.T_fria, g.T_caliente) == pytest.approx(g.Q_total, rel=1e-12)


def test_T_pinch_contra_calculo_a_mano(descarga, base):
    """Contraste independiente: cp medio de la sal entre 300 y 565 °C y recta T-Q."""
    ref, _ = base
    t = descarga.turbina
    g = GV.perfil_de_punto(t, ref.cfg)
    T_c, T_h = g.T_fria, g.T_caliente
    p_domo = t.p_caldera * (1 + TC.supuesto("generador_vapor_sal", "dp_sobrecalentador_frac"))
    Q_eco = t.m_vivo * (agua.desde_px(p_domo, 0.0).h - t.estados["agua_alimentacion"].h)
    T_pin_mano = T_c + (T_h - T_c) * Q_eco / t.Q_vapor   # cp constante: recta
    assert g.T_sal_pinch == pytest.approx(T_pin_mano, rel=TOL)


def test_T_fria_requerida_cierra_el_pinch(descarga, base):
    ref, _ = base
    t = descarga.turbina
    Tc = GV.T_fria_requerida(t, ref.cfg)
    assert GV.perfil_de_punto(t, ref.cfg, T_fria=Tc).dT_minimo == pytest.approx(GV.dT_min(), abs=0.01)
    assert Tc > GV.T_sal_fria()   # en el punto de diseño de descarga el pinch no cierra con 300 °C


def test_palancas_abren_el_pinch(base):
    ref, cond = base
    m0 = TC.supuesto("descarga", "caudal_admision_frac")
    T0 = ref.cfg.T_vivo
    p_ref = TC._pinch(ref, cond, m0, T0, T0)
    assert TC._pinch(ref, cond, m0 - 0.03, T0, T0) > p_ref                    # menos caudal = menos presión
    assert TC._pinch(ref, cond, m0, T0 - 20, T0) > p_ref                      # menos sobrecalentamiento
    assert TC._pinch(ref, cond, m0, T0, T0, frozenset({"E1"})) > p_ref        # agua más fría
    assert TC._pinch(ref, cond, m0, T0, T0, T_fria=310 + K0) > p_ref       # tanque frío más alto


# --- Alternativas --------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def evals(base):
    ref, cond = base
    return TC.evaluar_todas(ref, cond)


def test_al_menos_tres_alternativas_y_cierran_el_pinch(evals):
    assert len(evals) >= 4   # R (referencia) + al menos 3 respuestas (enunciado 2.1)
    for e in evals:
        mg = e.margenes()
        if e.alt.clave == "R":
            assert mg["pinch"] < 0
        else:
            assert mg["pinch"] > -0.01
        assert mg["humedad"] > 0
        assert mg["admision"] > 0
        assert mg["dT_mar"] > -1e-3


def test_un_punto_es_rapido(base):
    """C8: un punto de operación arbitrario en mucho menos de un minuto."""
    ref, cond = base
    t0 = time.time()
    TC.evaluar(ref, cond, TC.Alternativa("", "", "", 0.86, 520 + K0, 530 + K0), todos_los_mares=True)
    assert time.time() - t0 < 20.0


def test_humedad_la_controla_el_recalentado(evals):
    """Hallazgo de T2.1: con el recalentado a 538 °C la humedad queda lejos del 12 % aunque baje el
    vapor vivo (TV); solo al bajar también el recalentado (TT) se acerca al límite."""
    lim = dato("unidad", "restricciones", "humedad_escape_max")
    con_rh_538 = [e for e in evals if abs(e.alt.T_rh - 538 - K0) < 1e-6]
    assert max(e.t.humedad_escape for e in con_rh_538) < lim - 0.02
    tt = next(e for e in evals if e.alt.clave == "TT")
    assert tt.t.humedad_escape > max(e.t.humedad_escape for e in con_rh_538)
