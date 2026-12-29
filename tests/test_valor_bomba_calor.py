"""Pruebas de la compresión por etapas, los recipientes a presión y el valor de la bomba de calor (T3.4)."""
import math

import pytest

from almacenamiento import bomba_calor as BC
from ciclo import exergia_planta as EP
from economia import costos as K
from integracion import colocacion as L
from integracion import optimo_dT as O
from integracion import valor_bomba_calor as V
from parametros import supuesto
from propiedades.agua import PropiedadError

K0 = 273.15
T1, T2, MAR = 184.4 + K0, 200 + K0, 13.5 + K0


def test_etapas_acercan_a_la_isoterma():
    """Más etapas: más COP, menos temperatura de descarga, y nunca sobre Lorenz."""
    c = [BC.cascada(T1, T2, MAR, n) for n in (1, 2, 4)]
    assert c[0].COP < c[1].COP < c[2].COP < c[2].COP_lorenz
    assert c[0].alta.T_desc > 900 > c[2].alta.T_desc
    assert c[2].alta.razon_p < 3.5
    with pytest.raises(ValueError):
        BC.cascada(T1, T2, MAR, 0)


def test_primera_ley_con_inyeccion():
    """El calor del condensador es el del evaporador más el trabajo, contado por kg que condensa."""
    c = BC.cascada(T1, T2, MAR, 4)
    from propiedades import agua
    p = c.alta.p_ev
    h1 = agua.desde_pT(p, agua.T_sat(p) + c.alta.SH).h
    h3, hs = agua.desde_px(c.alta.p_cond, 0.0).h, agua.desde_pT(c.alta.p_cond * 1.000001, c.T_sub).h
    q = c.alta.q_cond + h3 - hs                     # por kg condensado, con subenfriamiento
    m1 = (q - c.alta.w) / (h1 - hs)                 # kg que salen del evaporador por kg condensado
    assert 0.5 < m1 < 1.0                           # el resto es el agua inyectada
    assert c.COP_alta == pytest.approx(q / c.alta.w, rel=1e-9)


def test_recipientes():
    """Espesor de cilindro a mano, y la misma masa de acero por m³ al duplicar el volumen."""
    a = K.recipientes_presion(1000.0, 16.3e5)
    b = K.recipientes_presion(2000.0, 16.3e5)
    assert a.n == math.ceil(1000 / (math.pi * 4.3**2 / 4 * 20)) and b.n > a.n
    assert b.masa / 2000 == pytest.approx(a.masa / 1000, rel=0.03)
    t = 16.3e5 * 2.15 / (138e6 - 0.6 * 16.3e5) + 0.003
    L1 = 1000 / a.n / (math.pi * 4.3**2 / 4)
    assert a.masa / a.n == pytest.approx(math.pi * (4.3 + t) * (L1 + 0.8 * 4.3) * t * 7861, rel=1e-9)
    with pytest.raises(PropiedadError):
        K.recipientes_presion(-1.0, 1e5)


def test_trenes():
    """Con más trenes que carcasas necesarias, se paga al menos una por tren."""
    assert K.n_carcasas(1597.0) == 2 and K.n_carcasas(1597.0, 3) == 3
    assert K.costo_intercambiador(1597.0, 170e5, "CrMo", 3) > K.costo_intercambiador(1597.0, 170e5, "CrMo")
    assert K.costo_intercambiador(6000.0, 170e5, "CrMo", 3) == pytest.approx(K.costo_intercambiador(6000.0, 170e5, "CrMo"))


def test_area_intercambiador():
    U = supuesto("rediseno", "U_liquido_liquido_W_m2K")
    assert V.area_intercambiador([(450.0, 465.0, 2e7)], (455.0, 470.0)) == pytest.approx(2e7 / U / 5.0)


@pytest.fixture(scope="module")
def cap3():
    ref, cond = EP.base()
    return L.evaluar(ref, cond, ("E3",)), L.evaluar(ref, cond, ())


def test_la_bomba_de_calor_aporta_pero_no_se_paga(cap3):
    """Aporta potencia y eficiencia, pero no paga ni la cota inferior de sus equipos."""
    c, base = cap3
    v = V.evaluar(c, base)
    assert c.P > base.P and c.rt.eta_RT > base.rt.eta_RT and v.valor > 0
    assert v.inversion > 3 * v.inversion_maxima and v.neto < 0
    # Tampoco con la máquina al costo más bajo publicado y los 300 ciclos del enunciado a la vez.
    assert V.evaluar(c, base, O.Economia.base(horas=2400.0), 200.0).neto < 0
    with pytest.raises(ValueError):
        V.evaluar(base, base)


def test_ciclos_de_equilibrio(cap3):
    """En el equilibrio el resultado neto es cero, y en el CAP3 eso pide más ciclos de los que caben."""
    c, base = cap3
    n = V.ciclos_equilibrio(c, base)
    assert V.evaluar(c, base, O.Economia.base(horas=8 * n)).neto == pytest.approx(0.0, abs=1.0)
    assert V.ciclos_equilibrio(c, base, eur_kW=200.0) < n
    maximo = V.ciclos_maximos(c.rt_adm)
    assert maximo == pytest.approx(8760 / (c.rt_adm.E_carga / 150e6 / 3600 + 8)) and 62.7 < maximo < n
