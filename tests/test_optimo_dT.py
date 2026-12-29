"""Pruebas del ΔT mínimo óptimo y de las correlaciones de costo (T3.2).

- Costos: contraste con valores conocidos y con la edición anterior de la misma correlación.
- Área: solución analítica de un intercambiador a contracorriente.
- Generador dividido: conserva la energía y no supera a la red ideal de las curvas compuestas.
- Óptimo: ningún punto vecino es más barato y la posición se mueve hacia donde dice la física.
"""
import math

import numpy as np
import pytest

from almacenamiento import generador_vapor as GV
from ciclo import carga as CG
from ciclo import condensador_planta as CP
from ciclo import exergia_planta as EP
from economia import costos as K
from integracion import corrientes as C
from integracion import optimo_dT as O
from propiedades.agua import PropiedadError

K0 = 273.15


def _punto(m, T_C):
    ref, cond = EP.base()
    return CP.resolver_con_mar(ref, cond, m, T_C + K0, op=CG.operacion_reparto("precal_CAP3")).turbina, ref.cfg


@pytest.fixture(scope="module")
def nominal():
    return _punto(1.0, 13.5)


@pytest.fixture(scope="module")
def barridos(nominal):
    pt, cfg = nominal
    return {a: O.barrido(pt, cfg, a, T_max_C=325.0, paso=2.0) for a in GV.ARREGLOS}


# --- Costos -------------------------------------------------------------------
def test_factor_recuperacion_capital():
    assert K.factor_recuperacion_capital(0.10, 25) == pytest.approx(0.11017, rel=1e-4)   # tabla financiera
    assert K.factor_recuperacion_capital(0.0, 20) == pytest.approx(0.05)
    with pytest.raises(ValueError):
        K.factor_recuperacion_capital(0.1, 0)


def test_correlacion_seider_entre_ediciones():
    """La edición previa publica a = 11,147 con índice 394; con 500 debe dar el mismo costo real."""
    from parametros import supuesto
    a = supuesto("costo_intercambiador", "a")
    assert math.exp(a - 11.147) == pytest.approx(500.0 / 394.0, rel=0.005)


def test_costo_intercambiador():
    A = 1000.0
    # Acero más caro o más presión: más costo. Economía de escala: dos medios cuestan más que uno.
    assert K.costo_intercambiador(A, 17e6, "inox") > K.costo_intercambiador(A, 17e6, "CrMo")
    assert K.costo_intercambiador(A, 17e6, "inox") > K.costo_intercambiador(A, 3e6, "inox")
    assert 2 * K.costo_intercambiador(A / 2, 3e6, "inox") > K.costo_intercambiador(A, 3e6, "inox")
    # Sobre el tamaño máximo el costo por m² es constante (carcasas en paralelo) y no hay salto.
    assert K.costo_intercambiador(4000, 3e6, "inox") == pytest.approx(2 * K.costo_intercambiador(2000, 3e6, "inox"))
    assert K.costo_intercambiador(1114.7, 3e6, "inox") == pytest.approx(K.costo_intercambiador(1114.9, 3e6, "inox"), rel=1e-3)
    assert K.n_carcasas(1114.8) == 1 and K.n_carcasas(1115.0) == 2
    assert K.factor_presion(101325.0) == 1.0
    for A_mala in (0.0, 5.0):
        with pytest.raises(PropiedadError):
            K.costo_intercambiador(A_mala, 3e6, "inox")


# --- Área ---------------------------------------------------------------------
def test_area_seccion_contra_analitica():
    """Dos rectas a contracorriente: integrar por tramos da Q/(U·ΔT_ln) exacto."""
    Q, U = 10e6, 1000.0
    perfil = [(Q * x, 400 + 100 * x, 440 + 120 * x) for x in np.linspace(0, 1, 11)]
    s = GV.Seccion("x", Q, 400, 500, 560, 440, 40, perfil)
    assert O.area_seccion(s, U) == pytest.approx(Q / (U * 20 / math.log(60 / 40)), rel=1e-9)
    with pytest.raises(PropiedadError):
        O.area_seccion(GV.Seccion("x", Q, 400, 500, 480, 440, -20, [(0, 400, 440), (Q, 500, 480)]), U)


def test_coeficiente_recalentador():
    """Menor que el del sobrecalentador (vapor menos denso) y menor que su propia película."""
    U = O.coeficientes()
    assert U["recalentador"] < U["sobrecalentador"] and U["recalentador"] < 992.0


# --- Generador con recalentador dividido --------------------------------------
@pytest.mark.parametrize("m,T_C", [(1.0, 13.5), (0.85, 17.5)])
def test_dividido_conserva_energia_y_abre_el_pinch(m, T_C):
    pt, cfg = _punto(m, T_C)
    s, d = (GV.perfil_de_punto(pt, cfg, T_fria=305.0 + K0, arreglo=a) for a in GV.ARREGLOS)
    assert d.Q_total == pytest.approx(s.Q_total, rel=1e-9) and d.m_sal == pytest.approx(s.m_sal, rel=1e-9)
    assert d.secciones["recalentador_frio"].Q + d.secciones["recalentador_caliente"].Q == \
        pytest.approx(s.secciones["recalentador"].Q, rel=1e-9)
    # La sal entra y sale de cada bloque a la temperatura del bloque vecino.
    assert d.secciones["sobrecalentador"].T_sal_ent == pytest.approx(d.T_caliente, abs=1e-4)
    assert d.secciones["recalentador_caliente"].T_sal_ent == pytest.approx(d.T_caliente, abs=1e-4)
    assert d.secciones["evaporador"].T_sal_ent == pytest.approx(d.T_sal_mezcla, abs=1e-4)
    # Más holgura que en serie, pero nunca más que la red ideal de las MISMAS corrientes (el generador
    # toma el recalentado a presión constante; corrientes.descarga incluye su caída de presión).
    ideal, _ = C.acercamiento_sal(O.corrientes_gv(d), d)
    assert s.dT_minimo + 3.0 < d.dT_minimo <= ideal + 1e-3


def test_arreglo_desconocido(nominal):
    pt, cfg = nominal
    with pytest.raises(ValueError):
        GV.perfil_de_punto(pt, cfg, arreglo="otro")


def test_area_contra_compuestas(barridos):
    """El dividido casi reproduce las compuestas balanceadas; el serie a ΔT chico se aleja."""
    d, s = barridos["dividido"][0], barridos["serie"][0]
    assert d.area_objetivo == pytest.approx(s.area_objetivo, rel=0.005)   # mismas corrientes, misma sal
    assert sum(d.areas.values()) == pytest.approx(d.area_objetivo, rel=0.02)
    assert sum(s.areas.values()) > 1.05 * s.area_objetivo


# --- Óptimo -------------------------------------------------------------------
def test_optimo_es_minimo(nominal, barridos):
    pt, cfg = nominal
    s, d = (O.optimo(pt, cfg, barridos[a]) for a in GV.ARREGLOS)
    assert not s.en_piso and s.pendiente < 0
    T, f = s.resultado.T_fria, s.resultado.total
    assert all(O.evaluar(pt, cfg, T + h, "serie").total >= f for h in (-0.8, 0.8))
    # Dividido: cada kelvin sobre 300 °C encarece, por eso queda en el piso.
    assert d.en_piso and d.pendiente > 0 and d.resultado.T_fria == pytest.approx(300 + K0)
    assert d.resultado.total < s.resultado.total


def test_optimo_responde_a_los_precios(nominal, barridos):
    pt, cfg = nominal
    T = lambda **k: O.optimo(pt, cfg, barridos["serie"], O.Economia.base(**k)).resultado.dT_min  # noqa: E731
    base = T()
    assert T(f_almacen=1.3) < base < T(f_intercambiador=1.3)   # sal cara: acercar; área cara: separar
    assert T(f_U=0.7) > base
    assert T(tasa=0.06) == pytest.approx(base, abs=0.3)         # capital contra capital


def test_valor_del_calor(nominal, barridos):
    """El precio del servicio caliente contra la derivada numérica del costo del almacén."""
    gv = barridos["dividido"][0].gv
    alm, ele = O.valor_calor(gv)
    r = O.costear(barridos["dividido"][0])
    assert alm * gv.Q_total == pytest.approx(r.CRF * r.inv_almacen, rel=1e-9)
    assert alm > ele > 0
