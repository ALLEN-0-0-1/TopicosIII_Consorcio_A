"""Figuras y tablas de T3.2 (llamar generar() desde scripts/generar_figuras.py).

h3_T3_2a_perfiles        perfil sal-agua del generador: arreglo en serie y recalentador dividido
h3_T3_2b_costo_total     costo total anualizado contra ΔT_mín y sus componentes
h3_T3_2c_sensibilidad    posición del óptimo y ahorro al cambiar cada parámetro
h3_T3_2_comparacion      serie (Hito 2), serie óptimo y dividido óptimo
h3_T3_2_areas            área por equipo del diseño adoptado y de las compuestas balanceadas
h3_T3_2_curva            datos de la curva de costo (solo CSV)
h3_T3_2_sensibilidad     datos de la figura c
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from almacenamiento import generador_vapor as GV  # noqa: E402
from ciclo import exergia_planta as EP  # noqa: E402
from economia import costos as K  # noqa: E402
from integracion import colocacion as L  # noqa: E402
from integracion import optimo_dT as O  # noqa: E402
from integracion.figuras_pinch import AZUL, GRIS, NARANJO, ROJO, _coma, _estilo  # noqa: E402
from parametros import dato, supuesto  # noqa: E402
from salidas.figuras import ANCHO_INFORME_IN, estilo_informe, guardar, leyenda  # noqa: E402
from salidas.tablas import Columna, escribir_ambas, escribir_tabla  # noqa: E402

K0 = 273.15
NOMBRE = {"serie": "En serie (Hito 2)", "dividido": "Recalentador dividido"}
COLOR = {"serie": GRIS, "dividido": AZUL}
BLOQUES = {"serie": (("economizador",), ("evaporador",), ("sobrecalentador", "recalentador")),
           "dividido": (("economizador_frio",), ("economizador_caliente", "recalentador_frio"), ("evaporador",),
                        ("sobrecalentador", "recalentador_caliente"))}


@dataclass
class Caso:
    h2: O.Diseno                         # arreglo y T fría del Hito 2
    disenos: dict[str, list[O.Diseno]]
    optimos: dict[str, O.Optimo]
    adoptado: O.Diseno
    sens: list[tuple[str, O.Optimo, O.Optimo]]


def resolver(m_frac: float | None = None, T_mar: float | None = None) -> Caso:
    ref, cond = EP.base()
    m_frac = supuesto("descarga", "caudal_admision_frac") if m_frac is None else m_frac
    T_mar = dato("unidad", "agua_mar", "T_media_C") + K0 if T_mar is None else T_mar
    pt = L.resolver(ref, cond, L.claves_diseno(), m_frac, T_mar).pp.turbina
    dis = {a: O.barrido(pt, ref.cfg, a) for a in GV.ARREGLOS}
    opt = {a: O.optimo(pt, ref.cfg, dis[a]) for a in GV.ARREGLOS}
    sens = [(n, O.optimo(pt, ref.cfg, dis["serie"], e), O.optimo(pt, ref.cfg, dis["dividido"], e))
            for n, e in O.casos_sensibilidad()]
    return Caso(O.disenar(pt, ref.cfg, GV.T_fria_requerida(pt, ref.cfg), "serie"), dis, opt,
                O.disenar(pt, ref.cfg, opt["dividido"].resultado.T_fria, "dividido"), sens)


def figura_perfiles(caso: Caso, carpeta: Path) -> Path:
    fig, axs = plt.subplots(1, 2, figsize=(ANCHO_INFORME_IN, 4.0), sharey=True)
    colores = {"economizador": AZUL, "evaporador": "#3a9a8f", "sobrecalentador": "#7a4fa3", "recalentador": NARANJO}
    for ax, d in zip(axs, (caso.h2, caso.adoptado)):
        H0, vistos = 0.0, set()
        for bloque in BLOQUES[d.arreglo]:
            Qb = sum(d.gv.secciones[k].Q for k in bloque)
            for k in bloque:
                s = d.gv.secciones[k]
                q, Tw, Ts = np.array(s.perfil).T
                x = (H0 + q / s.Q * Qb) / 1e6       # ramas en paralelo: comparten la misma sal
                n = O.servicio(k)
                ax.plot(x, Tw - K0, color=colores[n], lw=2, label=None if n in vistos else n.capitalize())
                vistos.add(n)
                if k == bloque[0]:
                    ax.plot(x, Ts - K0, color=ROJO, lw=2, label="Sal" if H0 == 0.0 else None)
            H0 += Qb
        ax.set_title(f"{NOMBRE[d.arreglo]}\ntanque frío {_coma(d.gv.T_fria - K0)} °C, "
                     f"ΔT mínimo {_coma(d.gv.dT_minimo)} K")
        ax.set_xlabel("Calor entregado por la sal [MW]")
        _estilo(ax)
        leyenda(ax, ncol=2)
    axs[0].set_ylabel("Temperatura [°C]")
    ruta = guardar(fig, carpeta / "h3_T3_2a_perfiles.png")
    plt.close(fig)
    return ruta


def figura_costo(caso: Caso, carpeta: Path) -> Path:
    fig, axs = plt.subplots(1, 2, figsize=(ANCHO_INFORME_IN, 4.8))
    ref = O.costear(caso.h2)
    cur = {a: [O.costear(d) for d in ds] for a, ds in caso.disenos.items()}
    # Sobre 27 K el mínimo pasa al extremo caliente (565 - 538 °C) y ya no crece: ahí termina la curva.
    tope = min(r.dT_min for r in cur["serie"][-1:]) - 0.05
    cur = {a: [r for r in rs if r.dT_min < tope] for a, rs in cur.items()}
    for a, rs in cur.items():
        axs[0].plot([r.dT_min for r in rs], [r.total / 1e6 for r in rs], color=COLOR[a], lw=2, label=NOMBRE[a])
        o = caso.optimos[a].resultado
        axs[0].plot([o.dT_min], [o.total / 1e6], "o", color=COLOR[a], ms=7,
                    label=f"Óptimo {'en serie' if a == 'serie' else 'dividido'}: {_coma(o.dT_min)} K")
    axs[0].plot([ref.dT_min], [ref.total / 1e6], "s", color=ROJO, ms=6, label="Criterio del Hito 2: 10 K")
    axs[0].set_xlim(left=0)
    axs[0].set_ylabel("Costo total anualizado [MUSD/año]")
    axs[0].set_title("Costo total")
    rs = cur["dividido"]
    x = [r.dT_min for r in rs]
    for col, txt, f in ((NARANJO, "Intercambiadores", lambda r: r.CRF * r.inv_intercambiadores),
                        (AZUL, "Sal y tanques", lambda r: r.CRF * r.inv_almacen),
                        (GRIS, "Bombeo y pérdidas", lambda r: r.energia),
                        (ROJO, "Total", lambda r: r.total)):
        axs[1].plot(x, [(f(r) - f(rs[0])) / 1e6 for r in rs], color=col, lw=2.4 if txt == "Total" else 1.8, label=txt)
    axs[1].axhline(0, color="#999999", lw=0.8)
    axs[1].set_ylabel("Cambio respecto de 300 °C [MUSD/año]")
    axs[1].set_title("Componentes, recalentador dividido")
    for ax in axs:
        ax.set_xlabel("ΔT mínimo sal-agua [K]")
        ax.xaxis.set_major_locator(plt.MultipleLocator(5))
        ax.yaxis.set_major_formatter(lambda t, _: _coma(t, 1))
        _estilo(ax)
        leyenda(ax, ncol=1)   # una columna: cabe también con tipografías más anchas
    ruta = guardar(fig, carpeta / "h3_T3_2b_costo_total.png")
    plt.close(fig)
    return ruta


def figura_sensibilidad(caso: Caso, carpeta: Path) -> Path:
    fig, axs = plt.subplots(1, 2, figsize=(ANCHO_INFORME_IN, 4.4), sharey=True)
    y = np.arange(len(caso.sens))[::-1]
    for i, a in ((1, "serie"), (2, "dividido")):
        axs[0].plot([s[i].resultado.dT_min for s in caso.sens], y, "o", color=COLOR[a], ms=7, label=NOMBRE[a])
    axs[0].set_xlabel("ΔT mínimo óptimo [K]")
    axs[0].set_xlim(0, 14)
    axs[0].set_xticks(range(0, 15, 2))
    axs[0].xaxis.set_major_formatter(lambda t, _: _coma(t, 0))
    axs[0].set_yticks(y)
    axs[0].set_yticklabels([s[0] for s in caso.sens])
    axs[1].barh(y, [(s[1].resultado.total - s[2].resultado.total) / 1e6 for s in caso.sens], 0.55, color=AZUL,
                label="Ahorro por dividir, ambos en su óptimo")
    axs[1].set_xlabel("Ahorro [MUSD/año]")
    axs[1].xaxis.set_major_formatter(lambda t, _: _coma(t, 1))
    for ax in axs:
        _estilo(ax)
        leyenda(ax, ncol=1)
    ruta = guardar(fig, carpeta / "h3_T3_2c_sensibilidad.png")
    plt.close(fig)
    return ruta


def _fila(nombre: str, r: O.Resultado) -> dict:
    return dict(n=nombre, T=r.T_fria - K0, dT=r.dT_min, m=r.masa_sal, A=r.area, Ao=r.area_objetivo,
                ii=r.inv_intercambiadores, ia=r.inv_almacen, e=r.energia, tot=r.total)


COL = [Columna("n", "Diseño"), Columna("T", "Tanque frío [°C]", 1), Columna("dT", "ΔT mínimo [K]", 1),
       Columna("m", "Sal [kt]", 2, 1e-6), Columna("A", "Área [m²]", 0),
       Columna("Ao", "Área de las compuestas [m²]", 0), Columna("ii", "Intercambiadores [MUSD]", 1, 1e-6),
       Columna("ia", "Sal y tanques [MUSD]", 1, 1e-6), Columna("e", "Bombeo y pérdidas [MUSD/año]", 3, 1e-6),
       Columna("tot", "Costo total [MUSD/año]", 2, 1e-6)]


def tablas(caso: Caso, carpeta: Path) -> list[Path]:
    alm, ele = O.valor_calor(caso.adoptado.gv)
    res = escribir_ambas(carpeta, "h3_T3_2_comparacion",
                         [_fila("En serie, 10 K (criterio del Hito 2)", O.costear(caso.h2)),
                          _fila("En serie, óptimo", caso.optimos["serie"].resultado),
                          _fila("Recalentador dividido, óptimo", caso.optimos["dividido"].resultado)], COL,
                         "Costo total anualizado del generador de vapor y el almacén de sal",
                         "USD de 2023. Solo incluye lo que depende de ΔT_mín: no es el costo de la planta. Un MW de "
                         f"calor de la sal en descarga cuesta {_coma((alm + ele) * 1e3, 0)} mil USD/año, de los que "
                         f"{_coma(alm * 1e3, 0)} mil son almacén.", ancho=True)
    U = O.coeficientes()
    d = caso.adoptado
    filas = [dict(n=k.replace("_", " ").replace("frio", "frío").capitalize(), Q=s.Q, w1=s.T_agua_ent - K0,
                  w2=s.T_agua_sal - K0, s1=s.T_sal_ent - K0, s2=s.T_sal_sal - K0, U=U[O.servicio(k)],
                  A=d.areas[k], N=K.n_carcasas(d.areas[k], O.trenes())) for k, s in d.gv.secciones.items()]
    res += escribir_ambas(carpeta, "h3_T3_2_areas", filas,
                          [Columna("n", "Equipo"), Columna("Q", "Calor [MW]", 1, 1e-6),
                           Columna("w1", "Agua entra [°C]", 1), Columna("w2", "Agua sale [°C]", 1),
                           Columna("s1", "Sal entra [°C]", 1), Columna("s2", "Sal sale [°C]", 1),
                           Columna("U", "U [W/(m²·K)]", 0), Columna("A", "Área [m²]", 0), Columna("N", "Carcasas", 0)],
                          "Generador de vapor con el recalentador dividido, en su óptimo",
                          f"Las curvas compuestas balanceadas dan {_coma(d.area_objetivo, 0)} m²; el arreglo suma "
                          f"{_coma(sum(d.areas.values()), 0)} m² repartidos en {O.trenes()} trenes iguales en paralelo.", ancho=True)
    res.append(escribir_tabla(carpeta / "h3_T3_2_curva.csv",
                              [_fila(NOMBRE[a], O.costear(x)) for a, ds in caso.disenos.items() for x in ds], COL))
    res += escribir_ambas(carpeta, "h3_T3_2_sensibilidad",
                          [dict(n=n, Ts=s.resultado.T_fria - K0, ds=s.resultado.dT_min, Td=v.resultado.T_fria - K0,
                                dd=v.resultado.dT_min, a=s.resultado.total - v.resultado.total) for n, s, v in caso.sens],
                          [Columna("n", "Caso"), Columna("Ts", "En serie: tanque frío [°C]", 1),
                           Columna("ds", "En serie: ΔT óptimo [K]", 1), Columna("Td", "Dividido: tanque frío [°C]", 1),
                           Columna("dd", "Dividido: ΔT óptimo [K]", 1), Columna("a", "Ahorro por dividir [MUSD/año]", 2, 1e-6)],
                          "Sensibilidad del ΔT mínimo óptimo", "Un parámetro a la vez.", ancho=True)
    return res


def generar(carpeta: Path, carpeta_tablas: Path) -> list[Path]:
    Path(carpeta).mkdir(parents=True, exist_ok=True)
    caso = resolver()
    with estilo_informe():
        figs = [figura_perfiles(caso, carpeta), figura_costo(caso, carpeta), figura_sensibilidad(caso, carpeta)]
    return figs + tablas(caso, carpeta_tablas)
