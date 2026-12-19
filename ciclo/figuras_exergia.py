"""Figuras y tabla del análisis exergético (T2.4): diagrama de Grassmann y destrucción por equipo.

Diagrama de Grassmann
---------------------
Una banda que entra por la izquierda con la exergía de la electricidad de carga (100 %) y que va
perdiendo grosor: en cada equipo (o grupo de equipos) sale hacia abajo una banda con el grosor de la
exergía destruida o perdida. Lo que llega a la derecha es la electricidad neta devuelta a la red,
cuyo grosor es η_RT. Es el diagrama de flujos "lineal": no dibuja las recirculaciones internas
(regeneración), que se ven en la tabla componente a componente.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon, Rectangle, Wedge  # noqa: E402

from ciclo import exergia_planta as EP  # noqa: E402
from salidas.figuras import ANCHO_INFORME_IN, estilo_informe, guardar, leyenda  # noqa: E402
from salidas.tablas import Columna, escribir_ambas  # noqa: E402

K0 = 273.15
GRIS_TXT, GRIS_GRID = "#555555", "#e3e3e3"
# Un color por grupo de equipos (mismo orden en el Grassmann y en las barras).
COLOR_GRUPO = {
    "carga": "#e08a2c",
    "almacenamiento": "#c9a227",
    "generador de vapor": "#c8414b",
    "turbina": "#3b6fb6",
    "regeneración": "#6aa9d8",
    "condensador": "#2a9d8f",
    "auxiliares": "#8c8c8c",
}
COLOR_BANDA = "#d9d9d9"
COLOR_EVITABLE = "#c8414b"
COLOR_SALIDA = "#2a9d8f"

# Agrupación para el Grassmann: (etiqueta, grupo de color, filtro sobre los componentes).
def _bloques(a: EP.AnalisisExergetico) -> list[tuple[str, str, float]]:
    c = {k.nombre: k for k in a.componentes}

    def suma(pred):
        return sum(k.D for k in a.componentes if pred(k))

    bl = [("Resistencias", "carga", c["Resistencias"].D)]
    if "Bomba de calor (cascada NH3/agua)" in c:
        bl.append(("Bomba de calor", "carga", c["Bomba de calor (cascada NH3/agua)"].D))
    bl += [("Bombas de sal", "carga", c["Bombas de sal (carga y descarga)"].D),
           ("Tanques de sal", "almacenamiento", c["Tanques de sal (pérdidas 24 h)"].D),
           ("Generador de vapor", "generador de vapor", suma(lambda k: k.grupo == "generador de vapor")),
           ("Turbina", "turbina", suma(lambda k: k.grupo == "turbina" and k.nombre != "Generador eléctrico")),
           ("Regeneración y bombas", "regeneración", suma(lambda k: k.grupo == "regeneración")),
           ("Condensador (destrucción)", "condensador", c["Condensador"].D),
           ("Calor al mar (pérdida)", "condensador", c["Condensador"].L),
           ("Generador eléctrico", "turbina", c["Generador eléctrico"].D),
           ("Consumos propios", "auxiliares", c["Consumos propios (sin bomba de condensado)"].D)]
    return bl


def _estilo(ax):
    for s in ("top", "right", "left", "bottom"):
        ax.spines[s].set_visible(False)
    ax.set_xticks([])
    ax.set_yticks([])


def figura_grassmann(a: EP.AnalisisExergetico, carpeta: Path) -> Path:
    """Diagrama de Grassmann del ciclo completo, en % de la exergía de la electricidad de carga."""
    tot = a.E_carga
    bloques = [(et, g, 100.0 * v / tot) for et, g, v in _bloques(a)]
    salida = 100.0 * a.E_desc / tot
    fig, ax = plt.subplots(figsize=(ANCHO_INFORME_IN, 6.6))
    top = 100.0                 # borde superior fijo de la banda principal
    r_in = 4.0                  # radio interior de los codos
    y_fin = top - 100.0 - r_in - 10.0   # todas las bandas de pérdida terminan a la misma altura
    gap = 9.0                   # separación horizontal mínima entre salidas
    x = 14.0                    # primera salida
    resto = 100.0
    xs_banda = [0.0]
    ys_inf = [top - resto]
    y_fin_rotulo = None
    for et, g, d in bloques:
        B = top - resto         # borde inferior de la banda antes de esta salida
        col = COLOR_GRUPO[g]
        # Tramo horizontal de la banda principal hasta x (bajo él, la franja que va a salir).
        xs_banda += [x, x]
        ys_inf += [B, B + d]
        # Codo: franja de grosor d que gira 90° hacia abajo.
        ax.add_patch(Wedge((x, B - r_in), r_in + d, 0, 90, width=d, color=col, lw=0))
        x0 = x + r_in
        y_bajo = y_fin
        ax.add_patch(Rectangle((x0, y_bajo), d, B - r_in - y_bajo, color=col, lw=0))
        # Rótulo vertical bajo la banda (no la toca: queda 1,5 unidades más abajo).
        y_rot = y_bajo - 1.5
        ax.text(x0 + d / 2, y_rot, f"{et}  {d:.1f} %".replace(".", ","), rotation=90, ha="center",
                va="top", fontsize=8.5, color=GRIS_TXT)
        y_fin_rotulo = y_rot
        resto -= d
        if et == "Tanques de sal":
            x_alm = x0 + d + gap / 2
        x = x0 + d + max(gap, 0.0)
    # Banda principal: polígono entre el borde superior y el borde inferior escalonado.
    x_fin = x + 8.0
    xs_banda.append(x_fin)
    ys_inf.append(top - resto)
    poly = [(0.0, top)] + [(x_fin, top)] + list(zip(reversed(xs_banda), reversed(ys_inf)))
    ax.add_patch(Polygon(poly, closed=True, color=COLOR_BANDA, lw=0))
    # La parte que sale como electricidad neta, en color.
    ax.add_patch(Rectangle((x_fin, top - resto), 10.0, resto, color=COLOR_SALIDA, lw=0))
    ax.text(x_fin + 11.5, top - resto / 2, f"Electricidad neta a la red\n{salida:.1f} % (η_RT)".replace(".", ","),
            va="center", ha="left", fontsize=9.5, color=COLOR_SALIDA, fontweight="bold")
    ax.text(-1.5, top - 50.0, "Electricidad\nde carga\n100 %", va="center", ha="right", fontsize=9.5,
            color=GRIS_TXT)
    # Hitos intermedios: exergía almacenada y exergía que entra al ciclo de vapor.
    alm = 100.0 * (a.flujos["sal_al_GV"] + a.flujos["almacen_bajo"]) / tot
    ax.plot([x_alm, x_alm], [top, top + 4.0], color=GRIS_TXT, lw=0.8)
    ax.text(x_alm, top + 5.0, f"Exergía almacenada (sal y almacén bajo): {alm:.1f} %".replace(".", ","),
            ha="center", va="bottom", fontsize=8.5, color=GRIS_TXT)
    ax.set_xlim(-22.0, x_fin + 42.0)
    ax.set_ylim(y_fin_rotulo - 62.0, top + 12.0)
    ax.set_aspect("equal")
    _estilo(ax)
    # Los rótulos verticales miden lo mismo en puntos sea cual sea la escala, así que su largo en
    # unidades de datos depende del ancho de la figura. Se mide el rótulo más bajo ya dibujado y se
    # ajusta el límite inferior para que termine justo sobre la leyenda (se repite porque, con
    # aspecto igual, cambiar el límite cambia la escala).
    rotulos = [t for t in ax.texts if t.get_rotation() == 90]
    for _ in range(4):
        fig.canvas.draw()
        r = fig.canvas.get_renderer()
        y_min = min(ax.transData.inverted().transform((0, t.get_window_extent(r).y0))[1] for t in rotulos)
        ax.set_ylim(y_min - 3.0, top + 12.0)
    grupos = []
    for _, g, _ in bloques:
        if g not in grupos:
            grupos.append(g)
    for g in grupos:
        ax.fill([], [], color=COLOR_GRUPO[g], label=g.capitalize())
    leyenda(ax, ncol=4)
    return guardar(fig, carpeta / "h2_T2_4a_grassmann.png")


def figura_barras(a: EP.AnalisisExergetico, carpeta: Path) -> Path:
    """y_D por equipo (barras) con su eficiencia exergética ε anotada."""
    comps = sorted([c for c in a.componentes if c.D > 1e-6 * a.E_carga], key=lambda c: c.D)
    fig, ax = plt.subplots(figsize=(ANCHO_INFORME_IN, 6.4))
    yD = [100.0 * a.y_D(c) for c in comps]
    ax.barh(range(len(comps)), yD, color=[COLOR_GRUPO[c.grupo] for c in comps], height=0.7)
    ax.set_xscale("log")
    from matplotlib.ticker import FuncFormatter
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}".replace(".", ",")))
    xmax = max(yD)
    for i, (c, v) in enumerate(zip(comps, yD)):
        eps = (f"disipativo, + {100 * c.L / a.E_carga:.2f} % al mar".replace(".", ",") if c.disipativo else ("—" if c.eps in (None, 0.0) else f"ε = {c.eps * 100:.1f} %"))
        ax.text(v * 1.12, i, f"{v:.2f} %   {eps}".replace(".", ","), va="center", fontsize=8, color=GRIS_TXT)
    ax.set_yticks(range(len(comps)))
    ax.set_yticklabels([c.nombre for c in comps], fontsize=8)
    ax.set_xlim(min(yD) / 1.5, xmax * 12)
    ax.set_xlabel("Destrucción de exergía y_D = Ex_D / Ex_F,tot [%]\n(escala logarítmica)")
    ax.grid(color=GRIS_GRID, lw=0.8, axis="x")
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=GRIS_TXT)
    grupos = []
    for c in reversed(comps):
        if c.grupo not in grupos:
            grupos.append(c.grupo)
    for g in grupos:
        ax.fill([], [], color=COLOR_GRUPO[g], label=g.capitalize())
    leyenda(ax, ncol=4)
    return guardar(fig, carpeta / "h2_T2_4b_destruccion_equipos.png")


COLUMNAS = [
    Columna("nombre", "Equipo"),
    Columna("def_F", "Combustible (F)"),
    Columna("def_P", "Producto (P)"),
    Columna("F", "Ex_F [MWh/ciclo]", 1),
    Columna("P", "Ex_P [MWh/ciclo]", 1),
    Columna("D", "Ex_D [MWh/ciclo]", 1),
    Columna("L", "Ex_L [MWh/ciclo]", 1),
    Columna("eps", "ε [%]", 1, 100.0),
    Columna("yD", "y_D [%]", 2, 100.0),
    Columna("yDs", "y_D* [% de la destrucción total]", 1, 100.0),
]


def filas(a: EP.AnalisisExergetico) -> list[dict]:
    M = EP.J_POR_MWH
    out = []
    for c in a.componentes:
        out.append(dict(nombre=c.nombre, def_F=c.def_F, def_P=c.def_P, F=c.F / M, P=c.P / M, D=c.D / M,
                        L=c.L / M if c.L else None, eps=c.eps, yD=a.y_D(c), yDs=c.D / a.D_total))
    out.append(dict(nombre="Total", def_F="Electricidad de carga", def_P="Electricidad neta devuelta",
                    F=a.E_carga / M, P=a.E_desc / M, D=a.D_total / M, L=a.L_total / M,
                    eps=a.E_desc / a.E_carga, yD=a.D_total / a.E_carga, yDs=1.0))
    return out


def generar(carpeta: Path, carpeta_tablas: Path | None = None) -> list[Path]:
    carpeta.mkdir(parents=True, exist_ok=True)
    ref, cond = EP.base()
    a = EP.analizar(ref, cond)
    nota = ("Un ciclo de la batería: carga eléctrica y 8 h de descarga a 100 % de admisión, mar y estado muerto "
            "a 13,5 °C, BC solo antes del CAP3, tanque frío del pinch de 10 K. Ex_F,tot = electricidad de carga. "
            "El condensador es disipativo (sin producto); Ex_L es la exergía que se lleva el mar. ε total = η_RT.")
    tablas = escribir_ambas(carpeta_tablas or carpeta.parent / "tablas", "h2_T2_4_exergia", filas(a), COLUMNAS,
                            "Análisis exergético componente a componente (T2.4)", nota, ancho=True)
    with estilo_informe():
        figs = [figura_grassmann(a, carpeta), figura_barras(a, carpeta)]
    return figs + tablas


# ================================ T2.5: evitable / inevitable ==================================
COLUMNAS_EV = [
    Columna("nombre", "Equipo"),
    Columna("condicion", "Condición inevitable"),
    Columna("D", "Ex_D [MWh/ciclo]", 1),
    Columna("D_UN", "Ex_D inevitable [MWh/ciclo]", 1),
    Columna("D_AV", "Ex_D evitable [MWh/ciclo]", 1),
    Columna("frac_AV", "Evitable [% de su Ex_D]", 1, 100.0),
    Columna("yD_AV", "Evitable [% de la carga]", 2, 100.0),
]


def figura_evitable(div, a: EP.AnalisisExergetico, carpeta: Path) -> Path:
    """Barras apiladas: destrucción inevitable y evitable de cada equipo dominante (% de la carga)."""
    fig, axs = plt.subplots(2, 1, figsize=(ANCHO_INFORME_IN, 4.6), gridspec_kw={"height_ratios": [1.0, 2.0]})
    # Las resistencias son un orden de magnitud mayores: panel propio para que GV y BP se lean.
    for ax, sel in zip(axs, (["Resistencias"], ["Generador de vapor", "Turbina BP"])):
        ds = [d for d in div if d.nombre in sel]
        for i, d in enumerate(ds):
            un, av = 100 * d.D_UN / a.E_carga, 100 * d.D_AV / a.E_carga
            ax.barh(i, un, color="#bdbdbd", height=0.55, label="Inevitable" if i == 0 else None)
            ax.barh(i, av, left=un, color=COLOR_EVITABLE, height=0.55,
                    label="Evitable" if i == 0 else None)
            ax.text(un + av + 0.02 * (un + av) + 0.01, i,
                    f"{av:.2f} % evitable\n({d.frac_AV * 100:.1f} % de su Ex_D)".replace(".", ","),
                    va="center", ha="left", fontsize=8, color=GRIS_TXT)
        ax.set_yticks(range(len(ds)))
        ax.set_yticklabels([d.nombre for d in ds], fontsize=9)
        tot = max(100 * d.D / a.E_carga for d in ds)
        ax.set_xlim(0, tot * 1.6)
        ax.set_ylim(-0.6, len(ds) - 0.4)
        ax.set_xlabel("Ex_D / Ex_F,tot [%]")
        ax.grid(color=GRIS_GRID, lw=0.8, axis="x")
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.tick_params(colors=GRIS_TXT)
    leyenda(axs[1], ncol=2)
    return guardar(fig, carpeta / "h2_T2_5_evitable.png")


def generar_evitable(carpeta: Path, carpeta_tablas: Path | None = None) -> list[Path]:
    from ciclo import exergia_evitable as EV
    carpeta.mkdir(parents=True, exist_ok=True)
    ref, cond = EP.base()
    a = EP.analizar(ref, cond)
    div = EV.dividir(ref, cond, a)
    M = EP.J_POR_MWH
    filas_ev = [dict(nombre=d.nombre, condicion=d.condicion, D=d.D / M, D_UN=d.D_UN / M, D_AV=d.D_AV / M,
                     frac_AV=d.frac_AV, yD_AV=d.D_AV / a.E_carga) for d in div]
    nota = ("Método de Tsatsaronis y Park (2002): Ex_D^UN = Ex_P·(Ex_D/Ex_P)^UN con el equipo aislado en sus "
            "condiciones inevitables. Un ciclo a 100 % de admisión, mar 13,5 °C.")
    tablas = escribir_ambas(carpeta_tablas or carpeta.parent / "tablas", "h2_T2_5_evitable", filas_ev, COLUMNAS_EV,
                            "Destrucción evitable e inevitable de los equipos dominantes (T2.5)", nota, ancho=True)
    with estilo_informe():
        figs = [figura_evitable(div, a, carpeta)]
    return figs + tablas
