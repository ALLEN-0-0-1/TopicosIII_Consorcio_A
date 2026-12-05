"""Escritura de tablas (CSV) legibles para el grupo y para el informe.

Por qué existe: las tablas de resultados/ se revisan a mano en Excel. Un CSV con 14 decimales,
nombres de variable del código y coma como separador se ve como una sola columna ilegible en un
Excel configurado en español de Chile, que usa punto y coma para separar columnas y coma decimal.

Formato que escribe escribir_tabla():
- Separador ";" y coma decimal: Excel en español lo abre en columnas sin importar nada.
- Codificación UTF-8 con BOM ("utf-8-sig"): sin el BOM, Excel muestra mal °, η y los acentos.
- Encabezados con nombre y unidad, p. ej. "Heat rate neto [kJ/kWh]".
- Cada columna con los decimales que tienen sentido físico. El redondeo es solo de presentación:
  el código nunca lee estas tablas de vuelta; los cálculos usan los objetos en memoria (SI).
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable


@dataclass(frozen=True)
class Columna:
    """Una columna de la tabla.

    clave: campo de cada fila (diccionario) que se lee.
    encabezado: texto con unidad que verá el lector.
    decimales: None para texto; un entero para números.
    escala: factor de presentación (p. ej. 100 para pasar una fracción a %).
    """
    clave: str
    encabezado: str
    decimales: int | None = None
    escala: float = 1.0


def formatear(valor, col: Columna) -> str:
    """Convierte un valor a texto con coma decimal. Vacío si no hay valor (fluido descartado, etc.)."""
    if valor is None or valor == "":
        return ""
    if col.decimales is None:
        return str(valor)
    x = float(valor) * col.escala
    if x != x:  # NaN: el repositorio prohíbe NaN, así que llegar aquí es un error de quien llama
        raise ValueError(f"Valor NaN en la columna {col.encabezado}")
    return f"{x:.{col.decimales}f}".replace(".", ",")


def escribir_tabla(ruta: Path, filas: Iterable[dict], columnas: list[Columna]) -> Path:
    """Escribe la tabla en ruta (crea la carpeta) y devuelve la ruta."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow([c.encabezado for c in columnas])
        for fila in filas:
            w.writerow([formatear(fila.get(c.clave), c) for c in columnas])
    return ruta


# --- LaTeX -------------------------------------------------------------------------------------
# Reglas del grupo para LaTeX: acentos en UTF-8 directo (nada de \'a) y sin espacio fino. Con
# pdflatex + inputenc utf8 los acentos del castellano compilan, pero las letras griegas y algunos
# símbolos no: se traducen a modo matemático o a comandos de texto estándar.
_LATEX = {
    "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
    "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
    "°": r"\textdegree{}", "³": r"\textsuperscript{3}", "²": r"\textsuperscript{2}",
    "·": r"$\cdot$", "±": r"$\pm$", "≈": r"$\approx$", "≤": r"$\le$", "≥": r"$\ge$", "×": r"$\times$",
    "–": "--", "—": "---",
    "α": r"$\alpha$", "β": r"$\beta$", "γ": r"$\gamma$", "Δ": r"$\Delta$", "δ": r"$\delta$",
    "ε": r"$\varepsilon$", "η": r"$\eta$", "λ": r"$\lambda$", "μ": r"$\mu$", "ν": r"$\nu$",
    "ρ": r"$\rho$", "σ": r"$\sigma$", "τ": r"$\tau$", "φ": r"$\varphi$", "ω": r"$\omega$",
}


def latex_texto(texto: str) -> str:
    """Escapa un texto para LaTeX (pdflatex, UTF-8): caracteres especiales, griegas y símbolos."""
    return "".join(_LATEX.get(c, c) for c in str(texto))


def escribir_tabla_latex(ruta: Path, filas: Iterable[dict], columnas: list[Columna], titulo: str,
                         etiqueta: str, nota: str = "", ancho: bool = False) -> Path:
    """Escribe la tabla como entorno table con booktabs, lista para \\input{} en el informe.

    Requiere en el preámbulo: \\usepackage{booktabs} (y graphicx si ancho=True, que ajusta la
    tabla al ancho de la línea con \\resizebox; úsese solo en tablas anchas, porque también agranda).
    Números con coma decimal (convención del castellano), texto a la izquierda y números a la
    derecha. La nota va bajo la tabla en letra pequeña: ahí se declaran fuentes, supuestos o la línea de expansión usada.
    """
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    alin = "".join("l" if c.decimales is None else "r" for c in columnas)
    lineas = [
        "% Generado por scripts/generar_figuras.py. No editar a mano: se sobrescribe.",
        r"\begin{table}[htbp]", r"\centering", r"\small",
        rf"\caption{{{latex_texto(titulo)}}}", rf"\label{{{etiqueta}}}",
        (r"\resizebox{\linewidth}{!}{%" if ancho else "%"),
        rf"\begin{{tabular}}{{{alin}}}", r"\toprule",
        " & ".join(latex_texto(c.encabezado) for c in columnas) + r" \\", r"\midrule",
    ]
    for fila in filas:
        lineas.append(" & ".join(latex_texto(formatear(fila.get(c.clave), c)) for c in columnas) + r" \\")
    lineas += [r"\bottomrule", r"\end{tabular}" + ("}" if ancho else "")]
    if nota:
        lineas.append(rf"\par\smallskip\parbox{{\linewidth}}{{\footnotesize {latex_texto(nota)}}}")
    lineas.append(r"\end{table}")
    ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return ruta


def escribir_ambas(carpeta: Path, nombre: str, filas: list[dict], columnas: list[Columna], titulo: str,
                   nota: str = "", ancho: bool = False) -> list[Path]:
    """CSV (para revisar en Excel) y .tex (para el informe) con el mismo nombre base."""
    carpeta = Path(carpeta)
    return [escribir_tabla(carpeta / f"{nombre}.csv", filas, columnas),
            escribir_tabla_latex(carpeta / f"{nombre}.tex", filas, columnas, titulo, f"tab:{nombre}", nota, ancho)]
