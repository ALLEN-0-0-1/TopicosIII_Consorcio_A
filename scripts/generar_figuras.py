"""Regenera todas las figuras y tablas del informe (requisito de la Sección 7.1).

Uso:
    python scripts/generar_figuras.py            # todos los hitos
    python scripts/generar_figuras.py --hito 1   # solo un hito

Todo lo que va al informe de un hito queda en una sola carpeta:
    resultados/hito1/figuras/   cada figura en PDF (vectorial, para LaTeX) y PNG (para mirar)
    resultados/hito1/tablas/    cada tabla en CSV (Excel) y .tex (con \\input{} en el informe)
    resultados/hito1/memoria/   memoria de cálculo paso a paso (Markdown + HTML)

Cada generador es una función que recibe la carpeta del hito (resultados/hitoN), devuelve la ruta
(o lista de rutas) que escribió y se registra con @figura(hito). Las funciones del Hito 1 llaman al generar() de cada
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
def t11_sal_solar(carpeta: Path) -> list[Path]:
    """T1.1d (C5): sal solar, Zavoico (2001) contra Frantz (2023), Bauer (2013) y Janz (1988), cada una en su rango."""
    from propiedades import figuras_propiedades
    return figuras_propiedades.generar(carpeta / "figuras")


@figura(1)
def t11_tabla_validacion(carpeta: Path) -> list[Path]:
    """T1.1 (validación obligatoria): contraste de C1-C7 con fuentes independientes."""
    from salidas import tablas_hito1
    return tablas_hito1.tabla_validacion(carpeta / "tablas")


@figura(1)
def t11_tabla_exergia(carpeta: Path) -> list[Path]:
    """T1.1f (C7): exergía física de los estados principales del ciclo de diseño."""
    from salidas import tablas_hito1
    return tablas_hito1.tabla_exergia(carpeta / "tablas")


@figura(1)
def t11_tabla_c6(carpeta: Path) -> list[Path]:
    """T1.1e (C6): tabla de alternativas de fluido para la bomba de calor."""
    sys.path.insert(0, str(RAIZ / "scripts"))
    import c6_comparacion_fluidos
    return c6_comparacion_fluidos.main(carpeta / "tablas")


@figura(1)
def t12_balance(carpeta: Path) -> list[Path]:
    """T1.2: reparto de entalpía entre calentadores, tornado de sensibilidad, esquema y T-s."""
    from ciclo import figuras_balance, figuras_planta
    return figuras_balance.generar(carpeta / "figuras") + figuras_planta.generar(carpeta / "figuras")


@figura(1)
def t12_tablas(carpeta: Path) -> list[Path]:
    """T1.2: punto de diseño y extracciones (cierre A, mando η_BP)."""
    from salidas import tablas_hito1
    return tablas_hito1.tabla_diseno(carpeta / "tablas")


@figura(1)
def t13_tabla_condensador(carpeta: Path) -> list[Path]:
    """T1.3: hipótesis A, B y C de calibración del condensador frente a las restricciones."""
    from salidas import tablas_hito1
    return tablas_hito1.tabla_condensador(carpeta / "tablas")


@figura(1)
def anexo_tabla_supuestos(carpeta: Path) -> list[Path]:
    """Anexo C: registro completo de supuestos, copiado de parametros/supuestos.toml."""
    from salidas import tablas_hito1
    return tablas_hito1.tabla_supuestos(carpeta / "tablas")


@figura(1)
def t14_turbina(carpeta: Path) -> list[Path]:
    """T1.4: capacidad de tragado (Stodola) y pérdida de escape del cuerpo BP."""
    from ciclo import figuras_turbina
    return figuras_turbina.generar(carpeta / "figuras")


@figura(1)
def t15_condensador_mar(carpeta: Path) -> list[Path]:
    """T1.5: presión de condensación vs carga y mar; restricciones de la turbina."""
    from ciclo import figuras_condensador
    return figuras_condensador.generar(carpeta / "figuras")


@figura(1)
def t16_curvas_carga(carpeta: Path) -> list[Path]:
    """T1.6: heat rate y potencia neta 40-105 %; tabla T1_6_curva_carga.csv (insumo del Hito 2)."""
    from ciclo import figuras_carga
    return figuras_carga.generar(carpeta / "figuras", carpeta / "tablas")


@figura(1)
def t17_memoria_calculo(carpeta: Path) -> list[Path]:
    """Memoria de cálculo: todo el cálculo del Hito 1 paso a paso (Markdown + HTML)."""
    from salidas import memoria_hito1
    return memoria_hito1.generar(carpeta / "memoria")


# --- Hito 2 ------------------------------------------------------------------
@figura(2)
def t2_esquema_planta(carpeta: Path) -> list[Path]:
    """Hito 2: esquema de la planta repotenciada con la configuración adoptada (nuevo vs reutilizado)."""
    from ciclo import figuras_esquema_h2
    return figuras_esquema_h2.generar(carpeta / "figuras")


@figura(2)
def t21_tension_central(carpeta: Path) -> list[Path]:
    """T2.1: alternativas frente a la tensión central (pinch del generador de vapor y restricciones)."""
    from ciclo import figuras_tension
    return figuras_tension.generar(carpeta / "figuras", carpeta / "tablas")


@figura(2)
def t22_sistema_carga(carpeta: Path) -> list[Path]:
    """T2.2: reparto bomba de calor / resistencias, COP vs Carnot y Lorenz, η_RT y su cascada."""
    from ciclo import figuras_rt
    return figuras_rt.generar(carpeta / "figuras", carpeta / "tablas")


@figura(2)
def t24_exergia(carpeta: Path) -> list[Path]:
    """T2.4: análisis exergético componente a componente y diagrama de Grassmann."""
    from ciclo import figuras_exergia
    return figuras_exergia.generar(carpeta / "figuras", carpeta / "tablas")


@figura(2)
def t25_evitable(carpeta: Path) -> list[Path]:
    """T2.5: destrucción evitable e inevitable de los tres equipos dominantes."""
    from ciclo import figuras_exergia
    return figuras_exergia.generar_evitable(carpeta / "figuras", carpeta / "tablas")


@figura(2)
def t26_operacion_anual(carpeta: Path) -> list[Path]:
    """T2.6: año con mar estacional y precios horarios de la barra más cercana (Lagunillas 220 kV); restricciones hora a hora."""
    from ciclo import figuras_operacion
    return figuras_operacion.generar(carpeta / "figuras", carpeta / "tablas")


# --- Hito 3 ------------------------------------------------------------------
@figura(3)
def t31_pinch(carpeta: Path) -> list[Path]:
    """T3.1: tabla de problema, curvas compuestas y gran compuesta; extracciones como servicios."""
    from integracion import figuras_pinch
    return figuras_pinch.generar(carpeta / "figuras", carpeta / "tablas")


@figura(3)
def t32_optimo_dT(carpeta: Path) -> list[Path]:
    """T3.2: ΔT mínimo óptimo del generador de vapor, área contra almacén de sal."""
    from integracion import figuras_optimo
    return figuras_optimo.generar(carpeta / "figuras", carpeta / "tablas")


@figura(3)
def t34_t36_modificaciones(carpeta: Path) -> list[Path]:
    """T3.4 y T3.6: colocación de la bomba de calor, principio más/menos y penalización del pliegue."""
    from integracion import figuras_modificaciones
    return figuras_modificaciones.generar(carpeta / "figuras", carpeta / "tablas")


@figura(3)
def t33_red(carpeta: Path) -> list[Path]:
    """T3.3: red de intercambiadores, diagrama de malla, evolución y operabilidad."""
    from integracion import figuras_red
    return figuras_red.generar(carpeta / "figuras", carpeta / "tablas")


@figura(3)
def t35_t37_rediseno(carpeta: Path) -> list[Path]:
    """T3.5 y T3.7: pinch exergético, contraste con la red diseñada y planta antes/después."""
    from integracion import figuras_rediseno
    return figuras_rediseno.generar(carpeta / "figuras", carpeta / "tablas")


# --- Ejecución ---------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--hito", type=int, choices=[1, 2, 3, 4])
    args = ap.parse_args()
    hitos = [args.hito] if args.hito else [1, 2, 3, 4]

    for h in hitos:
        carpeta = RAIZ / "resultados" / f"hito{h}"
        for sub in ("figuras", "tablas"):
            (carpeta / sub).mkdir(parents=True, exist_ok=True)
        for func in REGISTRO[h]:
            t0 = time.time()
            rutas = func(carpeta)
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
