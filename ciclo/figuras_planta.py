"""Figuras de T1.2 para el informe: esquema de la planta con caudales y diagrama T-s del ciclo.

Antes vivían como scripts sueltos (explicacion-etapa2/fig_t12_esquema.py y fig_t12_Ts.py). Se
movieron aquí para que scripts/generar_figuras.py las regenere junto con todas las demás (exigencia
de la Sección 7.1: toda figura del informe sale de ese script). No cambian ningún resultado: dibujan
el balance de diseño calibrado (ciclo/balance_diseno.calibrar, alternativa A del 05/12/2026).

Todas las etiquetas numéricas (presiones, temperaturas, caudales, humedad) se leen de los estados
del balance o de supuestos.toml: si un supuesto cambia, la figura cambia con él. Las coordenadas
del dibujo sí son números fijos, pero son geometría del diagrama, no datos físicos.
"""
from __future__ import annotations

from pathlib import Path

import CoolProp.CoolProp as CP
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle, FancyArrowPatch, Polygon, Rectangle

from ciclo.balance_diseno import calibrar
from parametros import supuesto
from salidas.figuras import guardar, leyenda  # noqa: E402

K = 273.15  # solo para mostrar °C en las etiquetas


def _c(v: float, dec: int = 1) -> str:
    """Número con coma decimal (formato del informe)."""
    return f"{v:.{dec}f}".replace(".", ",")


def figura_esquema(ruta: Path) -> Path:
    """Esquema del balance de diseño: caldera, AP-MP-BP, 7 extracciones, tren de calentadores,
    TBAA y condensador, con los caudales y temperaturas del modelo calibrado."""
    r, eta_BP = calibrar(mando="eta_BP")
    m = r.m_vivo; cfg = r.cfg
    y = {c.extraccion: c.y for c in r.calentadores}
    cal = {c.nombre: c for c in r.calentadores}
    E = r.estados
    f = lambda v: f"{v:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
    K = 273.15
    m_rh = m * (1 - cfg.f_sellos - y["E1"] - y["E2"])
    m_c = m * (1 - y["E1"] - y["E2"] - y["E3"] - y["E4"])

    VAP, AGU, EXT, DRN, TXT = "#c62828", "#1f6fb2", "#e08a00", "#7a7a7a", "#1b2530"
    fig, ax = plt.subplots(figsize=(17, 10)); ax.set_xlim(-0.2, 14.4); ax.set_ylim(0.3, 10.2); ax.axis("off")
    def linea(pts, c, lw=2.2, ls="-", flecha=True, z=1):
        xs, ys = zip(*pts); ax.plot(xs, ys, color=c, lw=lw, ls=ls, zorder=z, solid_capstyle="round")
        if flecha:
            ax.add_patch(FancyArrowPatch(pts[-2], pts[-1], arrowstyle="-|>", mutation_scale=16, color=c, lw=0, zorder=z+1,
                                         shrinkA=0, shrinkB=0))
    def t(x, yy, s, **kw):
        kw.setdefault("fontsize", 9.5); kw.setdefault("ha", "center"); kw.setdefault("va", "center"); kw.setdefault("color", TXT); kw.setdefault("bbox", dict(fc="white", ec="none", pad=1.2))
        ax.text(x, yy, s, **kw)

    # Caldera
    ax.add_patch(Rectangle((0.0, 4.4), 1.7, 5.0, fc="#fdf0e6", ec=TXT, lw=1.8)); t(0.85, 9.0, "CALDERA", fontweight="bold", fontsize=11)
    t(0.85, 8.3, "sobrecalentador"); t(0.85, 6.9, "recalentador"); t(0.85, 5.4, f"η = {f(cfg.eta_caldera*100)} % PCS\n(Spliethoff)", fontsize=9)
    t(0.85, 4.85, f"Q comb. {f(r.Q_combustible/1e6)} MW", fontsize=8.5)
    # Turbinas
    def turb(x0, x1, yc, h0, h1, nombre):
        ax.add_patch(Polygon([(x0, yc+h0), (x1, yc+h1), (x1, yc-h1), (x0, yc-h0)], fc="#eef1f4", ec=TXT, lw=1.8)); t((x0+x1)/2, yc, nombre, fontweight="bold", fontsize=11)
    turb(3.0, 4.9, 8.4, 0.45, 0.75, "AP"); turb(5.9, 7.8, 8.4, 0.55, 0.9, "MP"); turb(8.8, 11.6, 8.4, 0.7, 1.25, "BP")
    t(10.2, 9.95, f"η_s efectivo {eta_BP:.3f} (calibrado)".replace(".", ","), fontsize=8.5)
    ax.plot([4.9, 5.9], [8.4, 8.4], color=TXT, lw=3, zorder=0); ax.plot([7.8, 8.8], [8.4, 8.4], color=TXT, lw=3, zorder=0); ax.plot([11.6, 12.6], [8.4, 8.4], color=TXT, lw=3)
    ax.add_patch(Circle((13.15, 8.4), 0.55, fc="#eef1f4", ec=TXT, lw=1.8)); t(13.15, 8.4, "G", fontweight="bold", fontsize=13)
    t(13.15, 7.45, f"{cfg.P_bruta/1e6:.0f} MW brutos\n{f(r.P_neta/1e6)} MW netos", fontsize=9)
    # Vapor vivo y recalentamiento
    linea([(1.7, 9.0), (2.7, 9.0), (2.7, 8.4), (3.0, 8.4)], VAP)
    t(2.2, 9.35, f"vapor vivo {f(m)} kg/s\n{f(cfg.p_vivo/1e6)} MPa, {E['vivo'].T-K:.0f} °C", fontsize=9, color=VAP)
    linea([(4.9, 7.65), (5.15, 7.65), (5.15, 6.9), (1.7, 6.9)], VAP)
    t(3.4, 7.15, f"recalentamiento frío {f(cfg.p_rh_frio/1e6)} MPa · {f(m_rh)} kg/s", fontsize=8.5, color=VAP)
    linea([(1.2, 9.4), (1.2, 9.9), (5.6, 9.9), (5.6, 8.4), (5.9, 8.4)], VAP)
    t(4.0, 10.12, f"recalentado {f"{E['rh_caliente'].p/1e6:.2f}".replace('.', ',')} MPa, {E['rh_caliente'].T-K:.0f} °C", fontsize=9, color=VAP)
    # Escape BP al condensador
    ax.add_patch(Rectangle((10.4, 4.3), 2.0, 1.3, fc="#e8f1fa", ec=TXT, lw=1.8)); t(11.4, 5.15, "CONDENSADOR", fontweight="bold")
    t(11.4, 4.7, f"{f(cfg.p_cond/1e3)} kPa · Q = {f(r.q_condensador*m/1e6)} MW", fontsize=8.5)
    linea([(11.0, 7.15), (11.0, 5.6)], VAP); t(11.9, 6.4, f"escape {f(r.m_cond_vapor)} kg/s\nhumedad {f(r.humedad_escape*100)} %", fontsize=8.5, color=VAP)
    linea([(13.9, 4.7), (12.4, 4.7)], AGU, lw=1.6); linea([(12.4, 5.25), (13.9, 5.25)], AGU, lw=1.6); t(13.7, 5.6, "agua de mar", fontsize=8.5, color=AGU)
    # Línea de agua
    yH = 2.2
    xs = {"CBP7": 10.0, "CBP6": 8.6, "CBP5": 7.2, "DA": 5.9, "CAP3": 4.0, "CAP2": 3.0, "CAP1": 2.0}
    linea([(11.4, 4.3), (11.4, 3.4), (12.6, 3.4), (12.6, yH), (11.25, yH)], AGU)
    ax.add_patch(Circle((12.6, 2.85), 0.22, fc="white", ec=AGU, lw=1.8, zorder=3)); t(13.15, 2.85, "BC", fontsize=9)
    ax.add_patch(Rectangle((10.75, yH-0.3), 0.5, 0.6, fc="white", ec=TXT, lw=1.2, zorder=3)); t(11.0, yH, "CVS", fontsize=7.5)
    for n in ("CBP7", "CBP6", "CBP5", "CAP3", "CAP2", "CAP1"):
        x = xs[n]; ax.add_patch(Rectangle((x-0.35, yH-0.4), 0.7, 0.8, fc="white", ec=TXT, lw=1.6, zorder=3)); t(x, yH, n, fontsize=9, fontweight="bold", zorder=4)
        t(x, yH-0.75, f"sale {cal[n].T_sal-K:.0f} °C", fontsize=8.3, color=AGU)
    linea([(10.75, yH), (10.35, yH)], AGU, flecha=False); linea([(9.65, yH), (8.95, yH)], AGU, flecha=False); linea([(8.25, yH), (7.55, yH)], AGU, flecha=False)
    # Desaireador elevado
    ax.add_patch(Rectangle((5.35, 3.0), 1.1, 0.7, fc="white", ec=TXT, lw=1.6, zorder=3)); t(5.9, 3.35, "DA", fontsize=9.5, fontweight="bold", zorder=4)
    t(5.9, 2.75, f"{cal['DA'].T_sal-K:.0f} °C", fontsize=8.3, color=AGU)
    linea([(6.85, yH), (6.65, yH), (6.65, 3.35), (6.45, 3.35)], AGU)
    linea([(5.35, 3.35), (5.0, 3.35), (5.0, yH), (4.35, yH)], AGU)
    ax.add_patch(Circle((5.0, 2.75), 0.22, fc="white", ec=AGU, lw=1.8, zorder=3)); t(5.0, 1.8, f"BAA ({f(supuesto('bombas', 'p_descarga_BAA_MPa'))} MPa)", fontsize=8.3)
    t(8.6, 1.0, f"condensado {f(m_c)} kg/s", fontsize=9, color=AGU); t(3.0, 1.0, f"agua de alimentación {f(m)} kg/s", fontsize=9, color=AGU)
    linea([(3.65, yH), (3.35, yH)], AGU, flecha=False); linea([(2.65, yH), (2.35, yH)], AGU, flecha=False)
    linea([(1.65, yH), (1.0, yH), (1.0, 4.4)], AGU); t(0.55, 3.3, f"{cfg.T_agua_alim-K:.0f} °C", fontsize=9, color=AGU)
    # Extracciones
    def ext(xt, ytur, ylev, xh, yh_top, nombre, etiqueta_x):
        linea([(xt, ytur), (xt, ylev), (xh, ylev), (xh, yh_top)], EXT, lw=1.6, ls="--")
        c = [c for c in r.calentadores if c.extraccion == nombre][0]
        t(etiqueta_x, ylev+0.22, f"{nombre}: {c.p_ext/1e6:.3g} MPa".replace(".", ",") + f" · {f(c.y*m)} kg/s", fontsize=8.2, color="#9a5b00")
    ext(3.95, 7.85, 6.35, 2.0, yH+0.4, "E1", 2.95)
    ext(5.15, 6.9, 5.75, 3.0, yH+0.4, "E2", 3.95)
    ext(6.85, 7.7, 5.15, 4.0, yH+0.4, "E3", 5.3)
    ext(8.3, 8.4, 4.4, 5.9, 3.7, "E4", 7.3)
    bot = lambda x: 8.4-(0.7+(x-8.8)/2.8*0.55)
    ext(9.2, bot(9.2), 6.35, 7.2, yH+0.4, "E5", 8.2)
    ext(9.6, bot(9.6), 5.75, 8.6, yH+0.4, "E6", 8.9)
    ext(10.0, bot(10.0), 3.6, 10.0, yH+0.4, "E7", 9.0)
    # Turbina de la BAA: vapor del cruce (E4), eje a la BAA, escape al condensador
    m_T = r.y_TBAA * m
    ax.add_patch(Polygon([(5.9, 1.08), (6.7, 1.18), (6.7, 0.72), (5.9, 0.82)], fc="#eef1f4", ec=TXT, lw=1.4, zorder=3))
    t(6.3, 0.95, "TBAA", fontsize=8, fontweight="bold", zorder=4, bbox=None)
    linea([(7.9, 4.4), (7.9, 1.35), (6.3, 1.35), (6.3, 1.13)], EXT, lw=1.4, ls="--")
    t(7.3, 1.17, f"{f(m_T)} kg/s", fontsize=8.2, color="#9a5b00")
    ax.plot([5.0, 5.0, 5.9], [2.53, 0.95, 0.95], color=TXT, lw=2.2, zorder=2)
    linea([(6.7, 0.95), (7.5, 0.95)], VAP, lw=1.4); t(7.55, 0.72, "escape al condensador", fontsize=7.8, color=VAP, ha="left")
    # Drenajes
    yD = 1.55
    linea([(2.0, yH-0.4), (2.0, yD), (3.0, yD), (3.0, yH-0.4)], DRN, lw=1.2, ls=":")
    linea([(3.0, yD), (4.0, yD), (4.0, yH-0.4)], DRN, lw=1.2, ls=":")
    linea([(4.0, yD), (4.45, yD), (4.45, 3.1), (5.35, 3.1)], DRN, lw=1.2, ls=":")
    linea([(7.2, yH-0.4), (7.2, yD), (8.6, yD), (8.6, yH-0.4)], DRN, lw=1.2, ls=":")
    linea([(8.6, yD), (10.0, yD), (10.0, yH-0.4)], DRN, lw=1.2, ls=":")
    linea([(10.0, yD), (10.25, yD), (10.25, 1.2), (12.0, 1.2), (12.0, 4.3)], DRN, lw=1.2, ls=":")
    # Leyenda
    for i, (c, ls, s) in enumerate([(VAP, "-", "vapor"), (AGU, "-", "agua (condensado / alimentación)"), (EXT, "--", "extracciones de la turbina"), (DRN, ":", "drenajes en cascada")]):
        ax.plot([7.0, 7.5], [0.55 - 0*i, 0.55], alpha=0)
        ax.plot([0.1 + 3.4*i, 0.6 + 3.4*i], [0.45, 0.45], color=c, ls=ls, lw=2); t(0.7 + 3.4*i, 0.45, s, ha="left", fontsize=9)
    hr = f"{r.heat_rate_kJ_kWh:,.0f}".replace(",", ".")
    ax.set_title(f"T1.2 · Balance térmico de diseño reconstruido (reparto equitativo, η_s BP calibrado): heat rate neto {hr} kJ/kWh",
                 fontsize=13, loc="left")
    fig.tight_layout()
    guardar(fig, ruta, dpi=150)
    plt.close(fig)
    return ruta


def figura_Ts(ruta: Path) -> Path:
    """Diagrama T-s del ciclo de diseño: campana, caldera, recalentador, expansión real (los puntos
    de extracción unidos muestran la entropía generada) y calentamiento regenerativo del agua."""
    r, _ = calibrar(mando="eta_BP")
    E = r.estados
    fig, ax = plt.subplots(figsize=(11, 7))
    Tc = CP.PropsSI("Tcrit", "Water"); Ts = np.linspace(280, Tc - 0.01, 300)
    # Una sola línea: rama líquida, punto crítico y rama de vapor. Con dos líneas separadas que paran
    # 0,01 K bajo T_crit, la campana quedaba abierta en la cumbre.
    s_liq = [CP.PropsSI("S", "T", T, "Q", 0, "Water")/1e3 for T in Ts]
    s_vap = [CP.PropsSI("S", "T", T, "Q", 1, "Water")/1e3 for T in Ts]
    s_c = CP.PropsSI("S", "T", Tc, "Dmass", CP.PropsSI("rhocrit", "Water"), "Water") / 1e3
    ax.plot(s_liq + [s_c] + s_vap[::-1], list(Ts-K) + [Tc-K] + list(Ts-K)[::-1], color="gray", lw=1.2,
            label="campana de saturación")
    def isobara(p, T1, T2, **kw):
        T = np.linspace(T1, T2, 200)
        s = [CP.PropsSI("S", "P", p, "T", t, "Water")/1e3 if abs(t-CP.PropsSI("T","P",p,"Q",0,"Water"))>0.05 else np.nan for t in T]
        ax.plot(s, T-K, **kw)
    def tramo_sat(p, x0, x1, **kw):
        x = np.linspace(x0, x1, 50); T = CP.PropsSI("T", "P", p, "Q", 0, "Water")
        ax.plot([CP.PropsSI("S", "P", p, "Q", q, "Water")/1e3 for q in x], [T-K]*50, **kw)
    cal = dict(color="#c62828", lw=2.4)
    # Caldera (subcrítica): líquido -> evaporación -> sobrecalentado
    p = E["vivo"].p; Tsat = CP.PropsSI("T", "P", p, "Q", 0, "Water")
    isobara(p, E["agua_alimentacion"].T, Tsat-0.06, **cal); tramo_sat(p, 0, 1, **cal); isobara(p, Tsat+0.06, E["vivo"].T, **cal)
    isobara(E["rh_caliente"].p, E["rh_frio"].T, E["rh_caliente"].T, color="#e65100", lw=2.4)
    # Expansiones (puntos reales unidos con rectas: muestran la entropía que se genera)
    exp = ["vivo", "E1", "rh_frio"]; ax.plot([E[k].s/1e3 for k in exp], [E[k].T-K for k in exp], "o-", color="#6a1b9a", lw=2.2, ms=5)
    exp2 = ["rh_caliente", "E3", "escape_MP", "E5", "E6", "E7", "escape_BP"]
    ax.plot([E[k].s/1e3 for k in exp2], [E[k].T-K for k in exp2], "o-", color="#6a1b9a", lw=2.2, ms=5, label="expansión en la turbina (AP, MP, BP)")
    # Condensación y calentamiento del agua
    tramo_sat(E["escape_BP"].p, 1-E["escape_BP"].humedad, 0, color="#1f6fb2", lw=2.4)
    linea_agua = ["pozo", "salida_BC", "salida_CVS", "salida_DA", "salida_BAA", "agua_alimentacion"]
    ax.plot([E[k].s/1e3 for k in linea_agua], [E[k].T-K for k in linea_agua], "-", color="#2e7d32", lw=2.4, label="agua calentada por las extracciones")
    ax.plot([], [], color="#c62828", lw=2.4, label=f"caldera ({_c(E['vivo'].p/1e6)} MPa)"); ax.plot([], [], color="#e65100", lw=2.4, label=f"recalentador ({_c(E['rh_caliente'].p/1e6, 2)} MPa)")
    ax.plot([], [], color="#1f6fb2", lw=2.4, label=f"condensador ({_c(E['escape_BP'].p/1e3)} kPa)")
    lab = {"vivo": f"vapor vivo\n{E['vivo'].T-K:.0f} °C", "rh_frio": "recal. frío", "rh_caliente": f"recalentado\n{E['rh_caliente'].T-K:.0f} °C", "E1": "E1", "E3": "E3", "escape_MP": "E4 (cruce)",
           "E5": "E5", "E6": "E6", "E7": "E7", "escape_BP": f"escape BP\nx = {_c(1-E['escape_BP'].humedad, 2)}", "agua_alimentacion": f"agua alim. {E['agua_alimentacion'].T-K:.0f} °C"}
    off = {"vivo": (-0.55, 5), "rh_frio": (-0.45, -25), "rh_caliente": (0.08, 5), "escape_BP": (-0.8, -30), "E1": (-0.2, 0), "agua_alimentacion": (0.1, -12)}
    for k, s in lab.items():
        dx, dy = off.get(k, (0.08, 0)); ax.annotate(s, (E[k].s/1e3, E[k].T-K), (E[k].s/1e3+dx, E[k].T-K+dy), fontsize=9)
    ax.set_xlabel("entropía específica s [kJ/kg·K]"); ax.set_ylabel("temperatura [°C]"); ax.set_xlim(0, 9); ax.set_ylim(0, 600)
    ax.grid(alpha=.3); leyenda(ax, fontsize=9)
    ax.set_title("T1.2 · Ciclo Rankine con recalentamiento y 7 extracciones (diseño reconstruido)", loc="left")
    fig.tight_layout()
    guardar(fig, ruta, dpi=150)
    plt.close(fig)
    return ruta


def generar(carpeta: Path) -> list[Path]:
    carpeta.mkdir(parents=True, exist_ok=True)
    return [figura_esquema(carpeta / "h1_T1_2_esquema_planta.png"),
            figura_Ts(carpeta / "h1_T1_2_diagrama_Ts.png")]
