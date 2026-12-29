"""Pruebas del algoritmo de pinch (T3.1).

Qué se verifica y por qué:
- Dos ejemplos publicados: el de Linnhoff y Hindmarsh (1983) y el del capítulo 9 de Peters,
  Timmerhaus y West (2003). Un algoritmo propio solo se defiende si reproduce resultados ajenos.
- Primera ley: Q_H - Q_C = frías - calientes, siempre.
- Cambio de fase: el salto latente da lo mismo que un tramo sensible muy angosto.
- Cotas: sin restricción de temperatura el servicio es el balance; subir ΔT_mín nunca lo baja.
- Problema de umbral: no se informa un pliegue que no existe.
"""
import pytest

from integracion import pinch as P

K0 = 273.15


def _lh(dT):
    """Linnhoff y Hindmarsh (1983), Chem. Eng. Sci. 38(5) 745-763, doi:10.1016/0009-2509(83)80185-7."""
    L = P.Corriente.lineal
    return P.con_dT_global([L("H1", 150 + K0, 60 + K0, 2.0), L("H2", 90 + K0, 60 + K0, 8.0),
                            L("C1", 20 + K0, 125 + K0, 2.5), L("C2", 25 + K0, 100 + K0, 3.0)], dT)


def test_ejemplo_linnhoff_hindmarsh():
    r = P.tabla_problema(_lh(20.0))
    assert r.QH_min == pytest.approx(107.5, rel=5e-3)
    assert r.QC_min == pytest.approx(40.0, rel=5e-3)
    assert r.T_pliegue - K0 == pytest.approx(80.0, abs=0.01)   # 90 °C calientes / 70 °C frías


def test_ejemplo_peters_timmerhaus():
    """Ejemplo 9-7: ΔT_mín 20 °C, 3.900 y 2.200 kJ/s; pliegue 140 °C calientes / 120 °C frías."""
    L = P.Corriente.lineal
    r = P.tabla_problema(P.con_dT_global(
        [L("1", 20 + K0, 160 + K0, 50.0), L("2", 120 + K0, 260 + K0, 55.0),
         L("3", 280 + K0, 60 + K0, 30.0), L("4", 180 + K0, 20 + K0, 40.0)], 20.0))
    assert r.QH_min == pytest.approx(3900.0, rel=5e-3)
    assert r.QC_min == pytest.approx(2200.0, rel=5e-3)
    assert r.T_pliegue - K0 == pytest.approx(130.0, abs=0.01)


def test_primera_ley_y_monotonia():
    previo = -1.0
    for dT in (0.0, 5.0, 10.0, 20.0, 40.0):
        cs = _lh(dT)
        r = P.tabla_problema(cs)
        frias = sum(c.Q for c in cs if not c.caliente)
        calientes = sum(c.Q for c in cs if c.caliente)
        assert r.QH_min - r.QC_min == pytest.approx(frias - calientes, abs=1e-6)
        assert r.QH_min >= previo - 1e-9
        previo = r.QH_min


def test_latente_igual_a_sensible_angosto():
    T = 400.0
    base = [P.Corriente.lineal("fría", 350.0, 450.0, 10.0, 5.0)]
    lat = P.Corriente("vapor", ((T, 600.0), (T, 0.0)), 5.0)
    ang = P.Corriente("vapor", ((T + 5e-4, 600.0), (T - 5e-4, 0.0)), 5.0)
    a, b = P.tabla_problema(base + [lat]), P.tabla_problema(base + [ang])
    assert a.QH_min == pytest.approx(b.QH_min, abs=0.05)
    # A mano: bajo el vapor (fría hasta 390 K) se usan 400 W de los 600; sobran 200 y faltan 600.
    assert a.QH_min == pytest.approx(600.0) and a.QC_min == pytest.approx(200.0)
    assert a.T_pliegue == pytest.approx(395.0)


def test_contribuciones_por_corriente():
    """Con contribuciones distintas manda la suma del par, no un valor global."""
    f = P.Corriente.lineal("fría", 300.0, 400.0, 1.0, 2.0)
    c = P.Corriente.lineal("caliente", 380.0, 310.0, 1.0, 8.0)
    # La fría puede llegar hasta 380 - (2 + 8) = 370 K con la caliente: faltan 30 W.
    assert P.tabla_problema([f, c]).QH_min == pytest.approx(30.0)


def test_umbral_sin_pliegue():
    r = P.tabla_problema([P.Corriente.lineal("c", 500.0, 450.0, 1.0), P.Corriente.lineal("f", 300.0, 400.0, 2.0)])
    assert r.umbral and r.pliegues == []
    assert r.QH_min == pytest.approx(150.0) and r.QC_min == 0.0


def test_compuestas_respetan_dT():
    """La distancia vertical mínima entre las compuestas es ΔT_mín, justo en el pliegue."""
    import numpy as np
    r = P.tabla_problema(_lh(20.0))
    cal, fri = P.curvas_compuestas(r)
    lo, hi = fri[0][0], cal[-1][0]
    H = np.linspace(lo, hi, 4001)
    d = np.interp(H, *zip(*cal)) - np.interp(H, *zip(*fri))
    assert d.min() == pytest.approx(20.0, abs=0.05)
    assert hi - lo == pytest.approx(sum(c.Q for c in r.corrientes if c.caliente) - r.QC_min)


def test_entradas_invalidas():
    with pytest.raises(ValueError):
        P.Corriente("x", ((300.0, 0.0), (310.0, 5.0), (305.0, 9.0)))
    with pytest.raises(ValueError):
        P.tabla_problema([])
    with pytest.raises(Exception):
        P.Corriente("x", ((300.0, 0.0), (float("nan"), 5.0)))
