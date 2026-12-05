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
