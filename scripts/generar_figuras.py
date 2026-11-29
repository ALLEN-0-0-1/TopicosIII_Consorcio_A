"""Regenera todas las figuras y tablas del informe (requisito de la Sección 7.1).

Uso:
    python scripts/generar_figuras.py            # todos los hitos
    python scripts/generar_figuras.py --hito 1   # solo un hito

Cada figura es una función que recibe la carpeta de salida y se registra con @figura(hito).
Nada se edita a mano: si una figura del informe no sale de aquí, no está en el informe.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from parametros import UNIDAD
from propiedades import agua as A
from propiedades.agua import unidades as u

REGISTRO: dict[int, list] = {1: [], 2: [], 3: [], 4: []}


def figura(hito: int):
    def registrar(func):
        REGISTRO[hito].append(func)
        return func
    return registrar


# --- Hito 1 ------------------------------------------------------------------
@figura(1)
def ts_vapor_vivo(salida: Path) -> Path:
    """Ejemplo del flujo de trabajo: campana T-s con el punto de vapor vivo de diseño."""
    T = np.linspace(u.K(5), u.K(373.9), 200)
    s_liq = [A.desde_Tx(t, 0).s for t in T]
    s_vap = [A.desde_Tx(t, 1).s for t in T]
    d = UNIDAD["diseno"]
    vv = A.desde_pT(d["p_vapor_vivo_MPa"] * 1e6, u.K(d["T_vapor_vivo_C"]))

    fig, ax = plt.subplots(figsize=(6, 4))
    ax.plot(np.array(s_liq) / 1e3, u.degC(T), "k-", lw=1)
    ax.plot(np.array(s_vap) / 1e3, u.degC(T), "k-", lw=1)
    ax.plot(vv.s / 1e3, u.degC(vv.T), "o", color="C3", label="Vapor vivo de diseño")
    ax.set_xlabel("Entropía específica s [kJ/(kg·K)]")
    ax.set_ylabel("Temperatura T [°C]")
    ax.legend()
    ax.grid(alpha=0.3)
    ruta = salida / "h1_ts_vapor_vivo.pdf"
    fig.tight_layout()
    fig.savefig(ruta)
    plt.close(fig)
    return ruta


# --- Ejecución ---------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--hito", type=int, choices=[1, 2, 3, 4])
    args = ap.parse_args()
    hitos = [args.hito] if args.hito else [1, 2, 3, 4]

    salida = RAIZ / "figuras"
    salida.mkdir(exist_ok=True)
    for h in hitos:
        for func in REGISTRO[h]:
            t0 = time.time()
            ruta = func(salida)
            print(f"[hito {h}] {func.__name__:30s} -> {ruta.name} ({time.time() - t0:.1f} s)")


if __name__ == "__main__":
    main()
