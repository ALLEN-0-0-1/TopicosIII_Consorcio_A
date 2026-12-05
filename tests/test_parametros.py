import pytest
from parametros import UNIDAD, CONSORCIO_A, supuesto, SupuestoPendiente


def test_datos_del_enunciado():
    assert UNIDAD["diseno"]["p_vapor_vivo_MPa"] == 16.7
    assert UNIDAD["diseno"]["heat_rate_neto_kJ_kWh"] == 9600.0
    assert CONSORCIO_A["almacenamiento"]["potencia_carga_max_MW"] == 150.0


def test_supuesto_definido():
    assert supuesto("estado_muerto", "T_C") == 13.5


def test_supuesto_pendiente_falla(monkeypatch):
    """Un supuesto que vale "nan" debe hacer fallar el código. Ya no quedan supuestos pendientes
    en el Hito 1, así que se simula uno (monkeypatch lo deshace al terminar la prueba)."""
    import parametros
    monkeypatch.setitem(parametros.SUPUESTOS, "prueba", {"x": {"valor": "nan", "fuente": "", "tarea": "T0"}})
    with pytest.raises(SupuestoPendiente):
        supuesto("prueba", "x")
