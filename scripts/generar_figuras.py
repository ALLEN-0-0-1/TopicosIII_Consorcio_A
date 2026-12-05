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
            nombres = ", ".join(r.name for r in rutas)
            print(f"[hito {h}] {func.__name__:30s} -> {nombres} ({time.time() - t0:.1f} s)")


if __name__ == "__main__":
    main()
