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
    texto = f"{x:.{col.decimales}f}".replace(".", ",")
    # "-0,00" (un valor negativo que redondea a cero) se muestra como "0,00"
    return texto[1:] if texto.startswith("-") and not texto.strip("-0,") else texto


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
# Reglas para LaTeX: acentos en UTF-8 directo (nada de \'a) y sin espacio fino. Con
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
    "π": r"$\pi$", "→": r"$\rightarrow$", "∝": r"$\propto$",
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


def _cortable(texto_latex: str) -> str:
    """Permite cortar la línea después de "/" y "_" (DOI, rutas, nombres de variable).

    Por qué: en una columna de ancho fijo, un DOI como 10.1016/j.ijheatmasstransfer.2022.123563 es
    una sola "palabra" para LaTeX, que no la corta y la deja salir del margen. \\allowbreak marca un
    punto de corte opcional que no agrega espacio si no se usa.
    """
    return texto_latex.replace("/", r"/\allowbreak{}").replace(r"\_", r"\_\allowbreak{}")


def escribir_tabla_larga_latex(ruta: Path, grupos: list[tuple[str, list[dict]]], columnas: list[Columna],
                               anchos: list[str | None], titulo: str, etiqueta: str, nota: str = "") -> Path:
    """Tabla larga (varias páginas) con longtable, agrupada en bloques con un título por bloque.

    Por qué no sirve escribir_tabla_latex: un entorno table no se corta entre páginas, y una tabla
    de anexo con decenas de filas y textos largos (fuentes, justificaciones) no cabe en una. Aquí
    cada columna puede tener ancho fijo (p{...}) para que el texto largo haga salto de línea, y el
    encabezado se repite en cada página.

    grupos: lista de (título del bloque, filas). Un título vacío no escribe fila de bloque.
    anchos: por columna, None (ajuste automático: l para texto, r para números) o un ancho LaTeX,
            p. ej. "0.45\\linewidth", que se convierte en una columna p{...} con texto a la izquierda.
    Requiere en el preámbulo: \\usepackage{longtable} y \\usepackage{booktabs}.
    """
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if len(anchos) != len(columnas):
        raise ValueError("anchos debe tener un elemento por columna")
    alin = "".join(
        (("l" if c.decimales is None else "r") if a is None else rf">{{\raggedright\arraybackslash}}p{{{a}}}")
        for c, a in zip(columnas, anchos))
    n = len(columnas)
    enc = " & ".join(latex_texto(c.encabezado) for c in columnas) + r" \\"
    lineas = [
        "% Generado por scripts/generar_figuras.py. No editar a mano: se sobrescribe.",
        "% Requiere \\usepackage{longtable}, \\usepackage{booktabs} y \\usepackage{array}.",
        # Separación de columnas menor que la normal (6 pt): con textos largos la tabla debe caber
        # en el ancho de línea sin \resizebox (que no funciona con longtable).
        r"\begingroup\footnotesize\setlength{\tabcolsep}{3pt}",
        rf"\begin{{longtable}}{{{alin}}}",
        rf"\caption{{{latex_texto(titulo)}}}\label{{{etiqueta}}} \\",
        r"\toprule", enc, r"\midrule", r"\endfirsthead",
        rf"\multicolumn{{{n}}}{{l}}{{\emph{{(continuación)}}}} \\",
        r"\toprule", enc, r"\midrule", r"\endhead",
        r"\bottomrule", r"\endlastfoot",
    ]
    for i, (titulo_grupo, filas) in enumerate(grupos):
        if titulo_grupo:
            if i > 0:
                lineas.append(r"\addlinespace")
            lineas.append(rf"\multicolumn{{{n}}}{{l}}{{\textbf{{{latex_texto(titulo_grupo)}}}}} \\*")
        for fila in filas:
            celdas = []
            for c, a in zip(columnas, anchos):
                t = latex_texto(formatear(fila.get(c.clave), c))
                if a is not None:
                    t = _cortable(t)
                celdas.append(t)
            lineas.append(" & ".join(celdas) + r" \\")
    lineas.append(r"\end{longtable}")
    if nota:
        lineas.append(rf"\par\smallskip\noindent\parbox{{\linewidth}}{{{latex_texto(nota)}}}")
    lineas.append(r"\endgroup")
    ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return ruta
