"""Figuras y tablas de T3.1 (llamar generar() desde scripts/generar_figuras.py).

h3_T3_1a_compuestas          curvas compuestas de la descarga (todas las corrientes)
h3_T3_1b_gran_compuesta      gran compuesta de la descarga, con el pliegue
h3_T3_1c_extracciones        segunda pasada: COP real contra COP de equilibrio en cada calentador
h3_T3_1_corrientes_*         tablas de corrientes de descarga y de carga
h3_T3_1_tabla_problema       tabla de problema completa de la descarga (solo CSV: es larga)
h3_T3_1_objetivos            servicios mínimos según ΔT_mín y según las contribuciones por equipo
h3_T3_1_extracciones         costo en potencia de cada extracción
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from almacenamiento import generador_vapor as GV  # noqa: E402
from ciclo import carga as CG  # noqa: E402
from ciclo import condensador_planta as CP  # noqa: E402
from ciclo import exergia_planta as EP  # noqa: E402
from integracion import corrientes as C  # noqa: E402
from integracion import pinch as P  # noqa: E402
from integracion import servicios as S  # noqa: E402
from parametros import dato, supuesto  # noqa: E402
from salidas.figuras import ANCHO_INFORME_IN, estilo_informe, guardar, leyenda  # noqa: E402
from salidas.tablas import Columna, escribir_ambas, escribir_tabla  # noqa: E402

K0 = 273.15
ROJO, AZUL, GRIS, NARANJO = "#d1495b", "#1f5fa8", "#555555", "#e9a03b"
DT_BARRIDO = (0.0, 5.0, 10.0, 15.0, 20.0)   # K, sensibilidad del objetivo a un ΔT_mín único


@dataclass
class Caso:
    """Todo lo que necesitan las figuras y tablas, resuelto una sola vez."""
    rt: CG.CicloRT
    gv: GV.PerfilGV
    descarga: list[P.Corriente]
    descarga_ciclo: list[P.Corriente]    # sin tratamiento de agua ni auxiliares
    carga: list[P.Corriente]
    Q_sal_ciclo: float                   # W de sal del modelo del Hito 2
    valores: list[S.ValorExtraccion]


def resolver(m_frac: float | None = None, T_mar: float | None = None) -> Caso:
    ref, cond = EP.base()
    m_frac = supuesto("descarga", "caudal_admision_frac") if m_frac is None else m_frac
    T_mar = dato("unidad", "agua_mar", "T_media_C") + K0 if T_mar is None else T_mar
    rt = CG.evaluar(ref, cond, "precal_CAP3", m_frac=m_frac, T_mar=T_mar)
    pt = CP.resolver_con_mar(ref, cond, m_frac, T_mar, op=CG.operacion_reparto("precal_CAP3")).turbina
    gv = GV.perfil_de_punto(pt, ref.cfg, T_fria=rt.T_fria)
    return Caso(rt, gv, C.descarga(pt, ref.cfg, gv, T_bajo=rt.T_bajo),
                C.descarga(pt, ref.cfg, gv, con_auxiliares=False, T_bajo=rt.T_bajo),
                C.carga(rt), pt.Q_vapor, S.valor_extracciones(ref, cond, m_frac, T_mar))


def Q_sal_sin_recuperar(caso: Caso) -> float:
    """W de servicio caliente si la reposición se calienta por completo desde afuera y la purga se bota."""
    extra = sum(c.Q for c in caso.descarga if c.grupo == "tratamiento de agua" and not c.caliente)
    return caso.Q_sal_ciclo + extra


def _estilo(ax):
    ax.grid(color="#e3e3e3", lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)


def _coma(x: float, d: int = 1) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def figura_compuestas(caso: Caso, carpeta: Path) -> Path:
    r = P.tabla_problema(caso.descarga)
    cal, fri = P.curvas_compuestas(r)
    fig, ax = plt.subplots(figsize=(ANCHO_INFORME_IN, 4.2))
    for pts, col, txt in ((cal, ROJO, "Calientes (extracciones, escapes, purga)"),
                          (fri, AZUL, "Frías (condensado, alimentación, vapor)")):
        H, T = np.array(pts).T
        ax.plot(H / 1e6, T - K0, color=col, lw=2, label=txt)
    ax.set_xlabel("Flujo de calor acumulado [MW]")
    ax.set_ylabel("Temperatura [°C]")
    ax.set_title(f"Descarga: servicio caliente mínimo {_coma(r.QH_min / 1e6)} MW, "
                 f"servicio frío mínimo {_coma(r.QC_min / 1e6)} MW")
    _estilo(ax)
    leyenda(ax, ncol=2)
    ruta = guardar(fig, carpeta / "h3_T3_1a_compuestas.png")
    plt.close(fig)
    return ruta


def figura_gran_compuesta(caso: Caso, carpeta: Path) -> Path:
    r = P.tabla_problema(caso.descarga)
    T, q = np.array(r.gran_compuesta).T
    fig, axs = plt.subplots(1, 2, figsize=(ANCHO_INFORME_IN, 4.2))
    for ax in axs:
        ax.plot(q / 1e6, T - K0, color=AZUL, lw=1.8, label="Gran compuesta")
        ax.plot([0.0], [r.T_pliegue - K0], "o", color=ROJO, ms=6, clip_on=False, zorder=5,
                label=f"Pliegue ({_coma(r.T_pliegue - K0)} °C)")
        ax.set_xlabel("Calor de la cascada [MW]")
        _estilo(ax)
        leyenda(ax, ncol=1)
    axs[0].set_ylabel("Temperatura desplazada [°C]")
    axs[0].set_title("Escala completa")
    axs[0].set_xlim(left=0)
    axs[1].set_title("Detalle del tren de regeneración")
    axs[1].set_xlim(0, 45)
    axs[1].set_ylim(25, 270)
    ruta = guardar(fig, carpeta / "h3_T3_1b_gran_compuesta.png")
    plt.close(fig)
    return ruta


def figura_extracciones(caso: Caso, carpeta: Path) -> Path:
    v = caso.valores
    x = np.arange(len(v))
    fig, axs = plt.subplots(2, 1, figsize=(ANCHO_INFORME_IN, 6.2))
    b = [i.beta for i in v]
    axs[0].bar(x, b, 0.55, color=AZUL, label="Potencia recuperada por MW de calor reemplazado")
    for xi, bi in zip(x, b):
        axs[0].text(xi, bi + 0.006, _coma(bi, 2), ha="center", va="bottom", fontsize=8.5, color=GRIS)
    axs[0].set_ylabel("β [MW eléctrico/MW térmico]")
    axs[0].set_ylim(0, max(b) * 1.18)
    for dx, vals, col, txt in ((-0.19, [i.COP for i in v], NARANJO, "COP de la bomba de calor hacia ese nivel"),
                               (0.19, [i.COP_eq for i in v], GRIS, "COP de equilibrio frente a las resistencias")):
        axs[1].bar([xi + dx for xi, c in zip(x, vals) if c], [c for c in vals if c], 0.36, color=col, label=txt)
        for xi, c in zip(x, vals):
            if c:
                axs[1].text(xi + dx, c + 0.15, _coma(c, 2), ha="center", va="bottom", fontsize=8.5, color=GRIS)
            elif col == NARANJO:
                axs[1].text(xi + dx, 0.25, "> 200 °C", ha="center", va="bottom", rotation=90, fontsize=8.5, color=GRIS)
    axs[1].set_ylabel("COP [-]")
    axs[1].set_ylim(0, 1.12 * max(c for i in v for c in (i.COP, i.COP_eq) if c))
    axs[0].yaxis.set_major_formatter(lambda t, _: _coma(t, 2))
    for ax in axs:
        ax.set_xticks(x)
        ax.set_xticklabels([f"{i.equipo}\n{i.T_sat - K0:.0f} °C" for i in v])
        ax.set_xlabel("Calentador y temperatura de condensación de su extracción")
        _estilo(ax)
        ax.grid(axis="x", visible=False)
        leyenda(ax, ncol=2)
    ruta = guardar(fig, carpeta / "h3_T3_1c_extracciones.png")
    plt.close(fig)
    return ruta


def _filas_corrientes(cs: list[P.Corriente]) -> list[dict]:
    orden = sorted(cs, key=lambda c: (not c.caliente, -max(c.T_entrada, c.T_salida)))
    return [dict(n=c.nombre, tipo="Caliente" if c.caliente else "Fría", T1=c.T_entrada - K0, T2=c.T_salida - K0,
                 Q=c.Q, dT=c.dT) for c in orden]


COL_CORR = [Columna("n", "Corriente"), Columna("tipo", "Tipo"), Columna("T1", "T entrada [°C]", 1),
            Columna("T2", "T salida [°C]", 1), Columna("Q", "Calor [MW]", 2, 1e-6),
            Columna("dT", "Contribución a ΔT_mín [K]", 1)]


def tablas(caso: Caso, carpeta: Path) -> list[Path]:
    res = escribir_ambas(carpeta, "h3_T3_1_corrientes_descarga", _filas_corrientes(caso.descarga), COL_CORR,
                         "Corrientes del período de descarga (100 % de admisión, mar a 13,5 °C)",
                         "La sal es el servicio caliente y el mar el servicio frío. La reposición, la purga y la "
                         "refrigeración del generador se agregan al balance del ciclo.", ancho=True)
    res += escribir_ambas(carpeta, "h3_T3_1_corrientes_carga", _filas_corrientes(caso.carga), COL_CORR,
                          "Corrientes medias del período de carga",
                          f"Energía por ciclo dividida por {_coma(caso.rt.horas_carga())} h de carga a 150 MWe. "
                          "El servicio caliente son las resistencias.", ancho=True)
    r = P.tabla_problema(caso.descarga)
    res.append(escribir_tabla(carpeta / "h3_T3_1_tabla_problema.csv",
                              [dict(Ts=i.T_sup - K0, Ti=i.T_inf - K0, c=i.Q_calientes, f=i.Q_frias, n=i.neto,
                                    e=i.entra, s=i.sale) for i in r.intervalos],
                              [Columna("Ts", "T desplazada superior [°C]", 2), Columna("Ti", "T desplazada inferior [°C]", 2),
                               Columna("c", "Calientes [MW]", 3, 1e-6), Columna("f", "Frías [MW]", 3, 1e-6),
                               Columna("n", "Neto [MW]", 3, 1e-6), Columna("e", "Cascada: entra [MW]", 3, 1e-6),
                               Columna("s", "Cascada: sale [MW]", 3, 1e-6)]))
    filas = []
    casos = [("Contribuciones por equipo", None)] + [(f"ΔT_mín único de {_coma(d, 0)} K", d) for d in DT_BARRIDO]
    for nombre, d in casos:
        f = dict(n=nombre)
        for suf, cs in (("a", caso.descarga_ciclo), ("b", caso.descarga)):
            x = P.tabla_problema(cs if d is None else P.con_dT_global(cs, d))
            f |= {f"H{suf}": x.QH_min, f"C{suf}": x.QC_min, f"T{suf}": x.T_pliegue - K0}
        filas.append(f)
    filas.append(dict(n="Configuración actual, sin recuperar purga ni auxiliares", Ha=caso.Q_sal_ciclo,
                      Hb=Q_sal_sin_recuperar(caso)))
    res += escribir_ambas(carpeta, "h3_T3_1_objetivos", filas,
                          [Columna("n", "Caso"), Columna("Ha", "Ciclo: servicio caliente [MW]", 1, 1e-6),
                           Columna("Ca", "Ciclo: servicio frío [MW]", 1, 1e-6), Columna("Ta", "Ciclo: pliegue [°C]", 1),
                           Columna("Hb", "Con agua y auxiliares: servicio caliente [MW]", 1, 1e-6),
                           Columna("Cb", "Con agua y auxiliares: servicio frío [MW]", 1, 1e-6),
                           Columna("Tb", "Con agua y auxiliares: pliegue [°C]", 1)],
                          "Servicios mínimos del período de descarga",
                          "Pliegue en temperatura desplazada. Las extracciones entran con su caudal actual.", ancho=True)
    res += escribir_ambas(carpeta, "h3_T3_1_extracciones",
                          [dict(n=f"{v.clave} ({v.equipo})", Ts=v.T_sat - K0, Q=v.Q_extraccion, b=v.beta,
                                qs=v.dQ_sal, sm=v.T_sumidero - K0, cop=v.COP, eq=v.COP_eq,
                                ok="Sí" if v.conviene else ("No: sobre 200 °C" if v.COP is None else "No"))
                           for v in caso.valores],
                          [Columna("n", "Extracción"), Columna("Ts", "T de condensación [°C]", 1),
                           Columna("Q", "Calor que entrega [MW]", 1, 1e-6),
                           Columna("b", "Potencia recuperada [MW/MW]", 3),
                           Columna("qs", "Calor adicional de la sal [MW]", 2, 1e-6),
                           Columna("sm", "T que entrega la bomba de calor [°C]", 1), Columna("cop", "COP", 2),
                           Columna("eq", "COP de equilibrio", 2), Columna("ok", "¿Supera a la resistencia?")],
                          "Costo en potencia de cada extracción y COP de equilibrio de una bomba de calor",
                          f"Con {_coma(caso.valores[0].Q / 1e6, 0)} MW de calor externo en un calentador a la vez, planta "
                          "completa resuelta. COP: cascada amoníaco/agua de T2.2 hacia ese nivel de temperatura.", ancho=True)
    return res


def generar(carpeta: Path, carpeta_tablas: Path) -> list[Path]:
    Path(carpeta).mkdir(parents=True, exist_ok=True)
    caso = resolver()
    with estilo_informe():
        figs = [figura_compuestas(caso, carpeta), figura_gran_compuesta(caso, carpeta), figura_extracciones(caso, carpeta)]
    return figs + tablas(caso, carpeta_tablas)
