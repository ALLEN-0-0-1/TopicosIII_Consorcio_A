"""Pruebas del pinch exergético y de la comparación antes/después (T3.5 y T3.7).

- La exergía de una corriente contra la solución analítica y contra Gouy-Stodola.
- Con las mismas corrientes, la destrucción no depende de los cruces: solo del calor que cruza el pliegue.
- La red diseñada, evaluada equipo por equipo, cumple el objetivo del enunciado (5 %).
"""
import math

import numpy as np
import pytest

from ciclo import exergia_planta as EP
from integracion import pinch_exergetico as X
from integracion import rediseno as D
from integracion.pinch import Corriente, compuesta, tabla_problema
from propiedades.agua import PropiedadError

K0 = 273.15
T0 = 286.65
BETAS = {"E1": 0.344, "E2": 0.344, "E3": 0.268, "E4": 0.228}


def test_exergia_de_una_corriente():
    c = Corriente.lineal("c", 500.0, 400.0, 2.0)
    assert X.exergia_calor(c, T0) == pytest.approx(2.0 * (100.0 - T0 * math.log(500 / 400)), rel=1e-12)
    fase = Corriente("v", ((400.0, 10.0), (400.0, 0.0)))
    assert X.exergia_calor(fase, T0) == pytest.approx(10.0 * (1 - T0 / 400.0))
    with pytest.raises(PropiedadError):
        X.factor_carnot(0.0, T0)


def test_destruccion_es_gouy_stodola_y_area():
    cs = [Corriente.lineal("c", 500.0, 400.0, 2.0), Corriente.lineal("f", 350.0, 450.0, 2.0)]
    S_gen = 2.0 * (math.log(450 / 350) - math.log(500 / 400))
    D_ = X.destruccion(cs, T0)
    assert D_ == pytest.approx(T0 * S_gen, rel=1e-12)
    # El área entre las compuestas dibujadas es el mismo número.
    x = np.linspace(0, 200.0, 20001)
    H, T = zip(*compuesta(cs, True))
    h, t = zip(*compuesta(cs, False))
    dif = (1 - T0 / np.interp(x, H, T)) - (1 - T0 / np.interp(x, h, t))
    assert float(np.sum(0.5 * (dif[1:] + dif[:-1]) * np.diff(x))) == pytest.approx(D_, rel=1e-6)
    with pytest.raises(PropiedadError):
        X.destruccion([cs[0], Corriente.lineal("f", 350.0, 450.0, 1.0)], T0)


def test_calor_a_traves_del_pliegue_destruye_mas():
    """Usar Q de servicio de más cuesta Q·(ηc caliente - ηc frío), sin importar los cruces."""
    cs = [Corriente.lineal("c", 420.0, 320.0, 1.0), Corriente.lineal("f", 350.0, 450.0, 1.0)]
    r = tabla_problema(cs)
    D_ = [X.destruccion(cs + [X.servicio("sc", 600.0, 599.0, r.QH_min + q), X.servicio("sf", 290.0, 291.0, r.QC_min + q)], T0)
          for q in (0.0, 5.0)]
    n = lambda a, b: 1 - T0 * math.log(a / b) / (a - b)  # noqa: E731
    assert D_[1] - D_[0] == pytest.approx(5.0 * (n(600.0, 599.0) - n(291.0, 290.0)), rel=1e-9)


@pytest.fixture(scope="module")
def plantas():
    ref, cond = EP.base()
    return (D.evaluar(ref, cond, "antes", "serie", None, BETAS, False),
            D.evaluar(ref, cond, "sin", "dividido", 300 + K0, BETAS, False, reparto="ninguno"),
            D.evaluar(ref, cond, "despues", "dividido", 300 + K0, BETAS, True, reparto="ninguno"))


def test_analisis_exergetico_cierra_con_el_dividido(plantas):
    for p in plantas:
        assert abs(p.an.cierre) < 1e-9
    # La parte de caída de presión del generador no depende del arreglo: es la misma agua, salvo el
    # poco vapor que la bomba de calor le ahorra a las extracciones y que pasa por el recalentador.
    assert plantas[0].diseno.presion == pytest.approx(plantas[2].diseno.presion, rel=1e-2)


def test_red_cumple_el_objetivo(plantas):
    """El enunciado pide 5 %. La red no puede bajar del objetivo, y sin recuperar la purga no cumple."""
    _, sin, des = plantas
    assert 0.0 < des.exceso < 0.05 < sin.exceso


def test_balance_de_servicios(plantas):
    """Lo que se deja de pedir a la sal se deja de botar al mar, y nadie baja del mínimo."""
    a, s, d = plantas
    assert s.QH - d.QH == pytest.approx(s.QC - d.QC, rel=1e-9)
    # Al retirar la bomba de calor deja de llegar al mar su calor, menos lo que ganaba la turbina.
    assert a.QH > d.QH and a.QC - d.QC > 10e6
    assert d.QH > d.objetivo.QH and d.QC > d.objetivo.pinch.QC_min


def test_antes_y_despues(plantas):
    a, _, d = plantas
    # Sin la bomba de calor la turbina extrae más vapor: baja la potencia y también el salto del mar.
    assert d.costo < a.costo and 0 < a.P - d.P < 6e6 and abs(d.eta - a.eta) < 2e-3
    assert d.masa_sal < a.masa_sal and d.area_gv > a.area_gv
    assert d.dT_mar < a.dT_mar < 8.0
    assert d.W_circulacion == pytest.approx(a.W_circulacion, rel=1e-3) and 0.1e6 < d.W_circulacion < 1.5e6
    assert d.diseno.termica < a.diseno.termica
    # Primera ley del cambio de eficiencia: la destrucción total baja lo mismo que E_carga - E_desc.
    assert d.irreversibilidad < a.irreversibilidad


def test_recuperacion_imposible(plantas):
    p = plantas[2]
    cs = p.objetivo.pinch.corrientes
    with pytest.raises(PropiedadError):
        X.destruccion_auxiliares(cs, 1e9, p.gv, (286.65, 294.0), T0)
