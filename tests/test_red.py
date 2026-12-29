"""Pruebas de la red de intercambiadores (T3.3): balances, número de unidades, evolución y carga parcial."""
import pytest

from ciclo import exergia_planta as EP
from integracion import colocacion as L
from integracion import red as R
from parametros import supuesto
from propiedades.agua import PropiedadError

K0 = 273.15
T_MAR = 13.5 + K0
BETAS = {"E1": 0.344, "E2": 0.344, "E3": 0.268, "E4": 0.228}


@pytest.fixture(scope="module")
def base():
    return EP.base()


@pytest.fixture(scope="module")
def redes(base):
    col = L.resolver(*base, ("E3",), 1.0, T_MAR)
    return [R.armar(col, base[0].cfg, BETAS, "dividido", 300 + K0, a) for a in (True, False)] + \
        [R.armar(col, base[0].cfg, BETAS, "serie", 300 + K0)]


def test_unidades_minimas():
    """Ejemplo clásico de 4 corrientes y 2 servicios: 5 unidades; con un lazo, 6."""
    assert R.unidades_minimas(6) == 5 and R.unidades_minimas(6, lazos=1) == 6
    assert R.unidades_minimas(6, subredes=2) == 4
    with pytest.raises(ValueError):
        R.unidades_minimas(1)


def test_balances(redes):
    for r in redes:
        assert r.residuo_sal() == pytest.approx(0.0, abs=1.0)
        assert all(c.Q > 0 and c.dT_min > 0 for c in r.cruces)
        assert all(c.T_cal[0] > c.T_fri[1] and c.T_cal[1] > c.T_fri[0] for c in r.cruces)
    # Segunda subred: la reposición sale del recuperador del generador y entra al de la purga.
    a, b = redes[0].purga.equipos[:2]
    assert a.fria[1] == pytest.approx(b.fria[0])


def test_pliegue_sin_calor_cruzado(redes):
    """Ningún equipo toma sal de sobre el pliegue para agua de bajo el pliegue, y todos cumplen ΔT."""
    r = redes[0]
    for c in r.cruces:
        if c.lado == "sobre":
            assert c.T_cal[1] >= r.gv.T_sal_pinch - 1e-4 and c.T_fri[0] >= r.gv.T_sat - 1e-4
        elif c.lado == "bajo":
            assert c.T_cal[0] <= r.gv.T_sal_pinch + 1e-4 and c.T_fri[1] <= r.gv.T_sat + 1e-4
    assert min(c.dT_min for c in r.cruces if c.caliente == "Sal") == pytest.approx(r.gv.dT_minimo)


def test_conteo_y_evolucion(redes):
    ini, fin, serie = redes
    assert ini.minimo_mer == 4 and serie.minimo_mer == 3
    gv, purga, alm = ini.subredes
    assert (gv.minimo, gv.unidades, gv.lazos) == (2, 6, 4)
    assert purga.lazos == 0 and alm.lazos == 0
    assert len(fin.cruces) == len(ini.cruces) - 1 and fin.subredes[1].lazos == 0
    assert fin.purga.Q < ini.purga.Q and fin.purga.dP < ini.purga.dP
    assert fin.purga.anualidad < ini.purga.anualidad


def test_red_sin_bomba_de_calor(base, redes):
    """Sin bomba de calor desaparece el almacén bajo y las otras dos subredes no cambian de forma."""
    col = L.resolver(*base, (), 1.0, T_MAR)
    r = R.armar(col, base[0].cfg, BETAS, "dividido", 300 + K0, False)
    assert [s.nombre for s in r.subredes] == ["Generador de vapor", "Purga y reposición"]
    assert len(r.cruces) == len(redes[1].cruces) - 1 and r.residuo_sal() == pytest.approx(0.0, abs=1.0)
    assert r.gv.dT_minimo >= supuesto("generador_vapor_sal", "dT_min_K")
    with pytest.raises(PropiedadError):
        R.armar(L.resolver(*base, ("E4",), 1.0, T_MAR), base[0].cfg, BETAS, "dividido", 300 + K0)


def test_carga_parcial(base):
    red = R.armar(L.resolver(*base, L.claves_diseno(), 1.0, T_MAR), base[0].cfg, BETAS, "dividido", 300 + K0)
    A = sum(c.A for c in red.cruces if c.caliente == "Sal")
    alta, baja = (R.carga_parcial(*base, m, T_MAR, 300 + K0, A) for m in (1.0, 0.5))
    assert alta.area_rel == pytest.approx(1.0, rel=1e-6) and alta.recirculacion == 0.0 and alta.tramo_frio_util
    assert baja.area_rel < 0.5 and baja.recirculacion > 0 and not baja.tramo_frio_util
    # La recirculación lleva la mezcla justo a la temperatura exigida.
    from propiedades import agua
    p = agua.p_sat(baja.T_sat)
    h = (agua.desde_pT(p, baja.T_alim).h + baja.recirculacion * agua.desde_px(p, 0.0).h) / (1 + baja.recirculacion)
    T_min = 238.0 + supuesto("rediseno", "margen_congelamiento_K") + K0
    assert agua.desde_ph(p, h).T == pytest.approx(T_min, abs=0.05)
