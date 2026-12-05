"""Pruebas del balance de diseño (T1.2).

Qué se verifica y por qué:
- Primera ley: el balance global del ciclo cierra (si no, hay un caudal o una entalpía mal puesta).
- Cada calentador cumple su TTD y su DCA por construcción, y las presiones decrecen a lo largo de
  la turbina (si no, el reparto es físicamente imposible).
- Los datos de la Tabla 1 se respetan: agua de alimentación a 252 °C, potencia bruta 350 MW.
- La calibración reproduce el heat rate garantizado y el mando débil (reparto) falla con error
  explicativo en vez de devolver basura.
- Robustez (C8): un balance en mucho menos de un minuto.
- Contraste independiente: rendimiento de Carnot entre las temperaturas extremas como cota superior.
"""
import time

import pytest

from ciclo.balance_diseno import (Configuracion, REPARTO_EQUITATIVO, calibrar, cumple_cierre,
                                  eta_caldera_PCS, heat_rate_objetivo, razon_PCI_PCS,
                                  reparto_inclinado, resolver)
from parametros import dato
from propiedades import agua
from propiedades.agua import PropiedadError

TOL = 0.005  # tolerancia declarada del proyecto para contrastes con fuentes independientes


@pytest.fixture(scope="module")
def cfg():
    return Configuracion.desde_parametros()


@pytest.fixture(scope="module")
def r(cfg):
    return resolver(cfg)


def test_balance_global_cierra(r):
    assert abs(r.error_balance) < 1e-6


def test_balance_linea_de_condensado(r):
    # Lado agua del tren BP, comprobado de forma independiente: el condensado gana entre el pozo y
    # la salida de CBP5 exactamente el trabajo de la BC + el calor del CVS + el de CBP7, CBP6, CBP5.
    e = r.estados
    cal = {c.nombre: c for c in r.calentadores}
    m_c = 1.0 - sum(cal[n].y for n in ("CAP1", "CAP2", "CAP3", "DA"))
    h_c5 = agua.desde_pT(r.cfg.p_BC, cal["CBP5"].T_sal).h
    ganado = m_c * (h_c5 - e["pozo"].h)
    aportes = (m_c * (e["salida_BC"].h - e["pozo"].h) + m_c * (e["salida_CVS"].h - e["salida_BC"].h)
               + sum(cal[n].Q_por_kg for n in ("CBP7", "CBP6", "CBP5")))
    assert ganado == pytest.approx(aportes, rel=1e-9)
    assert e["salida_CVS"].h > e["salida_BC"].h  # el CVS calienta


def test_ttd_y_orden_de_presiones(r, cfg):
    for c in r.calentadores:
        if c.nombre == "DA":
            assert c.T_sal == pytest.approx(agua.T_sat(c.p_carcasa), abs=1e-3)
            continue
        ttd = cfg.TTD_AP if c.nombre.startswith("CAP") else cfg.TTD_BP
        assert agua.T_sat(c.p_carcasa) - c.T_sal == pytest.approx(ttd, abs=1e-3)
        assert c.T_dren - c.T_ent == pytest.approx(cfg.DCA, abs=1e-3)
    p = [c.p_ext for c in r.calentadores]  # de CAP1 a CBP7
    assert all(a > b for a, b in zip(p, p[1:]))
    assert all(c.y > 0 for c in r.calentadores)


def test_datos_tabla_1(r, cfg):
    assert r.estados["agua_alimentacion"].T - 273.15 == pytest.approx(
        dato("unidad", "diseno", "T_agua_alimentacion_C"), abs=1e-3)
    assert r.m_vivo * r.w_turbina * cfg.eta_gen == pytest.approx(cfg.P_bruta, rel=1e-9)
    # Valor de control del enunciado: h(16,7 MPa; 538 °C) ≈ 3398 kJ/kg
    assert r.estados["vivo"].h / 1e3 == pytest.approx(3398, rel=TOL)


def test_restriccion_humedad(r):
    assert r.humedad_escape <= dato("unidad", "restricciones", "humedad_escape_max")


def test_cota_de_carnot(r, cfg):
    eta_carnot = 1 - agua.T_sat(cfg.p_cond) / cfg.T_vivo
    assert 0.3 < r.eta_ciclo < eta_carnot


def test_reparto_equitativo_es_casi_optimo(cfg, r):
    # Física esperada: mínimo plano. Inclinaciones moderadas cambian el HR menos de 1 %.
    for t in (-0.2, 0.2):
        rt = resolver(cfg, reparto_inclinado(t))
        assert abs(rt.heat_rate / r.heat_rate - 1) < 0.01


def test_calibracion_por_caldera(cfg):
    rc, eta = calibrar(cfg, "eta_caldera")
    assert rc.heat_rate == pytest.approx(heat_rate_objetivo(), rel=1e-9)
    assert cumple_cierre(rc)
    assert 0.80 < eta < 0.95  # rango físico amplio; el rango de literatura se discute en el informe


def test_calibracion_por_reparto_falla_con_mensaje(cfg):
    with pytest.raises(PropiedadError, match="no tiene solución"):
        calibrar(cfg.con(eta_caldera=0.95), "reparto")


def test_reparto_imposible_lanza_error(cfg):
    with pytest.raises(PropiedadError):
        resolver(cfg, reparto_inclinado(-0.6))  # E3 quedaría sobre la entrada MP


def test_velocidad_c8(cfg):
    t = time.perf_counter()
    resolver(cfg, REPARTO_EQUITATIVO)
    assert time.perf_counter() - t < 2.0


def test_razon_PCI_PCS_orden_de_magnitud():
    # Para carbón bituminoso PCI/PCS ≈ 0,95-0,96 (Spliethoff 2010, cap. 2). Valor de control.
    assert 0.94 < razon_PCI_PCS() < 0.97
    assert eta_caldera_PCS() < 0.94  # en base PCS el rendimiento siempre es menor que en PCI


def test_calibracion_por_eta_BP(cfg):
    # Alternativa A (decisión 05/12/2026): caldera fija desde la fuente, BAA por turbina, se infiere
    # el η_s efectivo de la BP. Debe quedar en un rango físico: bajo el valor seco (~0,88-0,90)
    # porque incluye humedad y pérdida de escape, pero no absurdo.
    rc, eta_bp = calibrar(cfg, "eta_BP")
    assert rc.heat_rate == pytest.approx(heat_rate_objetivo(), rel=1e-6)
    assert 0.80 < eta_bp < 0.88
    assert abs(rc.error_balance) < 1e-6


def test_turbina_BAA_cierra_balance_y_cuesta_heat_rate(cfg):
    con = resolver(cfg.con(BAA_por_turbina=True))
    sin = resolver(cfg.con(BAA_por_turbina=False))
    assert abs(con.error_balance) < 1e-6
    assert con.y_TBAA > 0 and sin.y_TBAA == 0
    # Sacar la bomba del 6 % y moverla con vapor empeora el heat rate en ~1-3 %.
    assert 0.01 < con.heat_rate / sin.heat_rate - 1 < 0.03
