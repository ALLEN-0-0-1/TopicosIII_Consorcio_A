"""Figuras y tablas de T3.4 y T3.6 (llamar generar() desde scripts/generar_figuras.py).

h3_T3_4a_colocacion      η_RT y potencia según dónde entrega la bomba de calor
h3_T3_4_colocacion       datos de la figura, con el salto del mar y la admisión que lo cumple
h3_T3_4b_valor           lo que vale al año contra lo que cuestan sus equipos
h3_T3_4_valor            datos de la figura b
h3_T3_4_valor_sensibilidad  resultado neto con otros costos y otros ciclos
h3_T3_4_ciclos           ciclos al año desde los que se pagaría, y los que caben
h3_T3_4_modificaciones   dos modificaciones según el principio más/menos
h3_T3_4_recuperadores    red de recuperación de la purga y del generador
h3_T3_6a_pliegue         gran compuesta con tres colocaciones de la bomba de calor
h3_T3_6_pliegue          penalización de cada colocación
"""
from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from almacenamiento import generador_vapor as GV  # noqa: E402
from ciclo import exergia_planta as EP  # noqa: E402
from integracion import colocacion as L  # noqa: E402
from integracion import corrientes as C  # noqa: E402
from integracion import modificaciones as M  # noqa: E402
from integracion import pinch as P  # noqa: E402
from integracion import optimo_dT as O  # noqa: E402
from integracion import servicios as S  # noqa: E402
from integracion import valor_bomba_calor as V  # noqa: E402
from integracion.figuras_pinch import AZUL, GRIS, NARANJO, ROJO, _coma, _estilo  # noqa: E402
from parametros import dato, supuesto  # noqa: E402
from salidas.figuras import ANCHO_INFORME_IN, estilo_informe, guardar, leyenda  # noqa: E402
from salidas.tablas import Columna, escribir_ambas  # noqa: E402

K0 = 273.15
OPCIONES = ((), ("E3",), ("E4",), ("E3", "E4"), ("E5",), ("E6",), ("E7",))


@dataclass
class Caso:
    colocaciones: list[L.ResultadoColocacion]
    corrientes: list[P.Corriente]          # descarga sin bomba de calor, extracciones fijas
    pliegue: list[L.CasoPliegue]
    Q_max: float                           # W que caben a la T de entrega sin crear otro pliegue
    purga: M.RecuperacionPurga
    objetivo_purga: float                  # W de servicio caliente que ahorra el objetivo del pinch
    division: M.DivisionRecalentador
    valores: list[V.Valor]
    sensibilidad: list[tuple[str, list[V.Valor]]]
    equilibrio: list[tuple[float | None, float | None, float]]   # ciclos: base, máquina barata, máximos


def _evaluar(claves):
    ref, cond = EP.base()
    return L.evaluar(ref, cond, claves)


def sensibilidad_valor(col: list[L.ResultadoColocacion]) -> list[tuple[str, list[V.Valor]]]:
    b = O.Economia.base
    ciclos = int(dato("consorcio_a", "almacenamiento", "ciclos_por_ano_min"))
    h = ciclos * dato("consorcio_a", "almacenamiento", "horas_descarga_nominal_h")
    bajo = supuesto("costo_bomba_calor", "maquina_min_eur_kW")
    casos = (("Caso base", b(), None), ("Máquina al costo más bajo publicado", b(), bajo), ("Tasa 6 %", b(tasa=0.06), None),
             (f"{ciclos} ciclos al año", b(horas=h), None),
             (f"{ciclos} ciclos y máquina al costo más bajo", b(horas=h), bajo))
    return [(n, [V.evaluar(c, col[0], e, k) for c in col[1:]]) for n, e, k in casos]


def resolver() -> Caso:
    ref, cond = EP.base()
    m, T = supuesto("descarga", "caudal_admision_frac"), dato("unidad", "agua_mar", "T_media_C") + K0
    d = L.diseno_gv()
    # Cada colocación es independiente: se resuelven en paralelo solo para que la corrida sea corta.
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as ex:
        col = list(ex.map(_evaluar, OPCIONES))
    con = L.resolver(ref, cond, ("E3",), m, T)
    planta = L.resolver(ref, cond, L.claves_diseno(), m, T)
    p0, pt = L.resolver(ref, cond, (), m, T).pp.turbina, planta.pp.turbina
    cs = C.descarga(p0, ref.cfg, GV.perfil_de_punto(p0, ref.cfg, **d), con_auxiliares=False)
    val = {v.clave: v for v in S.valor_extracciones(ref, cond, m, T)}
    beta = {k: v.beta for k, v in val.items()}
    # Tres colocaciones con el mismo calor de prueba. La fuente fría es la media del mar que se enfría.
    T_mar = T - supuesto("bomba_calor", "dT_mar_K") / 2
    T_ent = sum(con.T_bajo) / 2
    r = P.tabla_problema(cs)
    T_baja = 0.5 * (p0.estados["pozo"].T + r.T_pliegue)
    dT = supuesto("integracion", "contribucion_nuevos_K")
    casos = [("Bien puesta: mar a CAP3", T_mar, T_ent, beta["E3"], None),
             ("Entrega bajo el pliegue: mar a CBP7", T_mar, T_baja, beta["E7"], None),
             ("Fuente sobre el pliegue: vapor del CBP6 a CAP3", val["E6"].T_sat, T_ent, beta["E3"], beta["E6"])]
    pl = L.penalizacion_pliegue(cs, supuesto("integracion", "calor_prueba_MW") * 1e6, casos,
                                col[1].rt.bc.fraccion_lorenz, dT)
    gv = GV.perfil_de_punto(pt, ref.cfg, **d)
    sin_aux = C.descarga(pt, ref.cfg, gv, con_auxiliares=False, T_bajo=planta.T_bajo)
    con_aux = C.descarga(pt, ref.cfg, gv, T_bajo=planta.T_bajo)
    extra = sum(c.Q for c in con_aux if c.grupo == "tratamiento de agua" and not c.caliente)
    obj = P.tabla_problema(sin_aux).QH_min + extra - P.tabla_problema(con_aux).QH_min
    return Caso(col, cs, pl, L.calor_maximo(cs, T_ent, dT), M.recuperar_purga(pt, ref.cfg, gv, beta), obj,
                M.dividir_recalentador(pt, ref.cfg, d["T_fria"]), [V.evaluar(c, col[0]) for c in col[1:]],
                sensibilidad_valor(col),
                [(V.ciclos_equilibrio(c, col[0]), V.ciclos_equilibrio(
                    c, col[0], eur_kW=supuesto("costo_bomba_calor", "maquina_min_eur_kW")), V.ciclos_maximos(c.rt_adm))
                 for c in col[1:]])


def figura_colocacion(caso: Caso, carpeta: Path) -> Path:
    cs = caso.colocaciones
    y = np.arange(len(cs))[::-1]
    fig, axs = plt.subplots(1, 2, figsize=(ANCHO_INFORME_IN, 3.9), sharey=True)
    for ax, a, b, xl in ((axs[0], lambda c: 100 * c.rt.eta_RT, lambda c: 100 * c.rt_adm.eta_RT, "Eficiencia ida y vuelta [%]"),
                         (axs[1], lambda c: c.P / 1e6, lambda c: c.P_adm / 1e6, "Potencia a la red [MW]")):
        ax.hlines(y, [min(a(c), b(c)) for c in cs], [max(a(c), b(c)) for c in cs], color="#bbbbbb", lw=1.5, zorder=1)
        ax.plot([a(c) for c in cs], y, "o", color="white", mec=GRIS, mew=1.5, ms=7, label="Admisión 100 %")
        ax.plot([b(c) for c in cs], y, "o", color=AZUL, ms=6, label="Admisión que cumple 8 K en el mar")
        ax.set_xlabel(xl)
        ax.xaxis.set_major_formatter(lambda t, _, d=1 if ax is axs[0] else 0: _coma(t, d))
        _estilo(ax)
        leyenda(ax, ncol=1)
    axs[1].xaxis.set_major_locator(plt.MultipleLocator(4))
    axs[0].set_yticks(y)
    axs[0].set_yticklabels([c.nombre for c in cs])
    ruta = guardar(fig, carpeta / "h3_T3_4a_colocacion.png")
    plt.close(fig)
    return ruta


def figura_valor(caso: Caso, carpeta: Path) -> Path:
    vs = caso.valores
    y = np.arange(len(vs))[::-1]
    fig, ax = plt.subplots(figsize=(ANCHO_INFORME_IN, 4.0))
    x = np.zeros(len(vs))
    for f, col, s in ((lambda v: v.recipientes.costo if v.recipientes else 0.0, GRIS, "Recipientes a presión"),
                      (lambda v: v.maquina, NARANJO, "Bomba de calor"),
                      (lambda v: v.intercambiador, "#3a9a8f", "Intercambiador del almacén")):
        a = np.array([f(v) * v.CRF / 1e6 for v in vs])
        ax.barh(y - 0.19, a, 0.36, left=x, color=col, edgecolor="white", lw=0.8, label=s)
        x += a
    ax.barh(y + 0.19, [v.valor / 1e6 for v in vs], 0.36, color=AZUL, label="Lo que aporta")
    ax.set_yticks(y)
    ax.set_yticklabels([v.nombre for v in vs])
    ax.set_xlabel("MUSD al año (recipientes y bomba de calor sin instalar)")
    ax.xaxis.set_major_locator(plt.MultipleLocator(0.5))
    ax.xaxis.set_major_formatter(lambda t, _: _coma(t, 1))
    _estilo(ax)
    ax.grid(axis="y", visible=False)
    leyenda(ax, ncol=2)
    ruta = guardar(fig, carpeta / "h3_T3_4b_valor.png")
    plt.close(fig)
    return ruta


def figura_pliegue(caso: Caso, carpeta: Path) -> Path:
    r = P.tabla_problema(caso.corrientes)
    T, q = np.array(r.gran_compuesta).T
    fig, ax = plt.subplots(figsize=(ANCHO_INFORME_IN, 4.6))
    ver = T < 240 + K0
    ax.plot(q[ver] / 1e6, T[ver] - K0, color=AZUL, lw=1.8, label="Gran compuesta de la descarga")
    ax.axhline(r.T_pliegue - K0, color=GRIS, lw=1, ls="--", label=f"Pliegue ({_coma(r.T_pliegue - K0)} °C)")
    dT = supuesto("integracion", "contribucion_nuevos_K")
    # En el eje desplazado la entrega (caliente) baja su contribución y la fuente interna (fría) la sube.
    for x, c, col in zip((58, 68, 78), caso.pliegue, ("#3a9a8f", ROJO, NARANJO)):
        ax.annotate("", (x, c.T_entrega - dT - K0), (x, c.T_fuente + dT - K0),
                    arrowprops=dict(arrowstyle="-|>", color=col, lw=2.4, shrinkA=0, shrinkB=0, mutation_scale=16))
        ax.plot([], [], color=col, lw=2.4, label=c.nombre)
    ax.set_xlim(0, 85)
    ax.set_ylim(0, 240)
    ax.set_xticks(range(0, 51, 10))
    ax.set_xlabel("Calor de la cascada [MW]")
    ax.set_ylabel("Temperatura desplazada [°C]")
    _estilo(ax)
    leyenda(ax, ncol=1)
    ruta = guardar(fig, carpeta / "h3_T3_6a_pliegue.png")
    plt.close(fig)
    return ruta


def tablas(caso: Caso, carpeta: Path) -> list[Path]:
    res = escribir_ambas(
        carpeta, "h3_T3_4_colocacion",
        [dict(n=c.nombre, Q=c.Q, T=f"{_coma(c.rt.T_bajo[0] - K0, 0)} a {_coma(c.rt.T_bajo[1] - K0, 0)}" if c.rt.T_bajo else "-",
              cop=c.COP, eta=100 * c.rt.eta_RT, P=c.P, dT=c.dT_mar_peor, m=100 * c.m_adm,
              ea=100 * c.rt_adm.eta_RT, Pa=c.P_adm) for c in caso.colocaciones],
        [Columna("n", "Dónde entrega"), Columna("Q", "Calor [MW]", 1, 1e-6), Columna("T", "Almacén bajo [°C]"),
         Columna("cop", "COP", 2), Columna("eta", "Eficiencia ida y vuelta [%]", 2), Columna("P", "Potencia [MW]", 1, 1e-6),
         Columna("dT", "Salto del mar, peor mes [K]", 2), Columna("m", "Admisión que cumple 8 K [%]", 1),
         Columna("ea", "Eficiencia a esa admisión [%]", 2), Columna("Pa", "Potencia a esa admisión [MW]", 1, 1e-6)],
        "Colocación de la bomba de calor en el tren de regeneración",
        "Planta completa, mar a 13,5 °C; el salto del mar se revisa a 16,5 °C. CAP1 y CAP2 quedan fuera porque "
        "exigen más de 200 °C.", ancho=True)
    res += escribir_ambas(
        carpeta, "h3_T3_4_valor",
        [dict(n=v.nombre, v=v.valor, V=v.volumen, N=v.recipientes.n if v.recipientes else None,
              W=v.recipientes.masa if v.recipientes else None, r=v.recipientes.costo if v.recipientes else None,
              m=v.maquina, h=v.intercambiador, i=v.inversion, x=v.inversion_maxima, t=v.neto) for v in caso.valores],
        [Columna("n", "Dónde entrega"), Columna("v", "Aporta [miles de USD/año]", 0, 1e-3), Columna("V", "Agua [m³]", 0),
         Columna("N", "Recipientes", 0), Columna("W", "Acero [t]", 0, 1e-3), Columna("r", "Recipientes [MUSD]", 1, 1e-6),
         Columna("m", "Máquina [MUSD]", 1, 1e-6), Columna("h", "Intercambiador [MUSD]", 1, 1e-6),
         Columna("i", "Inversión mínima [MUSD]", 1, 1e-6), Columna("x", "Inversión que se paga [MUSD]", 1, 1e-6),
         Columna("t", "Resultado neto [miles de USD/año]", 0, 1e-3)],
        "Valor de la bomba de calor frente a cargar solo con resistencias",
        "USD de 2023. Recipientes y máquina a precio de compra, sin instalar: es una cota inferior. En CBP7 el agua no "
        "necesita presión y su tanque no se cobra. Cada planta a la admisión que cumple 8 K en el mar.", ancho=True)
    nombres = [v.nombre for v in caso.valores]
    res += escribir_ambas(
        carpeta, "h3_T3_4_valor_sensibilidad",
        [dict(n=n, **{str(i): v.neto for i, v in enumerate(vs)}) for n, vs in caso.sensibilidad],
        [Columna("n", "Caso")] + [Columna(str(i), s, 0, 1e-3) for i, s in enumerate(nombres)],
        "Resultado neto de la bomba de calor con otros costos y otros ciclos [miles de USD/año]",
        "Negativo: conviene cargar solo con resistencias. Más ciclos al año se evalúan con los mismos precios medios.",
        ancho=True)
    nunca = lambda n: "Nunca" if n is None else "Más de 1000" if n > 1000 else _coma(n, 0)  # noqa: E731
    res += escribir_ambas(
        carpeta, "h3_T3_4_ciclos",
        [dict(n=v.nombre, a=nunca(a), b=nunca(b), m=m) for v, (a, b, m) in zip(caso.valores, caso.equilibrio)],
        [Columna("n", "Dónde entrega"), Columna("a", "Ciclos al año para pagarse"),
         Columna("b", "Ídem, máquina al costo más bajo publicado"), Columna("m", "Ciclos completos que caben en un año", 0)],
        "Ciclos al año desde los que se paga la bomba de calor",
        "Precios medios del despacho anual, iguales para cualquier número de ciclos: con más ciclos se compra más caro y se "
        "vende más barato, así que el número real es mayor. Nunca: pierde dinero en cada ciclo. Los ciclos que caben "
        "suponen cargar a la potencia máxima y descargar 8 h sin ninguna pausa.", ancho=True)
    d, u = caso.division, caso.purga
    res += escribir_ambas(
        carpeta, "h3_T3_4_modificaciones",
        [dict(n="Dividir el recalentador", s="Demanda fría que baja del pliegue", Q=d.Q_movido,
              e=f"Con sal a {_coma(L.diseno_gv()['T_fria'] - K0, 0)} °C el ΔT mínimo sube de {_coma(d.dT_serie)} a "
                f"{_coma(d.dT_dividido)} K; {_coma(-d.d_sal / 1e6, 2)} kt menos de sal", v=-d.d_total),
         dict(n="Recuperar purga y calor del generador", s="Más calor caliente y menos demanda fría sobre el pliegue",
              Q=u.Q, e=f"{_coma(u.dP / 1e6, 2)} MW eléctricos más en descarga", v=u.neto)],
        [Columna("n", "Modificación"), Columna("s", "Principio más/menos"), Columna("Q", "Calor movido [MW]", 1, 1e-6),
         Columna("e", "Efecto"), Columna("v", "Ahorro neto [miles de USD/año]", 0, 1e-3)],
        "Modificaciones de proceso según el principio más/menos",
        f"El objetivo del pinch para la segunda es {_coma(caso.objetivo_purga / 1e6)} MW; la red propuesta recupera "
        f"{_coma(u.Q / 1e6)} MW con tres equipos.", ancho=True)
    res += escribir_ambas(
        carpeta, "h3_T3_4_recuperadores",
        [dict(n=e.nombre, Q=e.Q, c1=e.caliente[0] - K0, c2=e.caliente[1] - K0, f1=e.fria[0] - K0, f2=e.fria[1] - K0,
              A=e.A, i=e.inversion) for e in u.equipos],
        [Columna("n", "Equipo"), Columna("Q", "Calor [MW]", 2, 1e-6), Columna("c1", "Caliente entra [°C]", 1),
         Columna("c2", "Caliente sale [°C]", 1), Columna("f1", "Frío entra [°C]", 1), Columna("f2", "Frío sale [°C]", 1),
         Columna("A", "Área [m²]", 1), Columna("i", "Inversión [miles de USD]", 0, 1e-3)],
        "Red de recuperación de la purga y del calor del generador",
        "USD de 2023. Bajo 13,9 m² se paga el equipo mínimo de la correlación.", ancho=True)
    pv, pc = (supuesto("economia", k) for k in ("precio_venta_usd_mwh", "precio_compra_usd_mwh"))
    res += escribir_ambas(
        carpeta, "h3_T3_6_pliegue",
        [dict(n=c.nombre, f=c.T_fuente - K0, e=c.T_entrega - K0, cop=c.COP, W=c.W, h=c.dQH, c=c.dQC, dE=c.dE, dP=c.dP,
              v=(c.dP * pv - c.W * pc) / 1e6) for c in caso.pliegue],
        [Columna("n", "Colocación"), Columna("f", "Fuente [°C]", 1), Columna("e", "Entrega [°C]", 1), Columna("cop", "COP", 2),
         Columna("W", "Electricidad [MW]", 2, 1e-6), Columna("h", "Cambio del servicio caliente [MW]", 2, 1e-6),
         Columna("c", "Cambio del servicio frío [MW]", 2, 1e-6),
         Columna("dE", "Ahorro frente a resistencias [MW]", 2, 1e-6),
         Columna("dP", "Potencia que gana la turbina [MW]", 2, 1e-6), Columna("v", "Valor neto [USD/h]", 0)],
        "Penalización de colocar la bomba de calor a través del pliegue",
        f"{_coma(caso.pliegue[0].Q / 1e6, 0)} MW entregados en cada caso y la misma fracción del COP ideal. Hasta "
        f"{_coma(caso.Q_max / 1e6)} MW caben en CAP3 con las extracciones fijas; más calor crearía otro pliegue. Las "
        "dos últimas columnas dejan que las extracciones se ajusten.", ancho=True)
    return res


def generar(carpeta: Path, carpeta_tablas: Path) -> list[Path]:
    Path(carpeta).mkdir(parents=True, exist_ok=True)
    caso = resolver()
    with estilo_informe():
        figs = [figura_colocacion(caso, carpeta), figura_valor(caso, carpeta), figura_pliegue(caso, carpeta)]
    return figs + tablas(caso, carpeta_tablas)
