"""Pruebas de la colocación de la bomba de calor, el principio más/menos y el pliegue (T3.4 y T3.6).

- La colocación en el CAP3 reproduce la configuración del Hito 2 por un camino de código distinto.
- El almacén bajo nunca se acerca al agua menos que lo declarado.
- La red de recuperación cierra su balance y no supera el objetivo del pinch.
- Las tres reglas del pliegue, sobre un problema sintético con solución a mano.
"""
import pytest

from almacenamiento import generador_vapor as GV
from ciclo import carga as CG
from ciclo import exergia_planta as EP
from integracion import colocacion as L
from integracion import corrientes as C
from integracion import modificaciones as M
from integracion.pinch import Corriente, tabla_problema
from parametros import supuesto
from propiedades.agua import PropiedadError

K0 = 273.15
T_MAR = 13.5 + K0


@pytest.fixture(scope="module")
def base():
    return EP.base()


@pytest.fixture(scope="module")
def cap3(base):
    return L.resolver(*base, ("E3",), 1.0, T_MAR)


def _ciclo(base, c):
    return CG.evaluar(*base, c.nombre, m_frac=c.m_frac, T_mar=c.T_mar, op=c.op, T_bajo=c.T_bajo, **L.diseno_gv())


def test_cap3_reproduce_el_hito2(base, cap3):
    """Precalentar por temperatura (T2.2) o entregar calor en el CAP3 (T3.4) es la misma planta."""
    h2 = CG.evaluar(*base, "precal_CAP3", m_frac=1.0, T_mar=T_MAR, **L.diseno_gv())
    n = _ciclo(base, cap3)
    assert cap3.Q_total == pytest.approx(h2.Q_bajo, rel=2e-3)
    assert n.eta_RT == pytest.approx(h2.eta_RT, rel=5e-4)
    assert n.E_desc == pytest.approx(h2.E_desc, rel=5e-4)


def test_ciclo_exige_operacion_y_almacen(base, cap3):
    with pytest.raises(ValueError):
        CG.evaluar(*base, "x", m_frac=1.0, T_mar=T_MAR, op=cap3.op)


def test_dos_puntos_de_entrega(base, cap3):
    """Con CAP3 y desaireador hay más potencia, pero el mar pasa de 8 K y hay que bajar la admisión."""
    dos = L.resolver(*base, ("E4", "E3"), 1.0, T_MAR)
    assert dos.claves == ("E3", "E4") and dos.Q_total > cap3.Q_total
    assert dos.pp.turbina.P_bruta > cap3.pp.turbina.P_bruta and dos.pp.dT_mar > 8.0
    m = L.admision_admisible(*base, ("E3", "E4"))
    assert 0.90 < m < 1.0
    assert L.resolver(*base, ("E3", "E4"), m, 16.5 + K0).pp.dT_mar <= 8.0


def test_admision_del_cap3(base):
    assert L.admision_admisible(*base, ("E3",)) == 1.0


def test_temperaturas_almacen():
    a = 5.0
    tramos = [(450.0, 465.0, 20.0), (415.0, 440.0, 30.0)]
    Tc, Th = L.temperaturas_almacen(tramos, a, 473.15)
    CPw = 50.0 / (Th - Tc)
    q = 0.0
    dif = []
    for T1, T2, Q in tramos:
        dif += [Th - q / CPw - T2, Th - (q + Q) / CPw - T1]
        q += Q
    assert min(dif) == pytest.approx(a)          # toca el acercamiento en un punto y en ninguno lo cruza
    with pytest.raises(PropiedadError):
        L.temperaturas_almacen([(450.0, 472.0, 20.0)], a, 473.15)


def test_recuperacion_purga(base, cap3):
    ref, _ = base
    pt = cap3.pp.turbina
    gv = GV.perfil_de_punto(pt, ref.cfg, **L.diseno_gv())
    r = M.recuperar_purga(pt, ref.cfg, gv, {"E1": 0.344, "E2": 0.344, "E3": 0.268, "E4": 0.228})
    dT = 2 * supuesto("integracion", "contribucion_nuevos_K")
    assert all(e.dT_min >= dT - 1e-6 and e.A > 0 for e in r.equipos)
    sin = C.descarga(pt, ref.cfg, gv, con_auxiliares=False, T_bajo=cap3.T_bajo)
    con = C.descarga(pt, ref.cfg, gv, T_bajo=cap3.T_bajo)
    extra = sum(c.Q for c in con if c.grupo == "tratamiento de agua" and not c.caliente)
    objetivo = tabla_problema(sin).QH_min + extra - tabla_problema(con).QH_min
    assert 0.5 * objetivo < r.Q < objetivo < r.Q_disponible
    assert 0 < r.dP < 0.42 * r.Q                 # nunca más que la eficiencia del ciclo


def test_reglas_del_pliegue():
    """Una caliente de 400 a 300 K y una fría de 350 a 450 K: pliegue a 350 K desplazados, con ΔT = 0."""
    cs = [Corriente.lineal("c", 400.0, 300.0, 1.0), Corriente.lineal("f", 350.0, 450.0, 1.0)]
    b = tabla_problema(cs)
    assert (b.QH_min, b.QC_min) == (pytest.approx(50.0), pytest.approx(50.0))
    casos = [("bien", 280.0, 420.0, 0.3, None), ("bajo", 280.0, 340.0, 0.1, None), ("sobre", 380.0, 420.0, 0.3, 0.1)]
    bien, bajo, sobre = L.penalizacion_pliegue(cs, 10.0, casos, 0.6, 0.0)
    assert bien.dQH == pytest.approx(-10.0) and bien.dQC == pytest.approx(0.0)
    assert bajo.dQH == pytest.approx(0.0) and bajo.dQC == pytest.approx(10.0) and bajo.dE < 0
    assert sobre.dQH == pytest.approx(-sobre.W)          # trabaja como resistencia
    assert abs(sobre.dE) < 0.011 * sobre.W < bien.dE
    assert sobre.dP == pytest.approx(3.0 - 0.1 * (10.0 - sobre.W))
    with pytest.raises(ValueError):
        L.penalizacion_pliegue(cs, 10.0, [("mal", 420.0, 380.0, 0.1, None)], 0.6, 0.0)


def test_calor_maximo():
    cs = [Corriente.lineal("c", 400.0, 300.0, 1.0), Corriente.lineal("f", 350.0, 450.0, 1.0)]
    Q = L.calor_maximo(cs, 420.0, 0.0)
    assert Q == pytest.approx(20.0)              # sobre 420 K faltan 30: con 20 más el servicio se agota ahí
    ok = tabla_problema(cs + [Corriente("x", ((420.0, Q), (420.0, 0.0)))])
    assert ok.QH_min == pytest.approx(30.0)
