"""Pruebas de la turbina fuera de diseño (T1.4).

Qué se verifica y por qué:
- Contraste independiente con T1.2: el solver nuevo (presiones -> temperaturas) evaluado con el
  modelo BP "efectivo" en las presiones de diseño debe reproducir el balance de T1.2 (temperaturas
  -> presiones), que es otro código. Si coinciden, el tren de calentadores nuevo está bien.
- Calibración: el diseño descompuesto (η_seco + Baumann + pérdida de escape) cierra 9600 kJ/kWh.
- Pedido del enunciado: al 100 % el solver fuera de diseño reproduce el diseño, aun partiendo lejos.
- Física de Stodola: la elipse pasa por el diseño; p_entrada es la inversa de flujo; con p_out << p_in
  el caudal es casi proporcional a p_in (cono de Stodola).
- Pérdida de escape: la tabla de SCC es coherente con su geometría (A = π·D·L), la curva tiene forma
  de U y no se extrapola fuera de la tabla.
- Primera ley y robustez (C8) en todo el rango 40-105 % y en ambos modos de control.
"""
import math
import time

import pytest

from ciclo import fuera_diseno as F
from ciclo.turbina import (EscapeBP, GrupoStodola, M_POR_IN, _tabla_scc, eta_por_velocidad,
                           expansion_baumann, stodola_razon_T)
from parametros import dato
from propiedades import agua
from propiedades.agua import PropiedadError

TOL = 0.005  # tolerancia declarada del proyecto para contrastes independientes


@pytest.fixture(scope="module")
def base():
    return F.config_diseno()


@pytest.fixture(scope="module")
def ref(base):
    cfg, _ = base
    return F.calibrar_diseno(cfg)


# --- Contraste con T1.2 --------------------------------------------------------------------------
def test_reproduce_T12_con_modelo_efectivo(base):
    cfg, r12 = base
    par = F.ParamTurbina.desde_parametros().con(modelo_BP="efectivo")
    d = F.punto_diseno(cfg, par, r12)
    assert d.m_vivo == pytest.approx(r12.m_vivo, rel=1e-6)
    assert d.Q_cond == pytest.approx(r12.q_condensador * r12.m_vivo, rel=1e-6)
    for c in r12.calentadores:
        assert d.y[c.extraccion] == pytest.approx(c.y, rel=1e-5)
    assert F.heat_rate(cfg, d) * 3600 == pytest.approx(dato("unidad", "diseno", "heat_rate_neto_kJ_kWh"), rel=1e-6)


def test_calibracion_cierra_heat_rate(ref):
    hr = dato("unidad", "diseno", "heat_rate_neto_kJ_kWh")
    assert ref.heat_rate * 3600 == pytest.approx(hr, rel=1e-6)
    # η_seco debe quedar en el rango físico de cuerpos BP modernos (contraste, no calibración)
    assert 0.84 < ref.par.eta_seco_BP < 0.93
    assert abs(ref.diseno.error_balance) < 1e-8


# --- Pedido del enunciado: al 100 % reproduce el diseño ------------------------------------------
@pytest.mark.parametrize("modo", F.MODOS)
def test_100_por_ciento_reproduce_diseno(ref, modo):
    pt = F.resolver_fuera_diseno(ref, 1.0, modo, perturbar_arranque=-0.10)
    d = ref.diseno
    assert pt.iteraciones > 1  # partió lejos de verdad
    for c in F.CLAVES_P:
        assert pt.p[c] == pytest.approx(d.p[c], rel=1e-6), c
    assert pt.P_bruta == pytest.approx(d.P_bruta, rel=1e-6)
    assert pt.Q_vapor == pytest.approx(d.Q_vapor, rel=1e-6)
    assert pt.T_agua_alim == pytest.approx(d.T_agua_alim, abs=1e-4)
    assert pt.avisos == []


# --- Stodola -------------------------------------------------------------------------------------
def test_stodola_pasa_por_el_diseno_y_se_invierte():
    e = agua.desde_pT(16.7e6, 811.15)
    G = GrupoStodola.desde_diseno("X", 280.0, e, 4.2e6)
    assert G.flujo(e.p, e.v, 4.2e6) == pytest.approx(280.0, rel=1e-12)
    m = G.flujo(10e6, e.v * 1.6, 2.5e6)
    assert G.p_entrada(m, 10e6 * e.v * 1.6, 2.5e6) == pytest.approx(10e6, rel=1e-12)


def test_stodola_cono_con_pout_pequeno():
    """Con p_out << p_in y p·v fijo, ṁ ∝ p_in (por eso se habla de 'cono' de Stodola)."""
    e = agua.desde_pT(5e6, 700.0)
    G = GrupoStodola.desde_diseno("X", 100.0, e, 5e3)
    pv = e.p * e.v
    m_mitad = G.flujo(2.5e6, pv / 2.5e6, 5e3)
    assert m_mitad / 100.0 == pytest.approx(0.5, rel=1e-5)


def test_stodola_forma_T_igual_a_pv_en_gas_ideal():
    """Para gas ideal (pv = RT) la ec. (1) del enunciado y la forma p·v coinciden exactamente."""
    R = 461.5
    p0, pout0, T0, p, pout, T = 4e6, 1e6, 700.0, 2e6, 0.6e6, 650.0
    m0 = 1.0
    K = m0 / math.sqrt((p0**2 - pout0**2) / (R * T0))
    m_pv = K * math.sqrt((p**2 - pout**2) / (R * T))
    assert m_pv == pytest.approx(stodola_razon_T(p, pout, T, p0, pout0, T0), rel=1e-12)


# --- Correcciones de rendimiento -----------------------------------------------------------------
def test_correccion_velocidad():
    assert eta_por_velocidad(0.9, 1e5, 1e5, 1.0) == pytest.approx(0.9)
    # salto 4 veces mayor -> ν/ν0 = 1/2 -> η = η0·(1 - 1/4)
    assert eta_por_velocidad(0.9, 1e5, 4e5, 1.0) == pytest.approx(0.9 * 0.75)


def test_baumann_sin_humedad_no_corrige_y_con_humedad_baja():
    e_seco = agua.desde_pT(1e6, 600.0)
    _, eta, y = expansion_baumann(e_seco, 0.4e6, 0.88, 0.6)
    assert y == 0.0 and eta == pytest.approx(0.88)
    e_hum = agua.desde_px(40e3, 0.99)
    _, eta, y = expansion_baumann(e_hum, 5e3, 0.88, 0.6)
    assert eta == pytest.approx(0.88 * (1 - 0.6 * y), rel=1e-9)
    assert 0.01 < y < 0.12


# --- Pérdida de escape ---------------------------------------------------------------------------
def test_tabla_scc_coherente_con_su_geometria():
    """Contraste interno de la fuente: área por flujo = π·D_paso·L (en ft²) dentro de 0,5 %."""
    for col in _tabla_scc()["columnas"].values():
        A = math.pi * col["diametro_paso_in"] * col["largo_alabe_in"] / 144.0
        assert A == pytest.approx(col["area_por_flujo_ft2"], rel=TOL)


def test_curva_en_U_y_sin_extrapolacion(ref):
    esc = ref.par.escape
    V0 = ref.diseno.V_an
    EL = [esc.perdida(f * V0) for f in (0.35, 0.6, 0.8, 1.15)]
    assert EL[0] > EL[1] > EL[2] < EL[3]  # mínimo intermedio: forma de U
    with pytest.raises(PropiedadError):
        esc.perdida(5 * V0)


def test_escalado_identidad_en_la_maquina_de_referencia():
    """Si nuestra máquina fuera la de referencia (misma U), la curva debe ser la tabla sin escalar."""
    col = _tabla_scc()["columnas"]["30in_3600rpm_abajo"]
    L = col["largo_alabe_in"] * M_POR_IN
    A = math.pi * col["diametro_paso_in"] * M_POR_IN * L
    esc = EscapeBP(1, A, L, 3600.0, "30in_3600rpm_abajo")
    assert esc.perdida(900 * 0.3048) == pytest.approx(21.17 * 2326.0, rel=1e-9)


# --- Rango completo -------------------------------------------------------------------------------
@pytest.mark.parametrize("modo", F.MODOS)
@pytest.mark.parametrize("m_frac", [0.40, 0.55, 0.70, 0.85, 1.05])
def test_rango_cierra_balance_y_es_monotono(ref, modo, m_frac):
    pt = F.resolver_fuera_diseno(ref, m_frac, modo)
    assert abs(pt.error_balance) < 1e-8
    assert pt.p["adm"] > pt.p["E1"] > pt.p["crh"] > pt.p["E3"] > pt.p["E4"] > pt.p["E5"] > pt.p["E6"] > pt.p["E7"] > pt.p["cond"]
    assert (pt.P_bruta < ref.diseno.P_bruta) == (m_frac < 1.0)
    assert pt.eta_ciclo < 1.0 - ref.cfg.p_cond / ref.cfg.p_vivo  # cota grosera, no puede ser absurda


def test_deslizante_rinde_mas_que_estrangulamiento_a_carga_parcial(ref):
    a = F.resolver_fuera_diseno(ref, 0.5, "deslizante")
    b = F.resolver_fuera_diseno(ref, 0.5, "estrangulamiento")
    assert a.P_bruta > b.P_bruta
    assert b.p_caldera == pytest.approx(ref.cfg.p_vivo)


def test_robustez_C8(ref):
    t = time.perf_counter()
    for m in (0.4, 0.7, 1.05):
        F.resolver_fuera_diseno(ref, m, "deslizante")
    assert time.perf_counter() - t < 20.0


def test_figuras_un_panel_para_el_cuerpo(tmp_path):
    """generar() entrega las figuras de dos paneles (anexo) y las de un panel (cuerpo), cada una en PNG y PDF.

    Por qué: el cuerpo del informe tiene 6 páginas; las figuras de un panel caben a media columna
    con letra legible, y las completas no pueden desaparecer porque el anexo las usa.
    """
    from ciclo import figuras_turbina as FT
    rutas = FT.generar(tmp_path)
    nombres = {r.name for r in rutas}
    assert {"h1_T1_4a_tragado.png", "h1_T1_4b_perdida_escape.png",
            "h1_T1_4a_tragado_cuerpo.png", "h1_T1_4b_perdida_escape_cuerpo.png"} == nombres
    for r in rutas:
        assert r.exists() and r.with_suffix(".pdf").exists()
