"""Pruebas del control de tamaño de letra de las figuras del informe (salidas/figuras.py)."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pytest  # noqa: E402

from salidas.figuras import ANCHO_INFORME_IN, LETRA_MIN_PT, guardar, letra_efectiva_pt  # noqa: E402


def _fig(ancho_in, letra):
    fig, ax = plt.subplots(figsize=(ancho_in, 3.0))
    ax.plot([0, 1], [0, 1])
    ax.set_xlabel("x", fontsize=letra)
    ax.tick_params(labelsize=letra)
    return fig


def test_letra_escala_con_el_ancho():
    """Una figura el doble de ancha que la página se imprime a la mitad: la letra efectiva se reduce."""
    a = letra_efectiva_pt(_fig(ANCHO_INFORME_IN, 9))
    b = letra_efectiva_pt(_fig(2 * ANCHO_INFORME_IN, 9))
    assert b == pytest.approx(a / 2, rel=0.1)


def test_guardar_rechaza_figura_h2_ilegible(tmp_path):
    with pytest.raises(RuntimeError, match="letra"):
        guardar(_fig(2.5 * ANCHO_INFORME_IN, 8), tmp_path / "h2_prueba.png")


def test_guardar_acepta_figura_h2_al_ancho_del_informe(tmp_path):
    fig = _fig(ANCHO_INFORME_IN, LETRA_MIN_PT + 1)
    assert guardar(fig, tmp_path / "h2_prueba.png").exists()
    assert (tmp_path / "h2_prueba.pdf").exists()


def test_figuras_del_hito1_no_se_controlan(tmp_path):
    """El control solo aplica al Hito 2: las figuras del Hito 1 ya entregadas no cambian."""
    assert guardar(_fig(2.5 * ANCHO_INFORME_IN, 8), tmp_path / "h1_prueba.png").exists()
