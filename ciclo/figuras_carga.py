"""Figura y tabla de T1.6 (llamar generar() desde scripts/generar_figuras.py; tarda ~1 min).

h1_T1_6_heat_rate_potencia.png
    Izquierda: heat rate neto (base PCS, caldera original) frente a la carga, deslizante vs
    estrangulamiento con mar a 13,5 °C; banda gris = presión deslizante entre mar a 11 y 16,5 °C.
    Derecha: potencia neta frente a la carga, mismos casos.
datos/procesados/T1_6_curva_carga.csv
    Tabla completa (3 temperaturas de mar × 2 modos × 14 cargas): insumo del Hito 2.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ciclo import condensador_planta as CP  # noqa: E402
from ciclo import curvas_carga as CC  # noqa: E402
from ciclo import fuera_diseno as F  # noqa: E402
from parametros import dato  # noqa: E402
from salidas.figuras import guardar  # noqa: E402

K0 = 273.15
COL = {"deslizante": "#257de0", "estrangulamiento": "#f47230"}
GRIS_TXT, GRIS_GRID = "#555555", "#e3e3e3"


def _estilo(ax):
    ax.grid(color=GRIS_GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=GRIS_TXT)


def generar(carpeta: Path, carpeta_datos: Path | None = None) -> list[Path]:
    carpeta.mkdir(parents=True, exist_ok=True)
    cfg, _ = F.config_diseno()
    ref = F.calibrar_diseno(cfg)
    cond = CP.calibrar_condensador(ref)
    mares = {k: dato("unidad", "agua_mar", k) for k in ("T_min_C", "T_media_C", "T_max_C")}
    filas = []
    for T in mares.values():
        filas += CC.curva(ref, cond, T + K0)
    csv = CC.guardar_csv(filas, (carpeta_datos or carpeta.parent / "datos" / "procesados") / "T1_6_curva_carga.csv")

    sel = lambda modo, T: [f for f in filas if f.modo == modo and abs(f.T_mar_C - T) < 1e-9]  # noqa: E731
    fig, ax = plt.subplots(1, 2, figsize=(11.5, 4.6))
    T_med = mares["T_media_C"]
    a, b = sel("deslizante", mares["T_min_C"]), sel("deslizante", mares["T_max_C"])
    for i, (var, ylab) in enumerate((("HR_neto_kJ_kWh", "Heat rate neto [kJ/kWh] (PCS)"),
                                     ("P_neta_MW", "Potencia neta [MW]"))):
        x = [f.carga_frac * 100 for f in a]
        ax[i].fill_between(x, [getattr(f, var) for f in a], [getattr(f, var) for f in b], color="#cccccc",
                           alpha=0.5, lw=0, label="deslizante, mar 11 a 16,5 °C")
        for modo in F.MODOS:
            s = sel(modo, T_med)
            ax[i].plot([f.carga_frac * 100 for f in s], [getattr(f, var) for f in s], "-o", ms=4, lw=2,
                       color=COL[modo], label=f"{modo}, mar {T_med:.1f} °C".replace(".", ","))
        ax[i].set_xlabel("Caudal de admisión [% del diseño]")
        ax[i].set_ylabel(ylab)
        _estilo(ax[i])
    ax[0].axhline(dato("unidad", "diseno", "heat_rate_neto_kJ_kWh"), color="#9c9c9c", ls=":", lw=1)
    ax[0].text(41, dato("unidad", "diseno", "heat_rate_neto_kJ_kWh") - 60, "garantizado 9600", fontsize=8, color=GRIS_TXT)
    ax[0].set_title("Heat rate neto (caldera original, consumos 50 % fijos)", fontsize=10)
    ax[1].set_title("Potencia neta", fontsize=10)
    ax[0].legend(fontsize=8, frameon=False)
    fig.tight_layout()
    ruta = carpeta / "h1_T1_6_heat_rate_potencia.png"
    guardar(fig, ruta, dpi=200)
    plt.close(fig)
    return [ruta, csv]
