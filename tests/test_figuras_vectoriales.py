"""salidas/figuras.guardar: cada figura sale en PDF vectorial (para el informe) y PNG (vista previa)."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from salidas.figuras import guardar  # noqa: E402


def test_guarda_pdf_vectorial_y_png(tmp_path):
    fig, ax = plt.subplots()
    ax.plot([0, 1], [0, 1])
    ax.set_xlabel("Temperatura [°C]")
    ruta = guardar(fig, tmp_path / "h1_prueba.png")
    plt.close(fig)
    pdf = tmp_path / "h1_prueba.pdf"
    assert ruta == tmp_path / "h1_prueba.png" and ruta.exists()
    assert pdf.read_bytes().startswith(b"%PDF")
    # Con pdf.fonttype = 42 las fuentes se incrustan completas: no debe aparecer ninguna de Tipo 3
    # (texto dibujado como trazos, que se ve mal en algunos visores).
    assert b"/Type3" not in pdf.read_bytes()


def test_leyenda_bajo_el_eje_y_sin_tocar_otros_graficos(tmp_path):
    """Regla del grupo (06/12/2026): la leyenda va siempre centrada bajo el eje X, fuera del área de
    las curvas, y la de un gráfico de arriba no puede caer sobre el gráfico de abajo."""
    from salidas.figuras import leyenda

    fig, axs = plt.subplots(2, 2, figsize=(8, 6))
    for ax in axs.flat:
        for i in range(4):
            ax.plot([0, 1], [i, i + 1], label=f"una serie con rótulo bastante largo número {i}")
        ax.set_xlabel("Temperatura [°C]")
        leyenda(ax)
    guardar(fig, tmp_path / "h1_prueba.png")
    r = fig.canvas.get_renderer()
    for ax in axs.flat:
        caja = ax.get_legend().get_window_extent(r)
        eje_x = ax.xaxis.get_tightbbox(r)
        assert caja.y1 <= eje_x.y0 + 0.5                       # bajo el rótulo del eje X
        assert abs((caja.x0 + caja.x1) / 2 - (ax.bbox.x0 + ax.bbox.x1) / 2) < 1.0  # centrada
        for otro in axs.flat:
            if otro is not ax:
                assert not caja.overlaps(otro.bbox)            # no invade otro gráfico
    plt.close(fig)
