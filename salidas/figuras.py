"""Guardado de figuras: PDF vectorial para el informe y PNG de vista previa.

Por qué existe: un PNG es una imagen de píxeles; al ampliarlo en el informe (o al imprimir) el texto
y las líneas se ven borrosos. Un PDF guarda las figuras como líneas y texto (vectorial), así que
LaTeX las escala sin perder calidad y el texto se puede seleccionar. El PNG se mantiene porque es
cómodo para mirar rápido en VS Code o pegar en una conversación.

En LaTeX:  \\includegraphics[width=\\linewidth]{figuras/h1_T1_6_heat_rate_potencia.pdf}
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

# Fuentes TrueType incrustadas (tipo 42) en vez de Tipo 3: el texto del PDF queda como texto real
# (seleccionable, nítido a cualquier zoom) y los visores y editoriales no reclaman por fuentes.
matplotlib.rcParams["pdf.fonttype"] = 42
matplotlib.rcParams["ps.fonttype"] = 42


def guardar(fig, ruta: Path, dpi: int = 200) -> Path:
    """Guarda fig como PDF vectorial (mismo nombre, extensión .pdf) y como PNG en ruta.

    Devuelve la ruta del PNG para no cambiar lo que esperan las funciones que llaman. El PDF queda
    al lado, en la misma carpeta. bbox_inches="tight" recorta el margen blanco sobrante.
    """
    ruta = Path(ruta)
    fig.savefig(ruta.with_suffix(".pdf"), bbox_inches="tight")
    fig.savefig(ruta.with_suffix(".png"), dpi=dpi, bbox_inches="tight")
    return ruta.with_suffix(".png")
