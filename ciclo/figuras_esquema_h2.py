"""Esquema de la planta repotenciada del Consorcio A con la configuración adoptada en el Hito 2.

h2_esquema_planta.pdf / .png
    Carga (turbina detenida): resistencias que llevan la sal del tanque frío al caliente y bomba de
    calor en cascada amoníaco/agua que saca calor del mar y carga el almacén bajo de agua presurizada.
    Descarga: generador de vapor nuevo (SH y RH en paralelo, evaporador, economizador), turbina
    existente a 100 % de admisión, condensador con agua de mar y tren de regeneración con sus siete
    extracciones; el almacén bajo precalienta el agua de alimentación antes del CAP3.
    En color cálido lo nuevo; en azul grisáceo lo que se reutiliza de la central.

Todos los números del dibujo salen del modelo (ciclo completo de ciclo/carga.py y punto de descarga
de ciclo/condensador_planta.py con mar a 13,5 °C) o de los archivos de parámetros: si cambia un
supuesto, el esquema cambia con él. Las coordenadas son geometría del dibujo, no datos físicos.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle  # noqa: E402

from ciclo import carga as CG  # noqa: E402
from ciclo import condensador_planta as CP  # noqa: E402
from ciclo import fuera_diseno as F  # noqa: E402
from parametros import dato, supuesto  # noqa: E402
from salidas.figuras import ANCHO_INFORME_IN, estilo_informe, guardar, leyenda  # noqa: E402

K0 = 273.15
NUEVO = dict(fc="#fbe6cf", ec="#c8702a")
EXISTE = dict(fc="#dde7f2", ec="#3a6591")
C_SAL, C_AGUA, C_MAR, C_ELEC, C_EXT, TXT = "#c62828", "#1f6fb2", "#2a9d8f", "#8a6d00", "#e08a00", "#1b2530"


def _n(v: float, dec: int = 1) -> str:
    """Número con coma decimal y punto de miles (formato del informe)."""
    return f"{v:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def datos_esquema() -> dict:
    """Números del esquema, calculados con el modelo en el punto de descarga de diseño."""
    cfg, _ = F.config_diseno()
    ref = F.calibrar_diseno(cfg)
    cond = CP.calibrar_condensador(ref)
    reparto = "precal_CAP3"
    rt = CG.evaluar(ref, cond, reparto)
    T_mar = dato("unidad", "agua_mar", "T_media_C") + K0
    pt = CP.resolver_con_mar(ref, cond, rt.m_frac, T_mar, op=CG.operacion_reparto(reparto)).turbina
    return dict(
        eta_res=dato("consorcio_a", "resistencia", "eficiencia"),
        T_fria=rt.T_fria - K0, T_cal=supuesto("generador_vapor_sal", "T_tanque_caliente_C"),
        masa_sal=rt.tanques.masa / 1e6, n_tanques=rt.tanques.n_tanques,
        COP=rt.bc.COP, T_mar=T_mar - K0, dT_mar_BC=supuesto("bomba_calor", "dT_mar_K"),
        T_bajo=(rt.T_bajo[0] - K0, rt.T_bajo[1] - K0), masa_bajo=rt.masa_bajo / 1e6,
        m_sal=rt.m_sal, Q_sal=rt.Q_sal / 1e6,
        T_vivo=pt.estados["adm"].T - K0, T_rh=pt.estados["rh"].T - K0, p_adm=pt.p["adm"] / 1e6,
        m_frac=rt.m_frac, T_precal=pt.corrientes["precal"].T - K0,
        P_red=rt.E_desc / rt.t_desc / 1e6, P_carga=dato("consorcio_a", "almacenamiento", "potencia_carga_max_MW"),
    )


def figura_esquema(d: dict, carpeta: Path) -> Path:
    fig, ax = plt.subplots(figsize=(ANCHO_INFORME_IN, 5.9))
    ax.set_xlim(0, 100)
    ax.set_ylim(-1, 80)
    ax.axis("off")

    def caja(x0, y0, x1, y1, estilo, texto, negrita_1a=True):
        ax.add_patch(FancyBboxPatch((x0, y0), x1 - x0, y1 - y0, boxstyle="round,pad=0,rounding_size=1.2",
                                    lw=1.1, **estilo, zorder=3))
        lineas = texto.split("\n")
        n = len(lineas)
        for i, s in enumerate(lineas):
            y = (y0 + y1) / 2 + (n - 1 - 2 * i) * 1.25
            ax.text((x0 + x1) / 2, y, s, ha="center", va="center", fontsize=8, color=TXT, zorder=4,
                    fontweight="bold" if (i == 0 and negrita_1a) else "normal")

    def flujo(pts, color, ls="-", lw=1.6, z=2):
        xs, ys = zip(*pts)
        ax.plot(xs, ys, color=color, ls=ls, lw=lw, zorder=z, solid_capstyle="butt")
        ax.add_patch(FancyArrowPatch(pts[-2], pts[-1], arrowstyle="-|>", mutation_scale=9, color=color, lw=0,
                                     shrinkA=0, shrinkB=0, zorder=z + 0.5))

    def rotulo(x, y, s, color=TXT, ha="center", **kw):
        ax.text(x, y, s, ha=ha, va="center", fontsize=8, color=color, zorder=5,
                bbox=dict(fc="white", ec="none", pad=0.6), **kw)

    # Zonas de operación (fondo): carga arriba, descarga abajo.
    ax.add_patch(Rectangle((0, 35), 100, 41, fc="#f6f6f6", ec="none", zorder=0))
    ax.add_patch(Rectangle((0, -1), 100, 34, fc="#fbfbfb", ec="none", zorder=0))
    ax.text(99, 74, "CARGA (turbina detenida)", ha="right", va="center", fontsize=8.5, color="#555555",
            fontweight="bold")
    ax.text(99, 31.8, "DESCARGA", ha="right", va="center", fontsize=8.5, color="#555555", fontweight="bold")

    # --- Carga ---
    rotulo(46, 77.5, f"Red eléctrica (hasta {_n(d['P_carga'], 0)} MWe de carga)", color=C_ELEC)
    caja(12, 58, 32, 68, NUEVO, f"Resistencias\nη = {_n(100 * d['eta_res'], 0)} %")
    caja(56, 58, 80, 68, NUEVO, f"Bomba de calor\ncascada NH3 / agua\nCOP = {_n(d['COP'], 2)}")
    flujo([(22, 76), (22, 68)], C_ELEC, ls="--")
    flujo([(68, 76), (68, 68)], C_ELEC, ls="--")
    flujo([(100, 63), (80, 63)], C_MAR)
    rotulo(90, 66, f"mar {_n(d['T_mar'])} → {_n(d['T_mar'] - d['dT_mar_BC'])} °C", color=C_MAR)

    caja(2, 38, 19, 48, NUEVO, f"{d['n_tanques']} tanques fríos\n{_n(d['T_fria'])} °C")
    caja(24, 38, 46, 48, NUEVO, f"{d['n_tanques']} tanques calientes\n{_n(d['T_cal'], 0)} °C\n"
                                f"{_n(d['masa_sal'])} kt de sal")
    caja(56, 38, 80, 48, NUEVO, f"Almacén bajo\nagua presurizada, {_n(d['masa_bajo'])} kt\n"
                                f"{_n(d['T_bajo'][0], 0)} ↔ {_n(d['T_bajo'][1], 0)} °C")
    flujo([(10, 48), (10, 63), (12, 63)], C_SAL)                   # sal fría a las resistencias
    flujo([(32, 63), (35, 63), (35, 48)], C_SAL)                   # sal caliente al tanque caliente
    flujo([(68, 58), (68, 48)], C_AGUA)                            # BC carga el almacén bajo

    # --- Descarga ---
    caja(2, 20.5, 28, 30.5, NUEVO, f"Generador de vapor\nSH ∥ RH + evap. + econ.\n"
                                   f"{_n(d['m_sal'], 0)} kg/s sal, {_n(d['Q_sal'], 0)} MW")
    caja(34, 20.5, 58, 30.5, EXISTE, f"Turbina AP / MP / BP\n{_n(d['T_vivo'], 0)}/{_n(d['T_rh'], 0)} °C, "
                                 f"{_n(d['p_adm'], 2)} MPa\nadmisión {_n(100 * d['m_frac'], 0)} %")
    caja(63, 20.5, 79, 30.5, EXISTE, "Generador\neléctrico")
    flujo([(35, 38), (35, 34), (22, 34), (22, 30.5)], C_SAL)         # sal caliente al GV
    flujo([(8, 30.5), (8, 38)], C_SAL)                               # sal fría de vuelta
    rotulo(28.5, 34, f"sal {_n(d['T_cal'], 0)} °C", color=C_SAL)
    flujo([(28, 28), (34, 28)], C_AGUA)                        # vapor vivo y recalentado
    flujo([(34, 23), (28, 23)], C_AGUA)                        # recalentado frío
    ax.plot([58, 63], [25.5, 25.5], color="#333333", lw=2.2, zorder=2)  # eje
    flujo([(79, 25.5), (86, 25.5)], C_ELEC, ls="--")
    rotulo(87, 25.5, f"{_n(d['P_red'])} MW\na la red", color=C_ELEC, ha="left")

    caja(2, 3, 16, 13, EXISTE, "CAP3–CAP1")
    caja(19, 2, 35, 14, NUEVO, f"Precalentador\n(almacén bajo)\nhasta {_n(d['T_precal'], 0)} °C")
    caja(38, 3, 52, 13, EXISTE, "CBP7–CBP5\n+ DA")
    caja(55, 3, 73, 13, EXISTE, "Condensador\n(agua de mar)")
    flujo([(57, 20.5), (57, 13)], C_AGUA)                            # escape BP al condensador
    flujo([(55, 8), (52, 8)], C_AGUA)
    flujo([(38, 8), (35, 8)], C_AGUA)
    flujo([(19, 8), (16, 8)], C_AGUA)
    flujo([(9, 13), (9, 20.5)], C_AGUA)                              # agua de alimentación al GV
    flujo([(100, 8), (73, 8)], C_MAR)
    rotulo(87, 10.5, f"mar {_n(d['T_mar'])} °C", color=C_MAR)
    # Extracciones (las siete, en sus posiciones fijas): a los calentadores de alta y de baja.
    flujo([(46, 20.5), (46, 13)], C_EXT, ls=":", lw=1.4)
    flujo([(37, 20.5), (37, 16), (12, 16), (12, 13)], C_EXT, ls=":", lw=1.4)
    rotulo(24, 16, "7 extracciones", color=C_EXT)
    # Almacén bajo -> precalentador (agua caliente del almacén; vuelve fría al almacén).
    flujo([(80, 43), (84, 43), (84, 18.2), (30, 18.2), (30, 14)], C_AGUA, lw=1.3)
    rotulo(84, 35.5, f"{_n(d['T_bajo'][1], 0)} °C", color=C_AGUA)

    # Leyenda: tipo de equipo y tipo de corriente.
    ax.fill([], [], label="Equipo nuevo", **NUEVO)
    ax.fill([], [], label="Equipo existente (reutilizado)", **EXISTE)
    ax.plot([], [], color=C_SAL, lw=1.6, label="Sal solar")
    ax.plot([], [], color=C_AGUA, lw=1.6, label="Agua / vapor")
    ax.plot([], [], color=C_MAR, lw=1.6, label="Agua de mar")
    ax.plot([], [], color=C_ELEC, lw=1.6, ls="--", label="Electricidad")
    ax.plot([], [], color=C_EXT, lw=1.4, ls=":", label="Extracciones")
    leyenda(ax, ncol=4)
    ruta = carpeta / "h2_esquema_planta.png"
    guardar(fig, ruta, dpi=200)
    plt.close(fig)
    return ruta


def generar(carpeta: Path) -> list[Path]:
    carpeta.mkdir(parents=True, exist_ok=True)
    d = datos_esquema()
    with estilo_informe():
        return [figura_esquema(d, carpeta)]
