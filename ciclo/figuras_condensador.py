"""Figuras de T1.5 (llamar generar() desde scripts/generar_figuras.py).

h1_T1_5a_presion_condensacion.png
    Izquierda: p_cond en función de la temperatura del mar (rango estacional de la Tabla 1), una
    curva por carga. Derecha: p_cond en función del flujo másico de vapor de escape BP, una curva
    por temperatura de mar. Ambas con la turbina acoplada (cada punto es un balance completo).
h1_T1_5b_restricciones.png
    Márgenes frente a la carga: flujo volumétrico de escape (límite 115 %) y salto del agua de mar
    (límite 8 K), para las tres temperaturas de mar. Responde "qué restricción se activa primero".
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ciclo import condensador_planta as CP  # noqa: E402
from ciclo import fuera_diseno as F  # noqa: E402
from parametros import dato  # noqa: E402
from salidas.figuras import guardar  # noqa: E402

K0 = 273.15
AZULES = ["#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]  # rampa secuencial (dataviz)
CAT = ["#257de0", "#f47230", "#00b894"]                                    # categórica, orden fijo
GRIS_TXT, GRIS_GRID = "#555555", "#e3e3e3"
CARGAS = (0.40, 0.55, 0.70, 0.85, 1.00, 1.05)


def _estilo(ax):
    ax.grid(color=GRIS_GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=GRIS_TXT)


def _mares():
    return [dato("unidad", "agua_mar", k) for k in ("T_min_C", "T_media_C", "T_max_C")]


def figura_presion(ref, cond, ruta: Path):
    T_min, _, T_max = _mares()
    Ts = np.linspace(T_min, T_max, 7)
    fig, ax = plt.subplots(1, 2, figsize=(11.5, 4.6))
    for m, col in zip(CARGAS, AZULES):
        p = [CP.resolver_con_mar(ref, cond, m, T + K0).p_cond / 1e3 for T in Ts]
        ax[0].plot(Ts, p, "-o", ms=3.5, lw=2, color=col)
        ax[0].annotate(f"{m:.0%}".replace(".", ","), (Ts[-1], p[-1]), xytext=(5, -3),
                       textcoords="offset points", fontsize=8, color=GRIS_TXT)
    ax[0].plot([dato("unidad", "agua_mar", "T_media_C")], [ref.diseno.p["cond"] / 1e3], "s", ms=8,
               mfc="none", mec="black", label="diseño (5 kPa, 13,5 °C, 100 %)")
    ax[0].set_xlabel("Temperatura de captación del agua de mar [°C]")
    ax[0].set_ylabel("Presión de condensación [kPa]")
    ax[0].set_title("p_cond vs temperatura del mar (rótulo = caudal de admisión)", fontsize=10)
    ax[0].set_xlim(T_min - 0.3, T_max + 1.0)
    ax[0].legend(fontsize=8, frameon=False, loc="upper left")
    _estilo(ax[0])

    cargas = np.linspace(0.40, 1.05, 9)
    for T, col in zip(_mares(), CAT):
        pts = [CP.resolver_con_mar(ref, cond, m, T + K0) for m in cargas]
        ax[1].plot([pp.turbina.m_grupo["BP4"] for pp in pts], [pp.p_cond / 1e3 for pp in pts], "-o", ms=3.5,
                   lw=2, color=col, label=f"mar {T:.1f} °C".replace(".", ","))
    ax[1].set_xlabel("Flujo de vapor de escape BP (última rueda) [kg/s]")
    ax[1].set_ylabel("Presión de condensación [kPa]")
    ax[1].set_title("p_cond vs flujo de escape (40-105 % de admisión, deslizante)", fontsize=10)
    ax[1].legend(fontsize=8, frameon=False)
    _estilo(ax[1])
    fig.tight_layout()
    guardar(fig, ruta, dpi=200)
    plt.close(fig)


def figura_restricciones(ref, cond, ruta: Path):
    cargas = np.linspace(0.40, 1.05, 14)
    V0 = ref.diseno.V_escape
    fig, ax = plt.subplots(1, 2, figsize=(11.5, 4.4))
    for T, col in zip(_mares(), CAT):
        pts = [CP.resolver_con_mar(ref, cond, m, T + K0) for m in cargas]
        lab = f"mar {T:.1f} °C".replace(".", ",")
        ax[0].plot(cargas * 100, [pp.turbina.V_escape / V0 * 100 for pp in pts], "-o", ms=3.5, lw=2, color=col, label=lab)
        ax[1].plot(cargas * 100, [pp.dT_mar for pp in pts], "-o", ms=3.5, lw=2, color=col, label=lab)
    vmax = dato("unidad", "restricciones", "flujo_vol_escape_max_frac") * 100
    dmax = dato("unidad", "restricciones", "dT_agua_mar_max_K")
    ax[0].axhline(vmax, color="#c62828", lw=1.2, ls="--")
    ax[0].text(41, vmax + 1, "límite +15 %", color="#c62828", fontsize=8)
    ax[1].axhline(dmax, color="#c62828", lw=1.2, ls="--")
    ax[1].text(41, dmax + 0.1, "límite 8 K", color="#c62828", fontsize=8)
    ax[0].set_ylabel("Flujo volumétrico de escape [% del diseño]")
    ax[1].set_ylabel("Salto del agua de mar ΔT [K]")
    ax[0].set_title("Flujo volumétrico de escape: máximo a carga intermedia", fontsize=10)
    ax[1].set_title("Salto del agua de mar (caudal fijo)", fontsize=10)
    for a in ax:
        a.set_xlabel("Caudal de admisión [% del diseño]")
        a.legend(fontsize=8, frameon=False, loc="lower right")
        _estilo(a)
    fig.tight_layout()
    guardar(fig, ruta, dpi=200)
    plt.close(fig)


def generar(carpeta: Path) -> list[Path]:
    carpeta.mkdir(parents=True, exist_ok=True)
    cfg, _ = F.config_diseno()
    ref = F.calibrar_diseno(cfg)
    cond = CP.calibrar_condensador(ref)
    a, b = carpeta / "h1_T1_5a_presion_condensacion.png", carpeta / "h1_T1_5b_restricciones.png"
    figura_presion(ref, cond, a)
    figura_restricciones(ref, cond, b)
    return [a, b]
