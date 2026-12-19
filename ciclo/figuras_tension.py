"""Figuras y tabla de T2.1 (llamar generar() desde scripts/generar_figuras.py; tarda ~1,5 min).

h2_T2_1a_TQ_generador.png
    Arriba: diagrama T-Q del generador de vapor en el punto de descarga de diseño (alternativa R):
    la recta de la sal contra economizador, evaporador y sobrecalentador/recalentador en paralelo.
    Abajo: acercamiento a la zona del pinch (entrada del evaporador) para R y para las
    alternativas que lo cierran.
h2_T2_1b_alternativas.png
    Potencia neta del ciclo y margen frente a cada restricción, por alternativa (positivo = cumple),
    en una grilla de 2 × 3 con la clave de las alternativas en la sexta celda.
h2_T2_1c_mapa_temperaturas.png
    Pinch del generador de vapor y humedad de escape en función de T de vapor vivo y de recalentado,
    con el caudal de descarga de diseño: muestra que la humedad no es la restricción que manda.
h2_T2_1_alternativas.csv / .tex
    Tabla completa de las alternativas.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from almacenamiento import generador_vapor as GV  # noqa: E402
from ciclo import condensador_planta as CP  # noqa: E402
from ciclo import fuera_diseno as F  # noqa: E402
from ciclo import tension_central as TC  # noqa: E402
from parametros import dato  # noqa: E402
from salidas.figuras import ANCHO_INFORME_IN, estilo_informe, guardar, leyenda  # noqa: E402

K0 = 273.15
GRIS_TXT, GRIS_GRID = "#555555", "#e3e3e3"
COL_SAL = "#d1495b"
COL_AGUA = {"economizador": "#4f9bd9", "evaporador": "#1f5fa8", "sobrecalentador": "#2a9d8f",
            "recalentador": "#e9a03b"}
COL_ALT = {"R": "#7a7a7a", "P": "#257de0", "TV": "#2a9d8f", "TT": "#8e6bbf", "X1": "#f47230", "S": "#d1495b"}


def _estilo(ax):
    ax.grid(color=GRIS_GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=GRIS_TXT)


def _curvas_TQ(g: GV.PerfilGV):
    """Curvas (Q [MW], T [°C]) de la sal y de cada sección del agua, Q acumulado desde el lado frío.

    SH y RH están en paralelo sobre la misma sal: cada rama se dibuja escalada al ancho total de la
    sección caliente (la sal de cada rama recorre la misma recta T_mezcla -> T_caliente)."""
    s = g.secciones
    Q_eco, Q_eva = s["economizador"].Q, s["evaporador"].Q
    Q_cal = s["sobrecalentador"].Q + s["recalentador"].Q
    agua = {}
    for nombre, x0, ancho in (("economizador", 0.0, Q_eco), ("evaporador", Q_eco, Q_eva),
                              ("sobrecalentador", Q_eco + Q_eva, Q_cal), ("recalentador", Q_eco + Q_eva, Q_cal)):
        sec = s[nombre]
        agua[nombre] = ([(x0 + q / sec.Q * ancho) / 1e6 for q, _, _ in sec.perfil],
                        [Tw - K0 for _, Tw, _ in sec.perfil])
    Q_tot = Q_eco + Q_eva + Q_cal
    q_sal = np.linspace(0.0, Q_tot, 200)
    T_sal = [GV.T_sal_desde_dh(g.T_fria, q / g.m_sal) - K0 for q in q_sal]
    return (q_sal / 1e6, T_sal), agua


def figura_TQ(evals: list[TC.Evaluacion], carpeta: Path) -> Path:
    R = next(e for e in evals if e.alt.clave == "R")
    fig, ax = plt.subplots(2, 1, figsize=(ANCHO_INFORME_IN, 8.4))
    (qs, Ts), agua = _curvas_TQ(R.gv)
    ax[0].plot(qs, Ts, color=COL_SAL, lw=2.2, label="sal solar (565 → 300 °C)")
    for nombre, (q, T) in agua.items():
        ax[0].plot(q, T, color=COL_AGUA[nombre], lw=2, label=nombre)
    g = R.gv
    Q_pin = g.secciones["economizador"].Q / 1e6
    ax[0].annotate(f"pinch {g.dT_minimo:.1f} K".replace(".", ","), xy=(Q_pin, g.T_sat - K0),
                   xytext=(Q_pin + 90, g.T_sat - K0 - 55), fontsize=8.5, color=GRIS_TXT,
                   arrowprops=dict(arrowstyle="->", color=GRIS_TXT, lw=0.8))
    ax[0].set_xlabel("Calor transferido desde el lado frío [MW]")
    ax[0].set_ylabel("Temperatura [°C]")
    ax[0].set_title(f"Generador de vapor, alternativa R ({R.alt.m_frac:.1%} de admisión)".replace(".", ","))
    _estilo(ax[0])
    leyenda(ax[0])

    # Derecha: diferencia sal - agua a lo largo del economizador y el evaporador, por alternativa.
    # El mínimo de cada curva es su pinch; el Q se normaliza porque cada alternativa tiene otro total.
    for e in evals:
        s = e.gv.secciones
        Qt = e.gv.Q_total
        x, dT = [], []
        for nombre, x0 in (("economizador", 0.0), ("evaporador", s["economizador"].Q)):
            for q, Tw, Ts in s[nombre].perfil:
                x.append((x0 + q) / Qt * 100)
                dT.append(Ts - Tw)
        ax[1].plot(x, dT, color=COL_ALT[e.alt.clave], lw=1.8, label=f"{e.alt.clave}: {e.alt.nombre}")
    ax[1].axhline(GV.dT_min(), color="#333333", lw=1, ls=":")
    ax[1].text(54, GV.dT_min() + 1.0, "ΔT_mín exigido = 10 K", fontsize=8, color=GRIS_TXT, ha="right")
    ax[1].set_xlim(0, 55)
    ax[1].set_ylim(0, 60)
    ax[1].set_xlabel("Calor transferido desde el lado frío [% del total]")
    ax[1].set_ylabel("T sal − T agua [K]")
    ax[1].set_title("Economizador y evaporador: el mínimo es el pinch")
    _estilo(ax[1])
    leyenda(ax[1], ncol=2)
    ruta = carpeta / "h2_T2_1a_TQ_generador.png"
    guardar(fig, ruta, dpi=200)
    plt.close(fig)
    return ruta


def figura_alternativas(evals: list[TC.Evaluacion], carpeta: Path) -> Path:
    """Grilla 2 × 3: potencia y cuatro márgenes por alternativa; la sexta celda es la clave.

    En una sola fila, cinco paneles a ancho de página dejaban la letra en ~4 pt. En dos filas cada
    panel tiene ~1/3 del ancho y los nombres largos de las alternativas van una sola vez, en la clave.
    """
    filas = [TC.fila(e) for e in evals]
    claves = [f["clave"] for f in filas]
    paneles = [("P_neta_MW", 1.0, "Potencia neta del ciclo [MW]\nsin bombas de sal, mar 13,5 °C", None),
               ("mg_pinch", 1.0, "Margen pinch GV [K]\nexigido ΔT_mín = 10 K", 0.0),
               ("mg_dT", 1.0, "Margen ΔT mar [K]\npeor mar", 0.0),
               ("mg_Vmax", 100.0, "Margen V escape máx [p.p.]\npeor mar: 11 °C", 0.0),
               ("mg_hum", 100.0, "Margen humedad [p.p.]\npeor mar", 0.0)]
    fig, axs = plt.subplots(2, 3, figsize=(ANCHO_INFORME_IN, 5.6))
    ax = axs.ravel()
    y = np.arange(len(claves))[::-1]
    for a, (k, esc, titulo, cero) in zip(ax, paneles):
        v = [f[k] * esc for f in filas]
        a.barh(y, v, color=[COL_ALT[c] for c in claves], height=0.6)
        if cero is not None:
            a.axvline(0.0, color="#333333", lw=1)
        for yi, vi in zip(y, v):
            dec = 1 if abs(vi) >= 1 else 2
            vi_txt = 0.0 if abs(vi) < 0.5 * 10 ** -dec else vi   # sin "-0,00" (tolerancia de la bisección)
            txt = f"{vi_txt:.{dec}f}".replace(".", ",")
            a.text(vi, yi, f" {txt}" if vi_txt >= 0 else f"{txt} ", va="center",
                   ha="left" if vi_txt >= 0 else "right", fontsize=8, color=GRIS_TXT)
        if cero is not None:
            lo, hi = min(min(v), 0.0), max(max(v), 0.0)
            pad = 0.45 * (hi - lo)
            a.set_xlim(lo - (pad if lo < 0 else 0.0), hi + (pad if hi > 0 else 0.0))
        else:
            a.set_xlim(min(v) - 10, max(v) + 0.3 * (max(v) - min(v)))
        a.set_title(titulo)
        a.set_yticks(y)
        a.set_yticklabels(claves)
        a.tick_params(axis="x", labelsize=8)
        _estilo(a)
    # Sexta celda: clave de las alternativas (nombre completo una sola vez, con su color).
    ax[5].axis("off")
    ax[5].set_title("Alternativas")
    for i, f in enumerate(filas):
        yy = 1.0 - (i + 0.5) / len(filas)
        ax[5].add_patch(plt.Rectangle((0.0, yy - 0.04), 0.07, 0.08, color=COL_ALT[f["clave"]],
                                      transform=ax[5].transAxes, clip_on=False))
        ax[5].text(0.11, yy, f"{f['clave']}: {f['nombre']}", transform=ax[5].transAxes, va="center",
                   fontsize=8, color="#333333")
    fig.set_layout_engine("constrained")
    ruta = carpeta / "h2_T2_1b_alternativas.png"
    guardar(fig, ruta, dpi=200)
    plt.close(fig)
    return ruta


def figura_mapa(ref, cond, carpeta: Path, n: int = 9) -> Path:
    m0 = TC.supuesto("descarga", "caudal_admision_frac")
    Tv = np.linspace(420.0, 538.0, n)
    Tr = np.linspace(440.0, 538.0, n)
    pinch = np.zeros((n, n))
    hum = np.zeros((n, n))
    for i, tr in enumerate(Tr):
        for j, tv in enumerate(Tv):
            e = TC.evaluar(ref, cond, TC.Alternativa("", "", "", m0, tv + K0, tr + K0), todos_los_mares=False)
            pinch[i, j] = e.gv.dT_minimo
            hum[i, j] = e.t.humedad_escape * 100
    fig, ax = plt.subplots(1, 1, figsize=(6.4, 5.0))
    cs = ax.contour(Tv, Tr, pinch, levels=np.arange(4, 21, 2), colors=COL_SAL, linewidths=1.2)
    ax.clabel(cs, fmt=lambda v: f"{v:.0f} K", fontsize=8)
    ch = ax.contour(Tv, Tr, hum, levels=np.arange(8.0, 12.1, 0.5), colors="#1f5fa8", linewidths=1.0,
                    linestyles="--")
    ax.clabel(ch, fmt=lambda v: f"{v:.1f} %".replace(".", ","), fontsize=8)
    ax.contourf(Tv, Tr, pinch, levels=[pinch.min() - 1, GV.dT_min()], colors=["#f4c7cd"], alpha=0.6)
    ax.plot([], [], color=COL_SAL, lw=1.2, label="pinch del generador de vapor [K]")
    ax.plot([], [], color="#1f5fa8", lw=1.0, ls="--", label="humedad de escape, mar 13,5 °C [%]")
    ax.fill_between([], [], color="#f4c7cd", label="pinch < 10 K (no cumple)")
    ax.plot(538, 538, "o", color="#333333", ms=6, label="diseño 538/538 °C", clip_on=False, zorder=5)
    ax.set_xlabel("T de vapor vivo [°C]")
    ax.set_ylabel("T de recalentado [°C]")
    ax.set_title(f"Admisión {m0:.1%}, presión deslizante, almacén bajo operando".replace(".", ","))
    _estilo(ax)
    leyenda(ax, ncol=2)
    ruta = carpeta / "h2_T2_1c_mapa_temperaturas.png"
    guardar(fig, ruta, dpi=200)
    plt.close(fig)
    return ruta


def generar(carpeta: Path, carpeta_tablas: Path | None = None) -> list[Path]:
    carpeta.mkdir(parents=True, exist_ok=True)
    cfg, _ = F.config_diseno()
    ref = F.calibrar_diseno(cfg)
    cond = CP.calibrar_condensador(ref)
    evals = TC.evaluar_todas(ref, cond)
    tablas = TC.guardar_tabla(evals, carpeta_tablas or carpeta.parent / "tablas")
    with estilo_informe():
        figs = [figura_TQ(evals, carpeta), figura_alternativas(evals, carpeta), figura_mapa(ref, cond, carpeta)]
    return figs + tablas
