"""Figuras de T1.4: capacidad de tragado y pérdida de escape (llamar generar() desde
scripts/generar_figuras.py).

h1_T1_4a_tragado.png
    Izquierda: elipse de Stodola universal. Dividiendo la ley por el diseño, el caudal VOLUMÉTRICO
    de entrada de cada grupo, normalizado con sqrt(p·v), es φ = sqrt(1 - r²), con r = p_out/p_in.
    Todos los grupos caen sobre la misma curva. Los grupos intermedios casi no se mueven (su r casi
    no cambia con la carga); solo la última rueda recorre la elipse, porque el condensador no
    sigue al caudal.
    Derecha: presión de entrada de cada grupo frente al caudal de admisión: rectas casi
    proporcionales (cono de Stodola). La de la admisión es la presión de caldera en presión deslizante.
h1_T1_4b_perdida_escape.png
    Izquierda: curva de pérdida de escape (SCC escalada) en función del flujo volumétrico de escape,
    con los puntos de operación 40-105 % y la banda permitida 35-115 %.
    Derecha: comparación de las dos configuraciones BP y la incertidumbre de la curva de referencia.
h1_T1_4a_tragado_cuerpo.png, h1_T1_4b_perdida_escape_cuerpo.png
    Solo el panel izquierdo de cada una, a tamaño de media columna, para el cuerpo del informe
    (límite de 6 páginas). Las figuras de dos paneles quedan para el Anexo B.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ciclo import fuera_diseno as F  # noqa: E402
from ciclo.turbina import EscapeBP  # noqa: E402
from parametros import dato  # noqa: E402
from salidas.figuras import guardar, leyenda  # noqa: E402

# Paleta categórica validada (skill dataviz, palette.md), en orden fijo
C1, C2, C3, C4 = "#257de0", "#f47230", "#00b894", "#f2a600"
GRIS_TXT, GRIS_GRID = "#555555", "#e3e3e3"
FAMILIAS = {"AP (AP1, AP2)": (("AP1", "AP2"), C1), "MP (MP1, MP2)": (("MP1", "MP2"), C2),
            "BP intermedios (BP1-BP3)": (("BP1", "BP2", "BP3"), C3), "Última rueda (BP4)": (("BP4",), C4)}
ENTRADA = {"AP1": "adm", "AP2": "E1", "MP1": "rh", "MP2": "E3", "BP1": "E4", "BP2": "E5", "BP3": "E6", "BP4": "E7"}
SALIDA = {"AP1": "E1", "AP2": "crh", "MP1": "E3", "MP2": "E4", "BP1": "E5", "BP2": "E6", "BP3": "E7", "BP4": "cond"}
CARGAS = np.round(np.arange(0.40, 1.0501, 0.05), 3)


def _estilo(ax):
    ax.grid(color=GRIS_GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=GRIS_TXT)


def _p_in(pt, g):
    return pt.estados[ENTRADA[g]].p


def barrido(ref, modo="deslizante"):
    return [F.resolver_fuera_diseno(ref, m, modo) for m in CARGAS]


# Tamaño de las versiones de un panel para el cuerpo del informe: a media columna (0,49 del ancho de
# línea, ~8 cm) la letra queda a ~55 % si se reduce una figura de 11,5 in; con 5,2 in queda a ~60 %
# de 9-10 pt, legible. Las versiones de dos paneles se mantienen para el anexo.
TAMANO_UN_PANEL = (5.2, 4.6)


def figura_tragado(ref, puntos, ruta: Path, solo_elipse: bool = False):
    """Figura T1.4a. solo_elipse=True dibuja solo el panel izquierdo (versión para el cuerpo)."""
    d = ref.diseno
    if solo_elipse:
        fig, ax0 = plt.subplots(figsize=TAMANO_UN_PANEL)
        ax = [ax0]
    else:
        fig, ax = plt.subplots(1, 2, figsize=(11.5, 4.6))
    r = np.linspace(0, 1, 300)
    ax[0].plot(r, np.sqrt(1 - r**2), color="#9c9c9c", lw=1.5, zorder=1)
    ax[0].text(0.05, 0.86, "φ = √(1 − r²)", color=GRIS_TXT, fontsize=9)
    for nombre, (grupos, col) in FAMILIAS.items():
        for i, g in enumerate(grupos):
            rr, ff = [], []
            for pt in puntos:
                e = pt.estados[ENTRADA[g]]
                V_in = pt.m_grupo[g] * e.v
                G = ref.grupos[g]
                rr.append(pt.p[SALIDA[g]] / e.p)
                ff.append(V_in / (G.K * np.sqrt(e.p * e.v)))
            ax[0].plot(rr, ff, "o", ms=5, color=col, mec="white", mew=1.0, zorder=3,
                       label=nombre if i == 0 else None)
    e7 = [pt.p["cond"] / pt.estados["E7"].p for pt in puntos]
    ax[0].annotate("última rueda: 40 % → 105 %", xy=(e7[0], np.sqrt(1 - e7[0] ** 2)), xytext=(0.30, 0.45),
                   fontsize=8.5, color=GRIS_TXT, arrowprops=dict(arrowstyle="->", color=GRIS_TXT, lw=0.8))
    ax[0].set_xlabel("Razón de presiones del grupo  r = p_salida / p_entrada")
    ax[0].set_ylabel("Caudal volumétrico de entrada normalizado\nφ = ṁ·v_in / (K·√(p_in·v_in))")
    ax[0].set_title("Capacidad de tragado: elipse de Stodola (40-105 %)", fontsize=10)
    ax[0].set_xlim(0, 1)
    ax[0].set_ylim(0, 1.05)
    leyenda(ax[0])
    _estilo(ax[0])
    if solo_elipse:
        fig.tight_layout()
        guardar(fig, ruta, dpi=200)
        plt.close(fig)
        return

    x = [pt.m_vivo / d.m_vivo * 100 for pt in puntos]
    for nombre, (grupos, col) in FAMILIAS.items():
        g = grupos[0]
        ax[1].plot(x, [_p_in(pt, g) / _p_in(d, g) * 100 for pt in puntos], "-o", ms=4, lw=2, color=col,
                   label=f"entrada {g}" + (" (= presión de caldera)" if g == "AP1" else ""))
    ax[1].plot([40, 105], [40, 105], ls=":", color="#9c9c9c", lw=1)
    ax[1].text(88, 80, "proporcional", color=GRIS_TXT, fontsize=8)
    ax[1].set_xlabel("Caudal de admisión [% del diseño]")
    ax[1].set_ylabel("Presión de entrada del grupo [% del diseño]")
    ax[1].set_title("Presiones frente al caudal (presión deslizante, p_cond fija)", fontsize=10)
    leyenda(ax[1])
    _estilo(ax[1])
    fig.tight_layout()
    guardar(fig, ruta, dpi=200)
    plt.close(fig)


def figura_escape(ref, puntos, ruta: Path, refs_opciones: dict | None = None):
    """Figura T1.4b. Sin refs_opciones dibuja solo el panel izquierdo (versión para el cuerpo)."""
    d = ref.diseno
    lo = dato("unidad", "restricciones", "flujo_vol_escape_min_frac")
    hi = dato("unidad", "restricciones", "flujo_vol_escape_max_frac")
    if refs_opciones is None:
        fig, ax0 = plt.subplots(figsize=TAMANO_UN_PANEL)
        ax = [ax0]
    else:
        fig, ax = plt.subplots(1, 2, figsize=(11.5, 4.6))
    f = np.linspace(0.30, 1.20, 300)
    esc = ref.par.escape
    ax[0].plot(f * 100, [esc.perdida(x * d.V_an) / 1e3 for x in f], color=C1, lw=2, label="curva SCC escalada")
    fv = [pt.V_escape / d.V_escape * 100 for pt in puntos]
    ax[0].plot(fv, [pt.EL / 1e3 for pt in puntos], "o", ms=6, color=C1, mec="white", mew=1.2,
               label="operación 40-105 % (deslizante, 5 kPa)")
    ax[0].annotate("40 %", (fv[0], puntos[0].EL / 1e3), xytext=(6, 6), textcoords="offset points", fontsize=8)
    ax[0].annotate("105 %", (fv[-1], puntos[-1].EL / 1e3), xytext=(-34, 6), textcoords="offset points", fontsize=8)
    for a in ax:
        a.axvspan(25, lo * 100, color="#bbbbbb", alpha=0.35, lw=0)
        a.axvspan(hi * 100, 125, color="#bbbbbb", alpha=0.35, lw=0)
        a.set_xlim(28, 122)
        a.set_xlabel("Flujo volumétrico de escape [% del diseño]")
        a.set_ylabel("Pérdida de escape EL [kJ/kg]")
        _estilo(a)
    # Rótulo abajo en la banda gris: arriba pasa la curva (la pérdida es máxima a bajo caudal).
    # Vertical para que quepa en la banda angosta sin salirse de ella.
    ax[0].text(31.5, 0.03, "fuera de límite", fontsize=7.5, color=GRIS_TXT, ha="center", va="bottom",
               rotation=90, transform=ax[0].get_xaxis_transform())
    ax[0].set_title(f"Configuración en uso: {esc.n_flujos} flujos, álabe {esc.largo_alabe:.2f} m, "
                    f"V_an diseño {d.V_an:.0f} m/s".replace(".", ","), fontsize=10)
    leyenda(ax[0])
    if refs_opciones is None:
        fig.tight_layout()
        guardar(fig, ruta, dpi=200)
        plt.close(fig)
        return

    cols = [C1, C2]
    for (nombre, r_op), col in zip(refs_opciones.items(), cols):
        e = r_op.par.escape
        V0 = r_op.diseno.V_an
        ax[1].plot(f * 100, [e.perdida(x * V0) / 1e3 for x in f], color=col, lw=2, label=nombre)
        alt = EscapeBP(e.n_flujos, e.area_por_flujo, e.largo_alabe, e.rpm, "38in_1800rpm_abajo")
        ax[1].plot(f * 100, [alt.perdida(x * V0) / 1e3 for x in f], color=col, lw=1.2, ls="--", alpha=0.8)
    ax[1].plot([], [], color="#777777", ls="--", lw=1.2, label="misma geometría, curva de 38 in / 1800 rpm escalada")
    ax[1].set_title("Opciones de configuración e incertidumbre de la curva", fontsize=10)
    leyenda(ax[1])
    fig.tight_layout()
    guardar(fig, ruta, dpi=200)
    plt.close(fig)


def generar(carpeta: Path) -> list[Path]:
    carpeta.mkdir(parents=True, exist_ok=True)
    cfg, _ = F.config_diseno()
    ref = F.calibrar_diseno(cfg)
    puntos = barrido(ref)
    refs = {f"Opción {k}: {F.ParamTurbina.desde_parametros(k).escape.n_flujos} flujos, álabe "
            f"{F.ParamTurbina.desde_parametros(k).escape.largo_alabe:.2f} m".replace(".", ","):
            F.calibrar_diseno(cfg, F.ParamTurbina.desde_parametros(k)) for k in (1, 2)}
    a, b = carpeta / "h1_T1_4a_tragado.png", carpeta / "h1_T1_4b_perdida_escape.png"
    figura_tragado(ref, puntos, a)
    figura_escape(ref, puntos, b, refs)
    # Versiones de un panel para el cuerpo del informe (las de dos paneles van al Anexo B)
    ac, bc = carpeta / "h1_T1_4a_tragado_cuerpo.png", carpeta / "h1_T1_4b_perdida_escape_cuerpo.png"
    figura_tragado(ref, puntos, ac, solo_elipse=True)
    figura_escape(ref, puntos, bc)
    return [a, b, ac, bc]


if __name__ == "__main__":
    for p in generar(Path("resultados") / "hito1" / "figuras"):
        print(p)
