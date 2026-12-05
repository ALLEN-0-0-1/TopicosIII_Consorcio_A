"""Pruebas de ciclo/condensador.py (T1.3).

Validación independiente:
- T_sat(5 kPa) = 32,87 °C según las tablas de vapor IAPWS (p. ej. Wagner y Pruß, 2002,
  doi:10.1063/1.1461829; tabla de saturación por presión de Çengel y Boles). Tolerancia 0,5 %.
- La forma ε-NTU y la forma LMTD deben dar el mismo UA (identidad algebraica).
- Calibrar UA en un punto y volver a resolver ese punto debe devolver la misma presión.
La salinidad se pasa explícita (35 g/kg) porque en supuestos.toml sigue pendiente.
"""
import math

import pytest

from ciclo import condensador as C
from propiedades import agua_mar as M
from propiedades.agua import PropiedadError

K = 273.15
S = 0.035          # kg/kg, solo para las pruebas
TOL = 0.005        # 0,5 % (tolerancia declarada del proyecto)


def test_Tsat_5kPa_contra_tablas():
    d = C.diagnostico_temperaturas(5e3, 13.5 + K, 8.0)
    assert d.T_sat - K == pytest.approx(32.87, rel=TOL)


def test_escalones_suman_ITD():
    d = C.diagnostico_temperaturas(5e3, 13.5 + K, 8.0)
    assert d.dT + d.TTD == pytest.approx(d.ITD, abs=1e-9)
    # Con los datos del enunciado el TTD es ~11,4 K (hallazgo central de T1.3)
    assert d.TTD == pytest.approx(32.87 - 21.5, rel=TOL)


def test_eps_ntu_equivale_a_lmtd():
    d = C.diagnostico_temperaturas(5e3, 13.5 + K, 8.0)
    assert d.eps == pytest.approx(1 - math.exp(-d.NTU), rel=1e-12)
    # Q/(UA) = LMTD y Q/(m cp) = dT  =>  NTU = dT/LMTD
    assert d.NTU == pytest.approx(d.dT / d.LMTD, rel=1e-12)


def test_presion_con_TTD_inversa():
    p = C.presion_con_TTD(13.5 + K, 8.0, 4.0)
    d = C.diagnostico_temperaturas(p, 13.5 + K, 8.0)
    assert d.TTD == pytest.approx(4.0, rel=1e-6)


def test_calibracion_ida_y_vuelta():
    Q, m = 425e6, 14_000.0
    UA = C.UA_desde_punto(Q, m, 13.5 + K, 5e3, S=S)
    r = C.presion_condensacion(Q, m, 13.5 + K, UA, S=S)
    assert r.p == pytest.approx(5e3, rel=1e-6)


def test_balance_de_energia_del_mar():
    Q, m = 425e6, 14_000.0
    UA = C.UA_desde_punto(Q, m, 13.5 + K, 5e3, S=S)
    r = C.presion_condensacion(Q, m, 13.5 + K, UA, S=S)
    dh = M.estado(r.diag.T_s, S=S).h - M.estado(r.diag.T_e, S=S).h
    assert m * dh == pytest.approx(Q, rel=1e-6)


def test_tendencias_fisicas():
    Q, m = 425e6, 14_000.0
    UA = C.UA_desde_punto(Q, m, 13.5 + K, 5e3, S=S)
    frio = C.presion_condensacion(Q, m, 11.0 + K, UA, S=S).p
    calido = C.presion_condensacion(Q, m, 16.5 + K, UA, S=S).p
    mas_grande = C.presion_condensacion(Q, m, 13.5 + K, 2 * UA, S=S).p
    assert frio < 5e3 < calido          # mar más frío -> mejor vacío
    assert mas_grande < 5e3              # más área/limpieza -> mejor vacío


def test_intercambiador_imposible_lanza_error():
    with pytest.raises(PropiedadError):
        C.diagnostico_temperaturas(5e3, 13.5 + K, 20.0)   # el agua saldría a 33,5 °C > T_sat
    with pytest.raises(PropiedadError):
        C.diagnostico_temperaturas(5e3, 13.5 + K, 0.0)
