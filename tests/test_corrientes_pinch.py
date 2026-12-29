"""Pruebas de las corrientes y objetivos de la planta (T3.1).

- Cierre: las corrientes reproducen los balances de T2.2 (calor de la sal, del condensador, del almacén).
- El objetivo nunca supera el consumo real ni baja del que permite la segunda ley.
- Contraste independiente: el generador de vapor solo, contra el perfil T-Q de T2.1.
- Fuera de diseño: el módulo acepta otros puntos (requisito C8 y de la defensa).
- Segunda pasada: primera ley de la planta con calor externo y sentido físico de los costos.
"""
import pytest

from almacenamiento import generador_vapor as GV
from ciclo import carga as CG
from ciclo import condensador_planta as CP
from ciclo import exergia_planta as EP
from ciclo import fuera_diseno as F
from integracion import corrientes as C
from integracion import pinch as P
from integracion import servicios as S
from propiedades.agua import PropiedadError

K0 = 273.15


def _caso(ref, cond, m, T_mar):
    rt = CG.evaluar(ref, cond, "precal_CAP3", m_frac=m, T_mar=T_mar)
    pt = CP.resolver_con_mar(ref, cond, m, T_mar, op=CG.operacion_reparto("precal_CAP3")).turbina
    return rt, pt, GV.perfil_de_punto(pt, ref.cfg, T_fria=rt.T_fria)


@pytest.fixture(scope="module")
def base():
    return EP.base()


@pytest.fixture(scope="module")
def nominal(base):
    return _caso(*base, 1.0, 13.5 + K0)


@pytest.mark.parametrize("m,T_C", [(1.0, 13.5), (0.85, 17.5)])
def test_balance_y_objetivo(base, m, T_C):
    ref, cond = base
    rt, pt, gv = _caso(ref, cond, m, T_C + K0)
    cs = C.descarga(pt, ref.cfg, gv, con_auxiliares=False, T_bajo=rt.T_bajo)
    r = P.tabla_problema(cs)
    # Primera ley de la red: lo que entra por la sal menos lo que se bota es fijo, con o sin recuperación.
    # El drenaje del vapor de sellos (0,02 MW) cierra su último tramo dentro del condensador.
    assert r.QH_min - r.QC_min == pytest.approx(pt.Q_vapor - pt.Q_cond, abs=0.05e6)
    # El objetivo no puede superar lo que la planta ya logra, y el tren existente queda a menos de 0,5 %.
    assert 0.995 * pt.Q_vapor < r.QH_min <= pt.Q_vapor


def test_generador_de_vapor_contra_T21(base, nominal):
    """La sal cierra el balance del generador y la red ideal tiene más holgura que el arreglo de T2.1."""
    ref, _ = base
    rt, pt, gv = nominal
    cs = [c for c in C.descarga(pt, ref.cfg, gv) if c.grupo == "generador de vapor"]
    r = P.tabla_problema(cs + [C.sal(gv)])
    assert r.QH_min == pytest.approx(0.0, abs=1e3) and r.QC_min == pytest.approx(0.0, abs=1e3)
    dT, T = C.acercamiento_sal(cs, gv)
    assert dT > gv.dT_minimo
    # Sin el recalentador las secciones están en serie y las dos vías deben coincidir.
    serie = GV.perfil(pt.m_vivo, pt.estados["agua_alimentacion"], pt.p_caldera, ref.cfg.T_vivo, 1e-6,
                      pt.estados["crh"], pt.estados["rh"], T_fria=gv.T_fria)
    sin_rh = [c for c in cs if c.nombre != "Recalentador"]
    assert C.acercamiento_sal(sin_rh, serie)[0] == pytest.approx(serie.dT_minimo, abs=0.05)


def test_auxiliares_abren_oportunidad(base, nominal):
    ref, _ = base
    rt, pt, gv = nominal
    a = C.descarga(pt, ref.cfg, gv, T_bajo=rt.T_bajo)
    extra = sum(c.Q for c in a if c.grupo == "tratamiento de agua" and not c.caliente)
    QH = P.tabla_problema(a).QH_min
    assert pt.Q_vapor - 1e6 < QH < pt.Q_vapor + extra


def test_carga_no_deja_calor_sobrante(nominal):
    """En la carga la bomba de calor se integra consigo misma: el servicio caliente es solo la sal."""
    rt, _, _ = nominal
    cs = C.carga(rt)
    r = P.tabla_problema(cs)
    sal = next(c for c in cs if c.nombre == "Sal en carga")
    assert r.QH_min == pytest.approx(sal.Q, rel=1e-6)
    assert r.QC_min == pytest.approx(0.0, abs=1e3)
    assert sal.Q * rt.horas_carga() * 3600 == pytest.approx(rt.E_res * 0.99, rel=1e-9)


def test_calor_externo_primera_ley(base):
    ref, cond = base
    b = CP.resolver_con_mar(ref, cond, 1.0, 13.5 + K0).turbina
    for k in S.EXTRACCIONES:
        q = 10e6 / b.m_vivo
        pt = CP.resolver_con_mar(ref, cond, 1.0, 13.5 + K0, op=F.OperacionTren(calor_externo=((k, q),))).turbina
        assert abs(pt.error_balance) < 1e-8
        assert pt.Q_externo == pytest.approx(10e6)
        assert pt.y[k] < b.y[k] and pt.P_bruta > b.P_bruta


def test_calor_externo_invalido():
    with pytest.raises(ValueError):
        F.OperacionTren(frozenset({"E4"}), calor_externo=(("E4", 1.0),))
    with pytest.raises(ValueError):
        F.OperacionTren(calor_externo=(("E3", -1.0),))


def test_costo_de_las_extracciones(base):
    ref, cond = base
    v = {x.clave: x for x in S.valor_extracciones(ref, cond)}
    # Más temperatura, más trabajo perdido. E1 y E2 casi empatan: el vapor de ambas aún no se recalienta.
    betas = [v[k].beta for k in ("E2", "E3", "E4", "E5", "E6", "E7")]
    assert betas == sorted(betas, reverse=True)
    for x in v.values():     # segunda ley: ningún β supera el factor de Carnot entre el vapor y el mar
        assert 0 < x.beta < 1 - (13.5 + K0) / (x.T_sat + 60)
    assert v["E1"].COP is None and v["E2"].COP is None       # exigen más de 200 °C (Tabla 2)
    assert v["E3"].conviene and not v["E7"].conviene
    with pytest.raises(PropiedadError):
        S.valor_extracciones(ref, cond, Q=100e6)
