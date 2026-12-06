"""Memoria de cálculo del Hito 1: todo el cálculo del repositorio, paso a paso y en orden lógico.

Uso (desde la raíz del repositorio):
    python scripts/memoria_calculo.py
    python scripts/memoria_calculo.py --carpeta otra/carpeta

Escribe resultados/hito1/memoria/memoria_calculo_hito1.md (se lee en GitHub o VS Code) y .html
(se abre con doble clic en el navegador; Ctrl+P lo imprime a PDF). Tarda alrededor de un minuto
porque EJECUTA todo el cálculo: calibraciones, condensador acoplado y curvas de carga.
El contenido está en salidas/memoria_hito1.py; el formato en salidas/documento.py.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from salidas import memoria_hito1  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--carpeta", type=Path, default=None, help="carpeta de salida (por defecto resultados/hito1/memoria)")
    args = ap.parse_args()
    for ruta in memoria_hito1.generar(args.carpeta):
        print(f"Escrita: {ruta}")


if __name__ == "__main__":
    main()
