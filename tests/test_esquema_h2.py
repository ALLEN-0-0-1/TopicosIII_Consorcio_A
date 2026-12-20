"""Pruebas del esquema de la planta repotenciada (ciclo/figuras_esquema_h2.py)."""
import pytest

from ciclo import figuras_esquema_h2 as E


@pytest.fixture(scope="module")
def d():
    return E.datos_esquema()


def test_numeros_del_esquema_salen_del_modelo(d):
    """Los rótulos del esquema coinciden con los resultados de 2.1 y 2.2 (punto de descarga de diseño)."""
    assert d["P_red"] == pytest.approx(333.1, abs=0.1)        # potencia a la red, tabla de T2.2
    assert d["T_fria"] == pytest.approx(307.2, abs=0.1)       # alternativa S de T2.1
    assert d["masa_sal"] == pytest.approx(57.8, abs=0.1)
    assert d["T_precal"] == pytest.approx(195.0, abs=0.5)     # agua de alimentación antes del CAP3
    assert d["m_frac"] == pytest.approx(1.0)


def test_esquema_se_guarda_vectorial(d, tmp_path):
    ruta = E.figura_esquema(d, tmp_path)
    assert ruta.exists() and ruta.with_suffix(".pdf").exists()
