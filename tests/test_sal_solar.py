"""Validación de C5 (sal solar, correlaciones de Zavoico 2001).

Fuentes independientes, con su rango de validez, en propiedades/sal_solar_fuentes.py:
- Frantz et al. (2023), doi:10.1016/j.ijheatmasstransfer.2022.123563, Tabla 2: ρ, cp, μ en 300-550 °C
  y k en 300-500 °C (coeficientes y rangos leídos del PDF el 06/12/2026).
- Bauer et al. (2013), doi:10.1016/j.apenergy.2013.04.072: ρ, cp, k (rango por verificar; 300-500 °C).
- Janz (1988), J. Phys. Chem. Ref. Data 17 Suppl. 2: ρ, μ (rango por verificar; 300-500 °C).

Regla (decisión de Alejandro, 06/12/2026): ningún modelo se evalúa fuera del rango que define su
fuente. Cada contraste se hace en el tramo común de validez, dentro del rango de uso 290-565 °C.
Zavoico está definido en 300-600 °C, así que la banda 290-300 °C queda sin modelo adoptado.

Desviaciones sobre 0,5 % (explicadas, no escondidas; texto completo en salidas/validacion.py):
- cp: hasta 3,6 % (Bauer) y 2,3 % (Frantz), dentro de la incertidumbre de cada fuente (±7 % y ±3,3 %).
- μ: hasta 7,4 % (Janz, 300-500 °C) y 14 % (Frantz, a 550 °C). Solo afecta caídas de presión y h.
- k: 3,3 % contra Bauer, pero hasta 24 % contra Frantz a 500 °C: pendientes de signo opuesto.
- ρ: 1,0 % contra Frantz a 550 °C (Frantz usa Bauer 2018 VAR, pendiente más fuerte).
"""
import math

import numpy as np
import pytest

from propiedades import sal_solar as S
from propiedades import sal_solar_fuentes as SF
from propiedades.agua import PropiedadError

K0 = 273.15
TOL = 0.005
F, B, J = "Frantz et al. (2023)", "Bauer et al. (2013)", "Janz (1988)"
Z = {"rho": S.densidad, "cp": S.cp, "mu": S.viscosidad, "k": S.conductividad}


@pytest.fixture(scope="module")
def fuentes():
    return SF.fuentes()


def _desv_max(prop, c, n=56):
    """Desviación relativa máxima de Zavoico contra la correlación c en su tramo común de validez."""
    tramo = SF.interseccion(c, *S.rango())
    assert tramo is not None
    T = np.linspace(*tramo, n)
    return max(abs(Z[prop](x) / c(x) - 1.0) for x in T)


# --- Rangos: nada se extrapola --------------------------------------------------------------------
def test_zavoico_solo_en_300_600():
    lo, hi = S.rango()
    assert (lo - K0, hi - K0) == (300.0, 600.0)
    S.estado(300 + K0)
    S.estado(600 + K0)
    for malo in (290 + K0, 299.9 + K0, 600.1 + K0, math.nan):
        with pytest.raises(PropiedadError):
            S.cp(malo)


def test_tanque_frio_dentro_del_modelo_y_del_uso():
    """Decisión 06/12/2026: tanque frío a 300 °C, dentro del rango de Zavoico y del de uso (Tabla 2)."""
    from parametros import dato, supuesto
    T_frio = supuesto("sal_solar", "T_tanque_frio_C") + K0
    lo, hi = S.rango()
    assert lo <= T_frio <= hi
    assert dato("consorcio_a", "sal_solar", "T_min_uso_C") + K0 <= T_frio
    assert T_frio > dato("consorcio_a", "sal_solar", "T_congelacion_C") + K0
    S.estado(T_frio)  # no lanza


def test_rangos_de_frantz_leidos_del_paper(fuentes):
    fr = fuentes[F]
    for p in ("rho", "cp", "mu"):
        assert (fr[p].T_min - K0, fr[p].T_max - K0) == (300.0, 550.0)
    assert (fr["k"].T_min - K0, fr["k"].T_max - K0) == (300.0, 500.0)  # sobre 500 °C la fuente extrapola


@pytest.mark.parametrize("nombre,prop,T_malo", [(F, "k", 510.0), (F, "cp", 560.0), (F, "rho", 295.0),
                                                 (B, "cp", 520.0), (J, "mu", 290.0)])
def test_fuentes_no_extrapolan(fuentes, nombre, prop, T_malo):
    with pytest.raises(PropiedadError):
        fuentes[nombre][prop](T_malo + K0)


# --- Transcripción de Frantz (valores que se pueden mirar en el PDF) -----------------------------
def test_frantz_valores_puntuales(fuentes):
    fr = fuentes[F]
    assert fr["cp"](400 + K0) == 1529.0
    assert fr["rho"](400 + K0) == pytest.approx(2118 - 0.7185 * 400, rel=1e-12)
    assert fr["k"](400 + K0) == pytest.approx(0.54692 - 2.2849e-4 * 400, rel=1e-12)
    # Fig. 9 de Frantz: μ ≈ 1,8 mPa·s a 400 °C y ≈ 1,3 a 500 °C (lectura del gráfico, ±0,1)
    assert fr["mu"](400 + K0) * 1e3 == pytest.approx(1.8, abs=0.1)
    assert fr["mu"](500 + K0) * 1e3 == pytest.approx(1.3, abs=0.1)


def test_frantz_mu_coincide_con_janz(fuentes):
    """Frantz obtiene μ interpolando Janz (1988): las dos curvas deben casi coincidir donde se solapan."""
    tramo = SF.interseccion(fuentes[F]["mu"], fuentes[J]["mu"].T_min, fuentes[J]["mu"].T_max)
    T = np.linspace(*tramo, 50)
    assert max(abs(fuentes[F]["mu"](x) / fuentes[J]["mu"](x) - 1) for x in T) < TOL


# --- Contraste de Zavoico ------------------------------------------------------------------------
def test_densidad_contra_janz_y_bauer(fuentes):
    assert _desv_max("rho", fuentes[J]["rho"]) < TOL
    assert _desv_max("rho", fuentes[B]["rho"]) < TOL


def test_densidad_contra_frantz(fuentes):
    d = _desv_max("rho", fuentes[F]["rho"])
    assert 0.005 < d < 0.015  # 1,0 % a 550 °C: pendientes distintas (explicado en validacion.py)


def test_cp_dentro_de_la_incertidumbre_de_cada_fuente(fuentes):
    assert 0.005 < _desv_max("cp", fuentes[B]["cp"]) < 0.07     # Bauer: ±7 %
    assert 0.005 < _desv_max("cp", fuentes[F]["cp"]) < 0.033    # Frantz: ±3,3 %


def test_viscosidad_contra_janz_y_frantz(fuentes):
    assert _desv_max("mu", fuentes[J]["mu"]) < 0.08
    assert _desv_max("mu", fuentes[F]["mu"]) < 0.15


def test_conductividad_contra_bauer_y_frantz(fuentes):
    assert _desv_max("k", fuentes[B]["k"]) < 0.05
    # Frantz: k baja con T y Zavoico sube. La desviación crece de ~4,5 % a 300 °C a ~24 % a 500 °C.
    c = fuentes[F]["k"]
    assert S.conductividad(300 + K0) / c(300 + K0) - 1 == pytest.approx(0.045, abs=0.005)
    assert S.conductividad(500 + K0) / c(500 + K0) - 1 == pytest.approx(0.243, abs=0.005)


# --- Energía y exergía (en el rango de Zavoico) ---------------------------------------------------
def test_delta_h_y_delta_s_son_integrales_de_cp():
    T1, T2 = 300 + K0, 565 + K0
    x = np.linspace(T1, T2, 20001)
    c = np.array([S.cp(v) for v in x])
    assert S.delta_h(T1, T2) == pytest.approx(np.trapezoid(c, x), rel=1e-8)
    assert S.delta_s(T1, T2) == pytest.approx(np.trapezoid(c / x, x), rel=1e-8)
    assert S.delta_h(T1, T2) == pytest.approx(402e3, rel=0.01)  # orden de magnitud: ~1,52 kJ/kgK · 265 K


def test_exergia_menor_que_energia():
    T0 = 13.5 + K0
    T1, T2 = 300 + K0, 565 + K0
    dex = S.delta_ex(T1, T2, T0)
    dh = S.delta_h(T1, T2)
    Tm = dh / S.delta_s(T1, T2)  # temperatura media termodinámica
    assert dex == pytest.approx(dh * (1 - T0 / Tm), rel=1e-12)
    assert 0.5 < dex / dh < 0.65
