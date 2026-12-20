"""Figuras y tabla de T2.2 (llamar generar() desde scripts/generar_figuras.py; tarda ~30 s).

h2_T2_2a_cascada_eta_RT.png
    Cascada de energía de un ciclo sin bomba de calor: de 100 MWh eléctricos de carga a lo que
    vuelve a la red. Muestra qué término limita η_RT (el calor rechazado por el ciclo de vapor).
h2_T2_2b_COP.png
    COP real de la bomba de calor en cascada frente a Carnot y Lorenz, en función de la temperatura
    fría del almacén bajo (sumidero T_fría -> 200 °C, fuente mar 13,5 -> 8,5 °C).
h2_T2_2_repartos.csv / .tex
    Los tres repartos: η_RT, energía de carga y descarga, horas de carga a 150 MWe, COP, inventarios.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from almacenamiento import bomba_calor as BC  # noqa: E402
from ciclo import carga as C  # noqa: E402
from ciclo import condensador_planta as CP  # noqa: E402
from ciclo import curvas_carga as CC  # noqa: E402
from ciclo import fuera_diseno as F  # noqa: E402
from parametros import dato, supuesto  # noqa: E402
from salidas.figuras import ANCHO_INFORME_IN, estilo_informe, guardar, leyenda  # noqa: E402
from salidas.tablas import Columna, escribir_ambas  # noqa: E402

K0 = 273.15
MWH = 3.6e9
GRIS_TXT, GRIS_GRID = "#555555", "#e3e3e3"
NOMBRE = {"ninguno": "Todo resistivo", "precal_CAP3": "BC solo antes del CAP3", "C8": "BC configuración C8"}


def _estilo(ax):
    ax.grid(color=GRIS_GRID, lw=0.8, axis="y")
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=GRIS_TXT)


def pasos_cascada(c: C.CicloRT, ref) -> list[tuple[str, float]]:
    """Pasos (etiqueta, MWh por cada 100 MWh de carga) para el reparto sin bomba de calor."""
    esc = 100.0 / c.E_carga
    t = c.t_desc
    P_bruta = c.P_neta + CC.consumos(ref.cfg, c.m_frac)
    perd_res = c.E_res * (1 - dato("consorcio_a", "resistencia", "eficiencia"))
    return [("Carga\neléctrica", 100.0),
            ("Resisten-\ncias\n(1 %)", -perd_res * esc),
            ("Pérdidas\ntanques\n(24 h)", -c.E_perd_tanques * esc),
            ("Bombas\nde sal\n(carga)", -c.E_bomba_sal_carga * esc),
            ("Calor\nrechazado\npor el\nciclo", -(c.Q_sal - P_bruta) * t * esc),
            ("Consumos\npropios", -CC.consumos(ref.cfg, c.m_frac) * t * esc),
            ("Bombas\nde sal\n(descarga)", -c.W_bomba_sal_desc * t * esc)]


def figura_cascada(c: C.CicloRT, ref, carpeta: Path) -> Path:
    pasos = pasos_cascada(c, ref)
    fig, ax = plt.subplots(figsize=(ANCHO_INFORME_IN, 4.2))
    nivel = 0.0
    for i, (lbl, v) in enumerate(pasos):
        base = nivel if v < 0 else 0.0
        color = "#257de0" if i == 0 else ("#d1495b" if abs(v) > 10 else "#f0a24a")
        ax.bar(i, abs(v), bottom=base + (v if v < 0 else 0), color=color, width=0.6)
        ax.text(i, (v + 1.5) if i == 0 else base + 1.5, f"{v:+.1f}".replace(".", ",") if i else "100",
                ha="center", fontsize=8, color=GRIS_TXT)
        nivel += v
    ax.bar(len(pasos), nivel, color="#2a9d8f", width=0.6)
    ax.text(len(pasos), nivel + 1.5, f"{nivel:.1f}".replace(".", ","), ha="center", fontsize=9.5, color="#2a9d8f",
            fontweight="bold")
    ax.set_xticks(range(len(pasos) + 1))
    ax.set_xticklabels([p[0] for p in pasos] + ["Vuelve a\nla red\n(η_RT)"], fontsize=8)
    ax.set_ylabel("MWh por cada 100 MWh de carga")
    Tm = c.T_media_sal
    ax.set_title(f"Todo resistivo, {c.m_frac:.0%} de admisión, mar 13,5 °C\nFactor de Carnot de la sal "
                 f"(T̄ = {Tm - K0:.0f} °C): {C.factor_carnot(Tm):.0%}".replace(".", ","))
    ax.set_ylim(0, 110)
    _estilo(ax)
    ruta = carpeta / "h2_T2_2a_cascada_eta_RT.png"
    guardar(fig, ruta, dpi=200)
    plt.close(fig)
    return ruta


def figura_COP(carpeta: Path) -> Path:
    T_hot = dato("consorcio_a", "bomba_calor", "T_sumidero_max_C") + K0
    Tf = np.arange(100.0, 186.0, 5.0)
    res = [BC.cascada(T + K0, T_hot) for T in Tf]
    fig, ax = plt.subplots(figsize=(ANCHO_INFORME_IN, 4.2))
    ax.plot(Tf, [r.COP_lorenz for r in res], color="#2a9d8f", lw=2, label="Lorenz (con deslizamiento)")
    ax.plot(Tf, [r.COP_carnot for r in res], color="#8e6bbf", lw=2, ls="--", label="Carnot (temperaturas extremas)")
    ax.plot(Tf, [r.COP for r in res], color="#d1495b", lw=2.2, marker="o", ms=4,
            label="cascada amoníaco/agua real (η_s = 78 %)")
    ax.axhline(1.0, color="#9c9c9c", lw=1, ls=":")
    ax.text(101, 1.04, "resistencia (COP ≈ 1)", fontsize=8, color=GRIS_TXT)
    ax.set_xlabel("T fría del almacén bajo [°C] (sumidero hasta 200 °C)")
    ax.set_ylabel("COP de calefacción")
    ax.set_ylim(0, 3.4)
    ax.set_title("Bomba de calor desde el mar (13,5 → 8,5 °C)")
    _estilo(ax)
    leyenda(ax)
    ruta = carpeta / "h2_T2_2b_COP.png"
    guardar(fig, ruta, dpi=200)
    plt.close(fig)
    return ruta


COLUMNAS = [
    Columna("nombre", "Reparto"),
    Columna("eta_RT", "η_RT [%]", 2, 100),
    Columna("E_carga", "Energía de carga [MWh]", 0), Columna("E_desc", "Energía de descarga neta [MWh]", 0),
    Columna("h_carga", "Horas de carga a 150 MWe [h]", 1),
    Columna("P_neta", "Potencia neta de descarga [MW]", 1),
    Columna("frac_BC", "Calor por bomba de calor [% del total]", 1, 100),
    Columna("COP", "COP real", 2), Columna("COP_carnot", "COP Carnot", 2), Columna("COP_lorenz", "COP Lorenz", 2),
    Columna("T_bajo", "Almacén bajo [°C]"), Columna("masa_bajo", "Agua del almacén bajo [kt]", 1),
    Columna("masa_sal", "Sal [kt]", 1), Columna("tanques", "Tanques de sal (por temperatura)"),
    Columna("T_fria", "Tanque frío [°C]", 1), Columna("dT_mar", "ΔT mar en descarga [K]", 2),
]


def fila(c: C.CicloRT) -> dict:
    t = c.t_desc
    return dict(nombre=NOMBRE[c.reparto], eta_RT=c.eta_RT, E_carga=c.E_carga / MWH, E_desc=c.E_desc / MWH,
                h_carga=c.horas_carga(), P_neta=(c.E_desc / t) / 1e6,
                frac_BC=c.Q_bajo / (c.Q_bajo + c.Q_sal),
                COP=c.bc.COP if c.bc else None, COP_carnot=c.bc.COP_carnot if c.bc else None,
                COP_lorenz=c.bc.COP_lorenz if c.bc else None,
                T_bajo=f"{c.T_bajo[0] - K0:.0f} → {c.T_bajo[1] - K0:.0f}" if c.T_bajo else "",
                masa_bajo=c.masa_bajo / 1e6 if c.bc else None, masa_sal=c.tanques.masa / 1e6,
                tanques=f"{c.tanques.n_tanques} × D {c.tanques.D:.1f} m".replace(".", ","),
                T_fria=c.T_fria - K0, dT_mar=c.dT_mar)


def generar(carpeta: Path, carpeta_tablas: Path | None = None) -> list[Path]:
    carpeta.mkdir(parents=True, exist_ok=True)
    cfg, _ = F.config_diseno()
    ref = F.calibrar_diseno(cfg)
    cond = CP.calibrar_condensador(ref)
    ciclos = [C.evaluar(ref, cond, r) for r in C.REPARTOS]
    nota = (f"Admisión {supuesto('descarga', 'caudal_admision_frac') * 100:.0f} %, mar 13,5 °C, 8 h de descarga, tanque frío ajustado para pinch de 10 K (alternativa S). "
            "Pérdidas de tanques: 24 h por ciclo. COP Carnot entre las salidas de las corrientes; Lorenz con T̄ = Δh/Δs.")
    tablas = escribir_ambas(carpeta_tablas or carpeta.parent / "tablas", "h2_T2_2_repartos",
                            [fila(c) for c in ciclos], COLUMNAS, "Reparto bomba de calor / resistencias (T2.2)",
                            nota, ancho=True)
    with estilo_informe():
        figs = [figura_cascada(ciclos[0], ref, carpeta), figura_COP(carpeta)]
    return figs + tablas
