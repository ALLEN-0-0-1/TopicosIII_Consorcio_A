"""Figuras y tablas de T3.3 (llamar generar() desde scripts/generar_figuras.py).

h3_T3_3a_malla           diagrama de malla de la red, con el equipo que elimina la evolución
h3_T3_3b_carga_parcial   agua de alimentación y área necesaria a otras admisiones
h3_T3_3_red              equipos de la red adoptada
h3_T3_3_unidades         número de unidades: mínimo, propuesta y evolucionada
h3_T3_3_evoluciones      qué se gana y qué se sacrifica
h3_T3_3_operabilidad     datos de la figura b
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ciclo import exergia_planta as EP  # noqa: E402
from integracion import colocacion as L  # noqa: E402
from integracion import optimo_dT as O  # noqa: E402
from integracion import red as R  # noqa: E402
from integracion.figuras_pinch import AZUL, GRIS, NARANJO, ROJO, _coma, _estilo  # noqa: E402
from parametros import dato, supuesto  # noqa: E402
from salidas.figuras import ANCHO_INFORME_IN, estilo_informe, guardar, leyenda  # noqa: E402
from salidas.tablas import Columna, escribir_ambas  # noqa: E402

K0 = 273.15
ADMISIONES = (0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
VERDE = "#3a9a8f"


@dataclass
class Caso:
    inicial: R.Red
    final: R.Red                         # después de la evolución adoptada
    dividido: O.Resultado                # costo con el tramo frío del recalentador
    serie: O.Resultado                   # sin él, mismo tanque frío
    parcial: list[R.CargaParcial]
    T_BAA: float                         # K, agua que sale de la bomba de alimentación


def resolver() -> Caso:
    ref, cond = EP.base()
    m, T = supuesto("descarga", "caudal_admision_frac"), dato("unidad", "agua_mar", "T_media_C") + K0
    d = L.diseno_gv()
    if d["arreglo"] != "dividido":
        raise ValueError("El diagrama de malla de T3.3 está dibujado para el recalentador dividido")
    b, col = R.betas(ref, cond, m, T), L.resolver(ref, cond, L.claves_diseno(), m, T)
    ini, fin = (R.armar(col, ref.cfg, b, d["arreglo"], d["T_fria"], a) for a in (True, False))
    A = sum(c.A for c in fin.cruces if c.caliente == "Sal")
    pt = col.pp.turbina
    return Caso(ini, fin, *(O.evaluar(pt, ref.cfg, d["T_fria"], a) for a in ("dividido", "serie")),
                [R.carga_parcial(ref, cond, x, T, d["T_fria"], A) for x in ADMISIONES], pt.estados["salida_BAA"].T)


def figura_malla(caso: Caso, carpeta: Path) -> Path:
    """Calientes de izquierda a derecha, frías de derecha a izquierda. El eje horizontal es solo orden."""
    c = caso.inicial.cruces
    alm = next((x for x in c if x.subred == "Almacén bajo"), None)
    t = lambda K: _coma(K - K0, 0)  # noqa: E731
    fig, ax = plt.subplots(figsize=(ANCHO_INFORME_IN, 5.4))
    ax.axis("off")
    ax.set_xlim(-6, 108)
    ax.set_ylim(-0.7, 9.4)
    linea = lambda x1, x2, y, col, ls="-": ax.plot([x1, x2], [y, y], color=col, lw=1.8, ls=ls, zorder=1)  # noqa: E731
    Y = dict(sal=8.2, sal2=7.2, gen=6.1, purga=5.1, alm=4.2, agua=2.8, rh=1.6, rep=0.4)
    # Corrientes. Donde la sal se divide hay dos ramas.
    for a, b in ((11, 14), (29, 43), (57, 64)):
        linea(a, b, Y["sal"], ROJO)
    for a, b in ((14, 29), (43, 57)):
        for y in (Y["sal"], Y["sal2"]):
            linea(a, b, y, ROJO)
        for x in (a, b):
            ax.plot([x, x], [Y["sal2"], Y["sal"]], color=ROJO, lw=1.8, zorder=1)
    linea(76, 101, Y["purga"], ROJO)
    linea(90, 101, Y["gen"], ROJO)
    if alm:
        linea(71, 78, Y["alm"], ROJO)
    linea(11, 84, Y["agua"], AZUL)
    linea(11, 57, Y["rh"], AZUL)
    linea(78, 101, Y["rep"], AZUL)
    # Rótulos de corriente y temperaturas en los extremos.
    izq = (("sal", f"Sal\n{t(c[0].T_cal[0])} °C"), ("agua", f"Vapor vivo\n{t(c[0].T_fri[1])} °C"),
           ("rh", f"Recalentado\n{t(c[1].T_fri[1])} °C"))
    for k, s in izq:
        ax.text(10, Y[k], s, ha="right", va="center", fontsize=8)
    ax.text(65, Y["sal"], f"{t(c[5].T_cal[1])} °C", va="center", fontsize=8)
    ax.text(58, Y["rh"], f"{t(c[4].T_fri[0])} °C", va="center", fontsize=8)
    ax.text(79, Y["agua"] - 0.85, f"Alimentación\n{t(caso.T_BAA)} °C", ha="center", va="top", fontsize=8)
    ax.text(75, Y["purga"], f"Purga\n{t(c[8].T_cal[0])} °C", ha="right", va="center", fontsize=8)
    ax.text(89, Y["gen"], f"Generador\n{t(c[6].T_cal[0])} °C", ha="right", va="center", fontsize=8)
    if alm:
        ax.text(70, Y["alm"], f"Almacén\nbajo\n{t(alm.T_cal[0])} °C", ha="right", va="center", fontsize=8)
    ax.text(102, Y["rep"], f"{t(c[6].T_fri[0])} °C", va="center", fontsize=8)
    ax.text(77, Y["rep"], f"Reposición\n{t(c[7].T_fri[1])} °C", ha="right", va="center", fontsize=8)
    # Cruces: x, corriente caliente, corriente fría, número, color.
    cruces = ((18, "sal", "agua", 1), (24, "sal2", "rh", 2), (35, "sal", "agua", 3), (47, "sal", "agua", 4),
              (53, "sal2", "rh", 5), (59.8, "sal", "agua", 6), (94, "gen", "rep", 7), (88, "purga", "rep", 8)) + (((74, "alm", "agua", alm.n),) if alm else ())
    for x, h, f, n in cruces:
        ax.plot([x, x], [Y[f], Y[h]], color=GRIS, lw=1.1, zorder=2)
        for y in (Y[h], Y[f]):
            ax.text(x, y, str(n), ha="center", va="center", fontsize=8, zorder=4,
                    bbox=dict(boxstyle="circle,pad=0.25", fc="white", ec=GRIS, lw=1.1))
        ax.text(x, Y[f] - 0.32, f"{_coma(c[n - 1].Q / 1e6)}", ha="center", va="top", fontsize=8, color=GRIS)
    # Equipo que se elimina: calienta la parte de la alimentación que repone la purga.
    ax.plot([80, 80], [Y["agua"], Y["purga"]], color=NARANJO, lw=1.3, ls="--", zorder=2)
    for y in (Y["purga"], Y["agua"]):
        ax.text(80, y, "9", ha="center", va="center", fontsize=8, color=NARANJO, zorder=4,
                bbox=dict(boxstyle="circle,pad=0.25", fc="white", ec=NARANJO, lw=1.3, ls="--"))
    ax.text(80, Y["agua"] - 0.32, _coma(c[8].Q / 1e6), ha="center", va="top", fontsize=8, color=NARANJO)
    # Calentadores existentes, desaireador y enfriadores.
    for x, y, s in ((66.5, "agua", "R"), (82.5, "rep", "R"), (99, "purga", "E"), (99, "gen", "E")):
        ax.text(x, Y[y], s, ha="center", va="center", fontsize=8, zorder=4,
                bbox=dict(boxstyle="square,pad=0.3", fc="#e6e6e6", ec=GRIS, lw=1.0))
    # Pliegue sal-agua.
    ax.plot([41, 41], [Y["rh"] - 0.7, Y["sal"] + 0.5], color="black", lw=1.1, ls=(0, (5, 3)), zorder=0)
    ax.text(41, Y["sal"] + 0.6, f"Pliegue: sal {t(c[2].T_cal[1])} °C, agua {t(c[2].T_fri[0])} °C", ha="center",
            va="bottom", fontsize=8)
    for col, s, ls, mk in ((ROJO, "Corriente caliente", "-", None), (AZUL, "Corriente fría", "-", None),
                           (GRIS, "Intercambiador nuevo, calor en MW", "-", "o"),
                           (NARANJO, "Se elimina en la evolución", "--", "o"),
                           (GRIS, "R: tren existente   E: enfriador", "", "s")):
        ax.plot([], [], color=col, ls=ls, lw=1.6, marker=mk, mfc="#e6e6e6" if mk == "s" else "white", label=s)
    leyenda(ax, ncol=2)
    ruta = guardar(fig, carpeta / "h3_T3_3a_malla.png")
    plt.close(fig)
    return ruta


def figura_parcial(caso: Caso, carpeta: Path) -> Path:
    p = caso.parcial
    x = [100 * i.m_frac for i in p]
    fig, axs = plt.subplots(1, 2, figsize=(ANCHO_INFORME_IN, 4.2))
    for f, col, s in ((lambda i: i.T_sat, VERDE, "Saturación en el domo"),
                      (lambda i: i.T_crh, NARANJO, "Entrada al recalentador"),
                      (lambda i: i.T_alim, AZUL, "Agua de alimentación")):
        axs[0].plot(x, [f(i) - K0 for i in p], "-o", ms=4, color=col, lw=1.8, label=s)
    axs[0].axhline(dato("consorcio_a", "sal_solar", "T_congelacion_C"), color=ROJO, ls="--", lw=1.3,
                   label="Congelación de la sal")
    axs[0].set_ylabel("Temperatura [°C]")
    axs[1].plot(x, [100 * i.area_rel for i in p], "-o", ms=4, color=GRIS, lw=1.8, label="Área necesaria con sal a 300 °C")
    axs[1].plot(x, [100 * i.recirculacion for i in p], "-o", ms=4, color=AZUL, lw=1.8,
                label="Recirculación de agua del domo")
    axs[1].set_ylabel("% del área o de la alimentación")
    for ax in axs:
        ax.set_xlabel("Admisión de la turbina [%]")
        _estilo(ax)
        leyenda(ax, ncol=1)
    ruta = guardar(fig, carpeta / "h3_T3_3b_carga_parcial.png")
    plt.close(fig)
    return ruta


def tablas(caso: Caso, carpeta: Path) -> list[Path]:
    fin, ini = caso.final, caso.inicial
    res = escribir_ambas(
        carpeta, "h3_T3_3_red",
        [dict(n=c.n, s=c.subred, a=f"{c.caliente} a {c.fria.lower()}", Q=c.Q, h1=c.T_cal[0] - K0, h2=c.T_cal[1] - K0,
              c1=c.T_fri[0] - K0, c2=c.T_fri[1] - K0, d=c.dT_min, A=c.A) for c in fin.cruces],
        [Columna("n", "N.º", 0), Columna("s", "Subred"), Columna("a", "Cruce"), Columna("Q", "Calor [MW]", 2, 1e-6),
         Columna("h1", "Caliente entra [°C]", 1), Columna("h2", "Caliente sale [°C]", 1),
         Columna("c1", "Fría entra [°C]", 1), Columna("c2", "Fría sale [°C]", 1), Columna("d", "ΔT mínimo [K]", 1),
         Columna("A", "Área [m²]", 0)],
        "Red de intercambiadores después de la evolución",
        f"El generador de vapor va en {O.trenes()} trenes iguales en paralelo: el calor y el área son la suma de todos.",
        ancho=True)
    filas = []
    for a, b in zip(ini.subredes, fin.subredes):
        filas.append(dict(n=a.nombre, N=len(a.corrientes) + len(a.servicios), u=a.minimo, p=a.unidades, l=a.lazos,
                          uf=b.minimo, pf=b.unidades))
    res += escribir_ambas(
        carpeta, "h3_T3_3_unidades", filas,
        [Columna("n", "Subred"), Columna("N", "Corrientes y servicios", 0), Columna("u", "Mínimo", 0),
         Columna("p", "Red inicial", 0), Columna("l", "Lazos", 0), Columna("uf", "Mínimo tras la evolución", 0),
         Columna("pf", "Red final", 0)],
        "Número de unidades de la red",
        f"U = N - 1 en cada subred. En el generador de vapor, con recuperación máxima el mínimo es {ini.minimo_mer}: dos a "
        "cada lado del pliegue. Las otras dos separan el evaporador del sobrecalentador (el domo) y el economizador "
        "en dos tramos.", ancho=True)
    a, b, s, d = ini.purga, fin.purga, caso.serie, caso.dividido
    inv = lambda p: sum(e.inversion for e in p.equipos)  # noqa: E731
    res += escribir_ambas(
        carpeta, "h3_T3_3_evoluciones",
        [dict(n="Quitar el n.º 9, purga a alimentación", r="Sí", g=f"Un equipo de 200 bar menos y {_coma((inv(a) - inv(b)) / 1e3, 0)} "
              "mil USD menos de inversión", s=f"{_coma((a.Q - b.Q) / 1e6, 2)} MW de calor y {_coma((a.dP - b.dP) / 1e6, 2)} MW "
              "eléctricos en descarga", v=b.neto - a.neto),
         dict(n="Quitar el n.º 5, tramo frío del recalentador", r="No", g="Una rama de sal y dos equipos menos",
              s=f"El ΔT mínimo cae de {_coma(d.dT_min)} a {_coma(s.dT_min)} K y el área sube "
                f"{_coma(s.area - d.area, 0)} m²", v=-(s.total - d.total))],
        [Columna("n", "Evolución"), Columna("r", "¿Se adopta?"), Columna("g", "Qué se gana"), Columna("s", "Qué se sacrifica"),
         Columna("v", "Efecto neto [miles de USD/año]", 1, 1e-3)],
        "Evoluciones de la red", "Efecto neto positivo: la planta gana dinero con el cambio.", ancho=True)
    res += escribir_ambas(
        carpeta, "h3_T3_3_operabilidad",
        [dict(m=100 * i.m_frac, a=i.T_alim - K0, sat=i.T_sat - K0, c=i.T_crh - K0,
              u="Sí" if i.tramo_frio_util else "No", A=100 * i.area_rel, r=100 * i.recirculacion) for i in caso.parcial],
        [Columna("m", "Admisión [%]", 0), Columna("a", "Agua de alimentación [°C]", 1), Columna("sat", "Saturación [°C]", 1),
         Columna("c", "Entrada al recalentador [°C]", 1), Columna("u", "¿Sirve el tramo frío?"),
         Columna("A", "Área necesaria [% de la instalada]", 0), Columna("r", "Recirculación [% de la alimentación]", 1)],
        "El generador de vapor a otras admisiones",
        "Presión deslizante, sal de 565 a 300 °C. La recirculación lleva el agua a "
        f"{_coma(dato('consorcio_a', 'sal_solar', 'T_congelacion_C') + supuesto('rediseno', 'margen_congelamiento_K'), 0)} °C "
        "antes de tocar tubos con sal.", ancho=True)
    return res


def generar(carpeta: Path, carpeta_tablas: Path) -> list[Path]:
    Path(carpeta).mkdir(parents=True, exist_ok=True)
    caso = resolver()
    with estilo_informe():
        figs = [figura_malla(caso, carpeta), figura_parcial(caso, carpeta)]
    return figs + tablas(caso, carpeta_tablas)
