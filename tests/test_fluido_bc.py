"""Pruebas de C6 (ciclo de la bomba de calor y filtro de fluidos).

- Segunda ley: COP < COP de Carnot entre T_ev y T_cond, para todos los fluidos aceptados.
- Primer filtro físico: los fluidos con T_crit < T_cond + 15 K se rechazan con error explícito
  (R1233zd(E), R1336mzz(Z), R245fa, n-pentano a 205 °C).
- Fluidos secos: el IHX entrega recalentamiento y la descarga queda sobrecalentada.
- Contraste: con agua, la presión de condensación a 205 °C coincide con propiedades/agua.py
  (IAPWS-95) y con IF97 dentro de 0,5 %.
"""
import pytest

from propiedades import agua
from propiedades import fluido_bc as B
from propiedades.agua import PropiedadError

K0 = 273.15
T_COND = 205 + K0


@pytest.mark.parametrize("f", ["Water", "CycloPentane", "n-Hexane", "Cyclohexane", "Toluene", "MM"])
def test_segunda_ley(f):
    c = B.ciclo_simple(f, 100 + K0, T_COND, 0.78)
    assert 1.0 < c.COP < c.COP_carnot
    assert c.T_desc >= T_COND + B.MARGEN_DESCARGA - 1e-6


@pytest.mark.parametrize("f", ["R1233zd(E)", "R1336mzz(Z)", "R245fa", "n-Pentane"])
def test_filtro_temperatura_critica(f):
    if not B.disponible(f):
        # R1336mzz(Z) solo existe desde CoolProp 8.0. Sin el fluido no se puede probar el filtro de
        # T_crit (pasaría por el motivo equivocado), así que se omite y se dice por qué.
        pytest.skip(f"{f} no está en esta versión de CoolProp")
    with pytest.raises(PropiedadError):
        B.ciclo_simple(f, 100 + K0, T_COND, 0.78)


def test_fluido_inexistente_da_error_explicito():
    # Un fluido que CoolProp no conoce debe dar PropiedadError con contexto, no un ValueError crudo.
    assert not B.disponible("FluidoQueNoExiste")
    with pytest.raises(PropiedadError, match="no disponible en CoolProp"):
        B.ciclo_simple("FluidoQueNoExiste", 100 + K0, T_COND, 0.78)


def test_fluido_seco_usa_IHX():
    c = B.ciclo_simple("n-Hexane", 100 + K0, T_COND, 0.78)
    assert c.SH_IHX > 0


def test_presion_agua_contra_IAPWS():
    c = B.ciclo_simple("Water", 100 + K0, T_COND, 0.78)
    assert c.p_cond == pytest.approx(agua.p_sat(T_COND), rel=0.005)
    try:
        agua.usar_backend("IF97")
        p97 = agua.p_sat(T_COND)
    finally:
        agua.usar_backend("HEOS")
    assert c.p_cond == pytest.approx(p97, rel=0.005)
