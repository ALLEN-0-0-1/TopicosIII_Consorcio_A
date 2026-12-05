"""Escritura de tablas (CSV) legibles para el grupo y para el informe.

Por qué existe: las tablas de datos/procesados se revisan a mano en Excel. Un CSV con 14 decimales,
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
