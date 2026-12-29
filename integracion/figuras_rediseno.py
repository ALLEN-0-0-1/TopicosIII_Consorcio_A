"""Figuras y tablas de T3.5 y T3.7 (llamar generar() desde scripts/generar_figuras.py).

h3_T3_5a_compuestas       curvas compuestas en el plano del factor de Carnot, con el área que se destruye
h3_T3_5b_gran_compuesta   gran compuesta exergética
h3_T3_5c_contraste        objetivo contra red diseñada
h3_T3_5_contraste         datos de la figura c y diferencia con el objetivo
h3_T3_7_comparacion       la planta antes y después
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ciclo import exergia_planta as EP  # noqa: E402
from integracion import colocacion as L  # noqa: E402
from integracion import pinch as P  # noqa: E402
from integracion import pinch_exergetico as X  # noqa: E402
from integracion import red as R  # noqa: E402
from integracion import rediseno as D  # noqa: E402
from integracion import valor_bomba_calor as V  # noqa: E402
from integracion.figuras_pinch import AZUL, GRIS, NARANJO, ROJO, _coma, _estilo  # noqa: E402
from parametros import dato, supuesto  # noqa: E402
from salidas.figuras import ANCHO_INFORME_IN, estilo_informe, guardar, leyenda  # noqa: E402
from salidas.tablas import Columna, escribir_ambas  # noqa: E402

K0 = 273.15
VERDE = "#3a9a8f"


@dataclass
class Caso:
    antes: D.Planta
    sin_recuperar: D.Planta      # generador nuevo, purga y generador eléctrico sin recuperar
    despues: D.Planta
    T0: float
    bomba: V.Valor | None        # lo que se ahorra al retirar la bomba de calor


def resolver() -> Caso:
    ref, cond = EP.base()
    b = R.betas(ref, cond, supuesto("descarga", "caudal_admision_frac"), dato("unidad", "agua_mar", "T_media_C") + K0)
    d = L.diseno_gv()
    rep = "precal_CAP3" if L.claves_diseno() else "ninguno"
    bomba = None if L.claves_diseno() else V.evaluar(L.evaluar(ref, cond, ("E3",)), L.evaluar(ref, cond, ()))
    return Caso(D.evaluar(ref, cond, "Antes (Hito 2)", "serie", None, b, False),
                D.evaluar(ref, cond, "Sin recuperar", d["arreglo"], d["T_fria"], b, False, reparto=rep),
                D.evaluar(ref, cond, "Después", d["arreglo"], d["T_fria"], b, True, reparto=rep),
                supuesto("estado_muerto", "T_C") + K0, bomba)


def figura_compuestas(caso: Caso, carpeta: Path) -> Path:
    o = caso.despues.objetivo
    n = lambda T: 1.0 - caso.T0 / np.asarray(T)  # noqa: E731
    fig, ax = plt.subplots(figsize=(ANCHO_INFORME_IN, 4.4))
    H, T = (np.array(x) for x in zip(*P.compuesta(o.corrientes, True)))
    h, t = (np.array(x) for x in zip(*P.compuesta(o.corrientes, False)))
    x = np.unique(np.concatenate([H, h]))
    # Los cambios de fase son tramos horizontales: H crece y T no, así que se puede interpolar en H.
    ax.fill_between(x / 1e6, n(np.interp(x, H, T)), n(np.interp(x, h, t)), color="#f3d9b1", lw=0,
                    label=f"Exergía destruida: {_coma(o.D / 1e6)} MW")
    ax.plot(H / 1e6, n(T), color=ROJO, lw=1.8, label="Calientes, con la sal")
    ax.plot(h / 1e6, n(t), color=AZUL, lw=1.8, label="Frías, con el mar")
    ax.set_xlabel("Flujo de calor acumulado [MW]")
    ax.set_ylabel("Factor de Carnot [-]")
    ax.set_ylim(bottom=0)
    ax.yaxis.set_major_formatter(lambda v, _: _coma(v, 1))
    _estilo(ax)
    leyenda(ax, ncol=2)
    ruta = guardar(fig, carpeta / "h3_T3_5a_compuestas.png")
    plt.close(fig)
    return ruta


def figura_gran_compuesta(caso: Caso, carpeta: Path) -> Path:
    r = caso.despues.objetivo.pinch
    q, e = np.array(X.gran_compuesta_exergetica(r, caso.T0)).T
    ep = X.factor_carnot(r.T_pliegue, caso.T0)
    fig, axs = plt.subplots(1, 2, figsize=(ANCHO_INFORME_IN, 4.2))
    for ax in axs:
        ax.plot(q / 1e6, e, color=AZUL, lw=1.8, label="Gran compuesta exergética")
        ax.plot([0], [ep], "o", color=ROJO, ms=6, clip_on=False, zorder=5, label=f"Pliegue (factor {_coma(ep, 2)})")
        ax.set_xlabel("Calor de la cascada [MW]")
        ax.yaxis.set_major_formatter(lambda v, _: _coma(v, 1))
        _estilo(ax)
        leyenda(ax, ncol=1)
    axs[0].set_ylabel("Factor de Carnot desplazado [-]")
    axs[0].set_title("Escala completa")
    axs[0].set_xlim(left=0)
    axs[1].set_title("Detalle del tren de regeneración")
    axs[1].set_xlim(0, 45)
    axs[1].set_ylim(0.03, 0.46)
    axs[1].yaxis.set_major_locator(plt.MultipleLocator(0.1))
    ruta = guardar(fig, carpeta / "h3_T3_5b_gran_compuesta.png")
    plt.close(fig)
    return ruta


GRUPOS = (("generador", "Generador de vapor", ROJO), ("regeneracion", "Tren de regeneración", NARANJO),
          ("condensador", "Condensador", AZUL), ("auxiliares", "Purga y reposición", VERDE))


def figura_contraste(caso: Caso, carpeta: Path) -> Path:
    ps = (caso.sin_recuperar, caso.despues)
    y = (2, 1, 0)
    fig, ax = plt.subplots(figsize=(ANCHO_INFORME_IN, 3.0))
    obj = caso.despues.objetivo.D / 1e6
    ax.barh(y[0], obj, 0.55, color=GRIS, label="Objetivo")
    for yi, p in zip(y[1:], ps):
        x = 0.0
        for k, s, col in GRUPOS:
            v = getattr(p.diseno, k) / 1e6
            ax.barh(yi, v, 0.55, left=x, color=col, edgecolor="white", lw=0.8, label=s if yi == 1 else None)
            x += v
    ax.axvspan(0.95 * obj, 1.05 * obj, color="#dddddd", zorder=0, lw=0, label="Objetivo ± 5 %")
    ax.set_yticks(y)
    ax.set_yticklabels(["Objetivo", "Red sin recuperar\nla purga", "Red final"])
    ax.set_xlabel("Exergía destruida por transferencia de calor [MW]")
    _estilo(ax)
    ax.grid(axis="y", visible=False)
    leyenda(ax, ncol=3)
    ruta = guardar(fig, carpeta / "h3_T3_5c_contraste.png")
    plt.close(fig)
    return ruta


def tablas(caso: Caso, carpeta: Path) -> list[Path]:
    filas = []
    for p in (caso.antes, caso.sin_recuperar, caso.despues):
        n = {"Antes (Hito 2)": "Hito 2, sin recuperar la purga", "Sin recuperar": "Recalentador dividido, sin recuperar la purga",
             "Después": "Red final"}[p.nombre]
        d = p.diseno
        filas.append(dict(n=n, o=p.objetivo.D, g=d.generador, r=d.regeneracion, c=d.condensador, a=d.auxiliares,
                          t=d.termica, e=100 * p.exceso, dp=d.presion))
    res = escribir_ambas(
        carpeta, "h3_T3_5_contraste", filas,
        [Columna("n", "Red"), Columna("o", "Objetivo [MW]", 1, 1e-6), Columna("g", "Generador de vapor [MW]", 1, 1e-6),
         Columna("r", "Tren de regeneración [MW]", 1, 1e-6), Columna("c", "Condensador [MW]", 1, 1e-6),
         Columna("a", "Purga y reposición [MW]", 1, 1e-6), Columna("t", "Total diseñado [MW]", 1, 1e-6),
         Columna("e", "Sobre el objetivo [%]", 1), Columna("dp", "Caídas de presión, aparte [MW]", 1, 1e-6)],
        "Destrucción de exergía: objetivo contra red diseñada",
        "El objetivo es el área entre las curvas compuestas en el plano de Carnot, con los servicios mínimos. La red "
        "diseñada viene del balance de exergía de cada equipo.", ancho=True)
    a, b = caso.antes, caso.despues
    K = K0
    f = lambda n, u, va, vb, d=1: dict(n=n, u=u, a=_coma(va, d), b=_coma(vb, d), c=("+" if vb >= va else "−") +  # noqa: E731
                                       _coma(abs(vb - va), d))
    J = 3.6e9
    filas = [f("Servicio caliente (sal)", "MW", a.QH / 1e6, b.QH / 1e6), f("Servicio frío (mar)", "MW", a.QC / 1e6, b.QC / 1e6),
             f("Tanque frío", "°C", a.gv.T_fria - K, b.gv.T_fria - K), f("ΔT mínimo sal-agua", "K", a.gv.dT_minimo, b.gv.dT_minimo),
             f("Sal", "kt", a.masa_sal / 1e6, b.masa_sal / 1e6, 2),
             f("Exergía destruida al transferir calor", "MW", a.diseno.termica / 1e6, b.diseno.termica / 1e6),
             f("Destrucción y pérdidas de toda la planta", "MWh por ciclo", a.irreversibilidad / J, b.irreversibilidad / J, 0),
             f("Eficiencia exergética global", "%", 100 * a.eta, 100 * b.eta, 2),
             f("Potencia a la red", "MW", a.P / 1e6, b.P / 1e6),
             f("Área del generador de vapor", "m²", a.area_gv, b.area_gv, 0),
             f("Área de los recuperadores", "m²", a.area_recuperacion, b.area_recuperacion, 0),
             f("Costo anualizado de sal, tanques y red", "MUSD/año", a.costo / 1e6, b.costo / 1e6, 2)]
    if caso.bomba:
        x = caso.bomba.CRF * caso.bomba.inversion / 1e6
        filas.append(f("Costo anualizado mínimo de la bomba de calor y su almacén", "MUSD/año", x, 0.0, 2))
    res += escribir_ambas(
        carpeta, "h3_T3_7_comparacion", filas,
        [Columna("n", "Magnitud"), Columna("u", "Unidad"), Columna("a", "Antes"), Columna("b", "Después"), Columna("c", "Cambio")],
        "La planta antes y después de la integración energética",
        f"100 % de admisión y mar a 13,5 °C. Los dos casos incluyen reposición, purga y bombas de circulación, que el Hito 2 no contaba. El "
        f"servicio caliente mínimo es {_coma(b.objetivo.QH / 1e6)} MW. En esta batería la eficiencia exergética global es "
        "igual a la de ida y vuelta.", ancho=True)
    return res


def generar(carpeta: Path, carpeta_tablas: Path) -> list[Path]:
    Path(carpeta).mkdir(parents=True, exist_ok=True)
    caso = resolver()
    with estilo_informe():
        figs = [figura_compuestas(caso, carpeta), figura_gran_compuesta(caso, carpeta), figura_contraste(caso, carpeta)]
    return figs + tablas(caso, carpeta_tablas)
