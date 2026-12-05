"""Regenera todas las figuras y tablas del informe (requisito de la Sección 7.1).

Uso:
    python scripts/generar_figuras.py            # todos los hitos
    python scripts/generar_figuras.py --hito 1   # solo un hito

Cada figura es una función que recibe la carpeta de salida, devuelve la ruta (o lista de rutas)
que escribió y se registra con @figura(hito). Las funciones del Hito 1 llaman al generar() de cada
módulo de figuras (propiedades/figuras_*.py, ciclo/figuras_*.py), que es donde está el dibujo.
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


REGISTRO: dict[int, list] = {1: [], 2: [], 3: [], 4: []}


def figura(hito: int):
    def registrar(func):
        REGISTRO[hito].append(func)
        return func
    return registrar


# --- Hito 1 ------------------------------------------------------------------
@figura(1)
def t11_sal_solar(salida: Path) -> list[Path]:
    """T1.1d (C5): propiedades de la sal solar, Zavoico (2001) contra Bauer (2013) y Janz (1988)."""
    from propiedades import figuras_propiedades
    return figuras_propiedades.generar(salida)


@figura(1)
def t11_tabla_c6(salida: Path) -> list[Path]:
    """T1.1e (C6): tabla de alternativas de fluido para la bomba de calor (datos/procesados)."""
    sys.path.insert(0, str(RAIZ / "scripts"))
    import c6_comparacion_fluidos
    return [c6_comparacion_fluidos.main()]


@figura(1)
def t12_balance(salida: Path) -> list[Path]:
    """T1.2: reparto de entalpía entre calentadores, tornado de sensibilidad, esquema y T-s."""
    from ciclo import figuras_balance, figuras_planta
    return figuras_balance.generar(salida) + figuras_planta.generar(salida)


@figura(1)
def t14_turbina(salida: Path) -> list[Path]:
    """T1.4: capacidad de tragado (Stodola) y pérdida de escape del cuerpo BP."""
    from ciclo import figuras_turbina
    return figuras_turbina.generar(salida)


@figura(1)
def t15_condensador_mar(salida: Path) -> list[Path]:
    """T1.5: presión de condensación vs carga y mar; restricciones de la turbina."""
    from ciclo import figuras_condensador
    return figuras_condensador.generar(salida)


@figura(1)
def t16_curvas_carga(salida: Path) -> list[Path]:
    """T1.6: heat rate y potencia neta 40-105 %; escribe datos/procesados/T1_6_curva_carga.csv."""
    from ciclo import figuras_carga
    return figuras_carga.generar(salida, RAIZ / "datos" / "procesados")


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
            rutas = func(salida)
            rutas = rutas if isinstance(rutas, list) else [rutas]
            # Cada PNG tiene su PDF vectorial al lado (salidas/figuras.py): se listan ambos.
            todas = []
            for r in rutas:
                todas.append(r)
                if r.suffix == ".png" and r.with_suffix(".pdf").exists():
                    todas.append(r.with_suffix(".pdf"))
            nombres = ", ".join(r.name for r in todas)
            print(f"[hito {h}] {func.__name__:30s} -> {nombres} ({time.time() - t0:.1f} s)")


if __name__ == "__main__":
    main()
