import pytest
from propiedades import agua as A
from propiedades.agua import unidades as u

# Valores de referencia del enunciado (Sección 5): se verifican con tolerancia declarada
def test_vapor_vivo():
    e = A.desde_pT(16.7e6, u.K(538))
    assert u.kJkg(e.h) == pytest.approx(3398, rel=5e-3)
    assert e.x is None

def test_saturacion_condensador():
    assert u.degC(A.T_sat(4e3)) == pytest.approx(29.0, abs=0.1)
    assert u.degC(A.T_sat(5e3)) == pytest.approx(32.9, abs=0.1)

def test_expansion_ideal_conserva_entropia():
    e1 = A.desde_pT(16.7e6, u.K(538))
    e2, w = A.expansion(e1, 3.4e6, 1.0)
    assert e2.s == pytest.approx(e1.s, rel=1e-9)
    assert w > 0

def test_expansion_real_genera_entropia_y_humedad():
    e1 = A.desde_pT(3.1e6, u.K(538))
    e2s, ws = A.expansion(e1, 5e3, 1.0)
    e2, w = A.expansion(e1, 5e3, 0.88)
    assert e2.s > e1.s and w == pytest.approx(0.88 * ws)
    assert 0 < e2.humedad < e2s.humedad < 0.2

def test_bomba_alimentacion():
    e1 = A.desde_px(1.0e6, 0.0)  # salida del desaireador, líquido saturado
    e2, w = A.bombeo(e1, 18.5e6, 0.82)
    assert 15e3 < w < 30e3       # J/kg: orden de v*dp/eta
    assert e2.T > e1.T

def test_mezcla_conserva_energia():
    a = A.desde_pT(1e6, u.K(120)); b = A.desde_pT(1e6, u.K(180))
    m, e = A.mezcla_adiabatica([(2.0, a), (1.0, b)], 1e6)
    assert m * e.h == pytest.approx(2 * a.h + 1 * b.h)

def test_fuera_de_rango_lanza_excepcion():
    with pytest.raises(A.PropiedadError):
        A.desde_pT(16.7e6, 5000.0)
    with pytest.raises(A.PropiedadError):
        A.expansion(A.desde_pT(1e6, 500.0), 2e6, 0.9)

def test_backends_coinciden():
    e_heos = A.desde_pT(16.7e6, u.K(538)).h
    A.usar_backend("IF97")
    e_if97 = A.desde_pT(16.7e6, u.K(538)).h
    A.usar_backend("HEOS")
    assert e_if97 == pytest.approx(e_heos, rel=1e-4)
