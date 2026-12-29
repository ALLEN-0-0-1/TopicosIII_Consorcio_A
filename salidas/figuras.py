"""Guardado de figuras: PDF vectorial para el informe y PNG de vista previa.

Por qué existe: un PNG es una imagen de píxeles; al ampliarlo en el informe (o al imprimir) el texto
y las líneas se ven borrosos. Un PDF guarda las figuras como líneas y texto (vectorial), así que
LaTeX las escala sin perder calidad y el texto se puede seleccionar. El PNG se mantiene porque es
cómodo para mirar rápido en VS Code o pegar en una conversación.

En LaTeX:  \\includegraphics[width=\\linewidth]{figuras/h1_T1_6_heat_rate_potencia.pdf}
"""
from __future__ import annotations

import warnings
from pathlib import Path

import matplotlib

# Fuentes TrueType incrustadas (tipo 42) en vez de Tipo 3: el texto del PDF queda como texto real
# (seleccionable, nítido a cualquier zoom) y los visores y editoriales no reclaman por fuentes.
matplotlib.rcParams["pdf.fonttype"] = 42
matplotlib.rcParams["ps.fonttype"] = 42


# --- Tamaño de impresión del informe -------------------------------------------------------------
# Las figuras del informe van a ancho completo: \linewidth ≈ 16,5 cm en carta con márgenes de 2,5 cm.
# Si una figura se dibuja más ancha, LaTeX la achica y el texto se achica con ella (una figura de
# 13,5 pulgadas queda a la mitad y una letra de 8 pt se imprime de 4 pt, ilegible). Por eso las figuras
# del Hito 2 se dibujan directamente al ancho de impresión, y guardar() verifica que ninguna letra
# quede bajo LETRA_MIN_PT una vez escalada a ese ancho.
ANCHO_INFORME_IN = 16.5 / 2.54
LETRA_MIN_PT = 8.0
ESTILO_INFORME = {"font.size": 9, "axes.titlesize": 9, "axes.labelsize": 9, "xtick.labelsize": 8.5,
                  "ytick.labelsize": 8.5, "legend.fontsize": 8.5}


def estilo_informe():
    """Contexto de matplotlib con los tamaños de letra del informe (usar con `with`)."""
    import matplotlib.pyplot as plt
    return plt.rc_context(ESTILO_INFORME)


def letra_efectiva_pt(fig, ancho_in: float = ANCHO_INFORME_IN) -> float:
    """Letra más pequeña de fig [pt] cuando la figura recortada se imprime con ancho ancho_in."""
    from matplotlib.text import Text
    fig.canvas.draw()
    caja = fig.get_tightbbox(fig.canvas.get_renderer())
    tam = [t.get_fontsize() for t in fig.findobj(Text) if t.get_visible() and t.get_text().strip()]
    return min(tam) * ancho_in / caja.width


# --- Leyendas: siempre en el mismo lugar y nunca sobre las curvas ---------------------------------
# Regla: la leyenda de toda figura va en el mismo lugar y no puede
# tocar ninguna curva. La única ubicación que cumple las dos cosas en cualquier figura es FUERA del
# área de datos: centrada bajo el rótulo del eje X de cada gráfico. Dentro del gráfico, loc="best"
# cambia de lugar entre figuras y puede quedar encima de una curva si los datos cambian.
_PAD_PT = 4.0  # separación vertical entre el rótulo del eje X y la leyenda [pt]


def leyenda(ax, ncol: int | None = None, fontsize: float = 8, **kw):
    """Leyenda de ax, centrada bajo su eje X (fuera del área de las curvas).

    ncol: columnas. Por omisión se parte con hasta 3 y, al guardar, se bajan hasta que la leyenda
    no sea más ancha que el gráfico (así no se mete bajo el gráfico vecino). La posición vertical
    exacta también se fija en guardar(), cuando ya se sabe cuánto ocupa el rótulo del eje X.
    """
    handles, labels = ax.get_legend_handles_labels()
    if not handles:
        return None
    ax._leyenda_abajo = dict(handles=handles, labels=labels, fontsize=fontsize, kw=kw,
                             ncol=ncol or min(len(labels), 3), ncol_fija=ncol is not None)
    return _crear(ax)


def _crear(ax):
    d = ax._leyenda_abajo
    return ax.legend(d["handles"], d["labels"], loc="upper center", bbox_to_anchor=(0.5, -0.12),
                     ncol=d["ncol"], fontsize=d["fontsize"], frameon=False, borderaxespad=0.0, **d["kw"])


def _ajustar_columnas(fig, ejes) -> None:
    """Baja el número de columnas de cada leyenda hasta que quepa en el ancho de su gráfico."""
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    for a in ejes:
        d = a._leyenda_abajo
        while not d["ncol_fija"] and d["ncol"] > 1 and a.get_legend().get_window_extent(r).width > a.bbox.width:
            d["ncol"] -= 1
            _crear(a)
            fig.canvas.draw()


def _ubicar_leyendas(fig) -> None:
    """Pone cada leyenda de leyenda() justo bajo el rótulo del eje X y deja espacio para ella.

    Se usa el motor de diagramación "constrained" de matplotlib porque, a diferencia de
    tight_layout, reserva espacio para las leyendas que quedan fuera de los ejes: así la leyenda de
    un gráfico de arriba no puede caer sobre el gráfico de abajo. Se itera porque al mover los ejes
    cambia la posición del rótulo del eje X; tres pasadas bastan para que se estabilice.
    """
    ejes = [a for a in fig.axes if getattr(a, "_leyenda_abajo", False) and a.get_legend()]
    if not ejes:
        return
    fig.set_layout_engine("constrained")
    with warnings.catch_warnings():
        # Mientras una leyenda sea más ancha que su gráfico el motor no puede diagramar y avisa;
        # es transitorio: _ajustar_columnas la angosta y el ciclo de abajo verifica el resultado.
        warnings.simplefilter("ignore", UserWarning)
        _ajustar_columnas(fig, ejes)
    # Si la figura es demasiado baja para sus leyendas, el motor no logra separarlas y una leyenda
    # podría quedar sobre otro gráfico. En vez de aceptar eso, se agranda la figura hacia abajo
    # (máximo 6 veces, +15 % de alto cada vez) hasta que ninguna leyenda invada otro gráfico.
    for _ in range(6):
        with warnings.catch_warnings(record=True) as avisos:
            warnings.simplefilter("always", UserWarning)
            _anclar(fig, ejes)
        # "axes sizes collapsed": el motor no pudo hacer espacio; también cuenta como falla.
        colapso = any("collapsed" in str(w.message) for w in avisos)
        if not colapso and not _invaden(fig, ejes):
            return
        w, h = fig.get_size_inches()
        fig.set_size_inches(w, h * 1.15)
    raise RuntimeError("No se pudo ubicar las leyendas sin tapar otro gráfico: agranda la figura")


def _anclar(fig, ejes) -> None:
    for _ in range(3):
        fig.canvas.draw()
        r = fig.canvas.get_renderer()
        for a in ejes:
            caja = a.xaxis.get_tightbbox(r)
            y_disp = (caja.y0 if caja is not None else a.bbox.y0) - _PAD_PT * fig.dpi / 72.0
            y_ax = a.transAxes.inverted().transform((0.0, y_disp))[1]
            a.get_legend().set_bbox_to_anchor((0.5, y_ax), transform=a.transAxes)
    fig.canvas.draw()


def _invaden(fig, ejes) -> bool:
    """True si alguna leyenda se cruza con otro gráfico o se sale de la figura."""
    r = fig.canvas.get_renderer()
    for a in ejes:
        caja = a.get_legend().get_window_extent(r)
        if caja.y0 < 0:
            return True
        if any(caja.overlaps(o.bbox) for o in fig.axes if o is not a and o.get_visible()):
            return True
    return False


def guardar(fig, ruta: Path, dpi: int = 200) -> Path:
    """Guarda fig como PDF vectorial (mismo nombre, extensión .pdf) y como PNG en ruta.

    Devuelve la ruta del PNG para no cambiar lo que esperan las funciones que llaman. El PDF queda
    al lado, en la misma carpeta. bbox_inches="tight" recorta el margen blanco sobrante. Las figuras
    de los Hitos 2 y 3 (nombre h2_*, h3_*) se rechazan si alguna letra queda bajo LETRA_MIN_PT al ancho del informe.
    """
    ruta = Path(ruta)
    _ubicar_leyendas(fig)
    if ruta.name.startswith(("h2_", "h3_")):
        letra = letra_efectiva_pt(fig)
        if letra < LETRA_MIN_PT - 1e-6:
            raise RuntimeError(f"{ruta.name}: a {ANCHO_INFORME_IN * 2.54:.1f} cm de ancho la letra más pequeña "
                               f"queda de {letra:.1f} pt (mínimo {LETRA_MIN_PT:g} pt): achica la figura o agranda la letra")
    # Sin fecha de creación en los metadatos del PDF: el archivo no lleva fechas y, con el mismo
    # código, se regenera idéntico (reproducible).
    fig.savefig(ruta.with_suffix(".pdf"), bbox_inches="tight", metadata={"CreationDate": None})
    fig.savefig(ruta.with_suffix(".png"), dpi=dpi, bbox_inches="tight")
    return ruta.with_suffix(".png")
