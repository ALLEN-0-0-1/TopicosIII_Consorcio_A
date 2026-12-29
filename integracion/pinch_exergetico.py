"""Pinch exergético: el pinch en el plano del factor de Carnot (tarea T3.5, Hito 3).

La idea
-------
En el plano temperatura-calor, el área entre las curvas compuestas no significa nada físico. Si el eje
vertical se cambia por el factor de Carnot, ηc = 1 - T0/T, el área bajo cada curva es exergía: el trabajo
máximo que se podría sacar de ese calor. El área ENTRE la compuesta caliente y la fría es entonces la
exergía que se destruye por transferir calor con diferencia de temperatura (Linnhoff y Dhole 1992):

    D = Σ_calientes ∫ ηc dH - Σ_frías ∫ ηc dH

Objetivo antes de diseñar: esa área con los servicios mínimos de la tabla de problema.

Qué puede separar a la red del objetivo (y qué no)
--------------------------------------------------
Con las MISMAS corrientes y los mismos servicios, D no depende de quién se cruza con quién: la exergía es
función de estado y la suma de los extremos es la misma. Cambiar los cruces solo reparte la destrucción
entre equipos (y mueve el área). La red se aleja del objetivo por dos razones:
1. Usa más servicio que el mínimo: cada W que entra de más por la sal y sale de más por el mar destruye
   ηc,sal - ηc,mar.
2. Tiene pérdidas que no son de transferencia de calor: caídas de presión y mezclas. El plano de Carnot no
   las ve. Por eso se calculan aparte y el 5 % se revisa sobre la parte térmica.

La destrucción de la red diseñada NO se saca de las curvas: viene del balance de exergía equipo por equipo
de ciclo/exergia_planta.py, con ex = h - h0 - T0(s - s0). Son dos caminos independientes; compararlos
detecta corrientes olvidadas, dobles conteos o calor mal asignado.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from almacenamiento import generador_vapor as GV
from ciclo import exergia_planta as EP
from integracion.pinch import Corriente, ResultadoPinch, tabla_problema
from propiedades import agua
from propiedades.agua import PropiedadError


def factor_carnot(T: float, T0: float) -> float:
    if T <= 0 or T0 <= 0:
        raise PropiedadError("Temperatura no positiva")
    return 1.0 - T0 / T


def exergia_calor(c: Corriente, T0: float) -> float:
    """∫ ηc dH de una corriente [W], exacta para cada tramo recto T-H: ηc,medio = 1 - T0·ln(T2/T1)/(T2 - T1)."""
    ex = 0.0
    for T1, T2, q in c.tramos(desplazada=False):
        Tm = T1 if T2 - T1 < 1e-9 * T1 else (T2 - T1) / math.log(T2 / T1)
        ex += q * factor_carnot(Tm, T0)
    return ex


def destruccion(corrientes: list[Corriente], T0: float, tol: float = 1e-4) -> float:
    """Área entre las compuestas en el plano de Carnot [W]. Exige que el calor cierre."""
    cal = [c for c in corrientes if c.caliente]
    fri = [c for c in corrientes if not c.caliente]
    Qc, Qf = sum(c.Q for c in cal), sum(c.Q for c in fri)
    if abs(Qc - Qf) > tol * max(Qc, Qf, 1.0):
        raise PropiedadError(f"El calor no cierra: calientes {Qc / 1e6:.3f} MW, frías {Qf / 1e6:.3f} MW")
    return sum(exergia_calor(c, T0) for c in cal) - sum(exergia_calor(c, T0) for c in fri)


def servicio(nombre: str, T_ent: float, T_sal: float, Q: float, dT: float = 0.0) -> Corriente:
    """Servicio de capacidad constante. Caliente si T_ent > T_sal."""
    H = (Q, 0.0) if T_ent > T_sal else (0.0, Q)
    return Corriente(nombre, ((T_ent, H[0]), (T_sal, H[1])), dT, "servicio")


def sal_servicio(gv: GV.PerfilGV, Q: float, n: int = 60) -> Corriente:
    """La sal como servicio caliente que entrega Q [W] entre los dos tanques, con su cp real."""
    from propiedades import sal_solar
    dh = sal_solar.delta_h(gv.T_fria, gv.T_caliente)
    return Corriente("Sal", tuple((float(T), Q * sal_solar.delta_h(gv.T_fria, float(T)) / dh)
                                  for T in np.linspace(gv.T_caliente, gv.T_fria, n + 1)), 0.0, "servicio")


@dataclass
class Objetivo:
    pinch: ResultadoPinch
    corrientes: list[Corriente]     # con los servicios mínimos incluidos
    D: float                        # W

    @property
    def QH(self) -> float:
        return self.pinch.QH_min


def objetivo(corrientes: list[Corriente], gv: GV.PerfilGV, T_mar: tuple[float, float], T0: float) -> Objetivo:
    """Destrucción mínima de la red: compuestas balanceadas con los servicios mínimos (sal y mar)."""
    r = tabla_problema(corrientes)
    cs = corrientes + [sal_servicio(gv, r.QH_min), servicio("Mar", *T_mar, r.QC_min)]
    return Objetivo(r, cs, destruccion(cs, T0))


def gran_compuesta_exergetica(r: ResultadoPinch, T0: float) -> list[tuple[float, float]]:
    """[(calor de la cascada [W], ηc)] a la temperatura desplazada."""
    return [(q, factor_carnot(T, T0)) for T, q in r.gran_compuesta]


@dataclass(frozen=True)
class Diseno:
    """Destrucción de la red diseñada [W] desde el balance de exergía de cada equipo."""
    generador: float           # generador de vapor, solo transferencia de calor
    presion: float             # caídas de presión (generador y tuberías de extracción): el plano no las ve
    regeneracion: float        # calentadores, desaireador, sellos y precalentador del almacén bajo
    condensador: float
    auxiliares: float          # purga, reposición y refrigeración del generador

    @property
    def termica(self) -> float:
        return self.generador + self.regeneracion + self.condensador + self.auxiliares


INTERCAMBIO = ("CAP1", "CAP2", "CAP3", "Desaireador", "CBP5", "CBP6", "CBP7", "Condensador de vapor de sellos",
               "Precalentador del almacén bajo")


def disenada(an: EP.AnalisisExergetico, pt, gv: GV.PerfilGV, T0: float, auxiliares: float = 0.0) -> Diseno:
    """Separa el análisis exergético en transferencia de calor y caídas de presión.

    Generador de vapor: la parte térmica de cada sección es ∫(ηc,sal - ηc,agua) dQ sobre su perfil; el resto
    de su destrucción es la caída de presión del agua y del vapor. Extracciones: el vapor se estrangula
    entre la turbina y la carcasa (misma entalpía, menos presión) antes de ceder calor."""
    t = an.ciclo.t_desc
    comp = {c.nombre: c for c in an.componentes}
    total = sum(c.D for c in an.componentes if c.grupo == "generador de vapor") / t
    ln = lambda a, b: a if abs(b - a) < 1e-9 * a else (b - a) / math.log(b / a)  # noqa: E731
    term = 0.0
    for s in gv.secciones.values():
        for (q1, w1, s1), (q2, w2, s2) in zip(s.perfil, s.perfil[1:]):
            term += (q2 - q1) * (factor_carnot(ln(s1, s2), T0) - factor_carnot(ln(w1, w2), T0))
    e, c = pt.estados, pt.corrientes
    est = 0.0
    for k in ("E1", "E2", "E3", "E4", "E5", "E6", "E7"):
        v = e["crh"] if k == "E2" else e[k]
        p = c["DA"].p if k == "E4" else (c["dren_AP"] if k in ("E1", "E2", "E3") else c["dren_BP"])[k].p
        est += pt.y[k] * pt.m_vivo * T0 * (agua.desde_ph(p, v.h).s - v.s)
    reg = sum(comp[k].D for k in INTERCAMBIO if k in comp) / t
    return Diseno(term, total - term + est, reg - est, comp["Condensador"].D / t, auxiliares)


def destruccion_auxiliares(corrientes: list[Corriente], Q_recuperado: float, gv: GV.PerfilGV,
                           T_mar: tuple[float, float], T0: float) -> float:
    """Destrucción de la subred de la purga [W] con lo que de verdad recupera.

    Lo que la reposición no recibe de la purga ni del generador lo pone la sal, y lo que esas dos
    corrientes no entregan se va al mar: las dos puntas del calor que cruza el pliegue."""
    aux = [c for c in corrientes if c.grupo in ("tratamiento de agua", "auxiliares")]
    cal = sum(c.Q for c in aux if c.caliente)
    fri = sum(c.Q for c in aux if not c.caliente)
    if not 0 <= Q_recuperado <= min(cal, fri):
        raise PropiedadError("La recuperación no cabe en las corrientes auxiliares")
    return destruccion(aux + [sal_servicio(gv, fri - Q_recuperado), servicio("Mar", *T_mar, cal - Q_recuperado)], T0)
