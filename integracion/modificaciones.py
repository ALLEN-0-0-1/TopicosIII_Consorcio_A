"""Principio más/menos: modificaciones de proceso cuantificadas (tarea T3.4, Hito 3).

El principio (Linnhoff y Vredeveld 1984) dice qué cambios bajan el servicio caliente mínimo:
    sobre el pliegue: más calor de las corrientes calientes (+), menos demanda de las frías (-)
    bajo el pliegue:  menos calor de las calientes (-), más demanda de las frías (+)
y en general, mover una demanda fría desde arriba del pliegue hacia abajo.

Modificación 1: dividir el recalentador. El generador de vapor contra la sal es un problema con su propio
pliegue, donde el agua empieza a hervir. El primer tramo del recalentador (28 MW, de ~310 °C a T_sat) es
una demanda fría que cabe BAJO ese pliegue, pero el arreglo en serie la atendía ARRIBA. Bajarla abre el
pliegue; esa holgura se usa para enfriar más la sal y guardar menos.

Modificación 2: recuperar la purga y el calor del generador. La purga es una corriente caliente sobre el
pliegue del ciclo (355 °C) que se botaba (+), y la reposición es una demanda fría que se atendía con vapor
de extracción (-). Red propuesta, todo entre corrientes que operan a la vez en la descarga:
    circuito del generador -> reposición fría
    purga -> reposición, hasta cerca del desaireador
    purga (tramo más caliente) -> parte del agua de alimentación que repone la purga
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from almacenamiento import generador_vapor as GV
from economia import costos as K
from integracion import optimo_dT as O
from parametros import supuesto
from propiedades import agua
from propiedades.agua import PropiedadError

K0 = 273.15


@dataclass
class Recuperador:
    nombre: str
    Q: float
    caliente: tuple[float, float]   # K entrada, salida
    fria: tuple[float, float]
    p: float                        # Pa, la mayor de las dos presiones
    A: float
    inversion: float                # USD 2023

    @property
    def dT_min(self) -> float:
        return min(self.caliente[0] - self.fria[1], self.caliente[1] - self.fria[0])


@dataclass
class RecuperacionPurga:
    equipos: list[Recuperador]
    Q_disponible: float      # W, purga hasta su temperatura final más el calor del generador
    dP: float                # W que gana la turbina al no extraer ese vapor
    ahorro: float            # USD/año
    anualidad: float         # USD/año

    @property
    def Q(self) -> float:
        return sum(e.Q for e in self.equipos)

    @property
    def neto(self) -> float:
        return self.ahorro - self.anualidad


def _recuperador(nombre, Q, cal, fri, p) -> Recuperador:
    d1, d2 = cal[0] - fri[1], cal[1] - fri[0]
    if min(d1, d2) <= 0:
        raise PropiedadError(f"{nombre}: cruce de temperaturas")
    dTln = d1 if abs(d1 - d2) < 1e-9 else (d1 - d2) / math.log(d1 / d2)
    A = Q / (supuesto("rediseno", "U_liquido_liquido_W_m2K") * dTln)
    # Bajo el tamaño mínimo de la correlación se paga el equipo mínimo.
    C = K.costo_intercambiador(max(A, supuesto("costo_intercambiador", "A_min_m2")), p, "CrMo")
    return Recuperador(nombre, Q, cal, fri, p, A, C)


def recuperar_purga(pt, cfg, gv: GV.PerfilGV, betas: dict[str, float], eco: O.Economia | None = None,
                    con_alimentacion: bool = True) -> RecuperacionPurga:
    """Red de recuperación de la purga y del circuito del generador, y lo que vale.

    betas: potencia que se gana por W que deja de entregar cada extracción (T3.1). El valor se calcula con
    lo que la planta gana de verdad: la reposición no la calentaba la sal, sino el vapor de extracción.
    con_alimentacion: False quita el equipo purga -> alimentación (evolución de la red, T3.3)."""
    eco = O.Economia.base() if eco is None else eco
    r = lambda k: supuesto("tratamiento_agua", k)  # noqa: E731
    a = lambda k: supuesto("auxiliares_calor", k) + K0  # noqa: E731
    dT = 2 * supuesto("integracion", "contribucion_nuevos_K")
    m = pt.m_vivo
    m_rep, m_pur = r("reposicion_frac") * m, r("purga_frac") * m
    e, c = pt.estados, pt.corrientes
    p_BC, p_BAA = cfg.p_BC, e["salida_BAA"].p
    T1 = r("T_reposicion_C") + K0
    h = lambda T: agua.desde_pT(p_BC, T).h  # noqa: E731
    Q_gen = pt.W_turbina - pt.P_bruta
    # 1. Generador -> reposición, hasta dT bajo su retorno caliente (o hasta agotar su calor).
    Tg = min(a("T_ref_generador_ent_C") - dT, agua.desde_ph(p_BC, h(T1) + Q_gen / m_rep).T)
    Q1 = m_rep * (h(Tg) - h(T1))
    # El circuito entrega el resto de su calor a su enfriador de siempre: aquí se enfría en proporción.
    Tg_sal = a("T_ref_generador_ent_C") - Q1 / Q_gen * (a("T_ref_generador_ent_C") - a("T_ref_generador_sal_C"))
    # 2 y 3. La purga entrega primero su tramo más caliente al agua de alimentación que la repone.
    f = agua.desde_px(gv.p_domo, 0.0)
    h_ba, h_al = e["salida_BAA"].h, e["agua_alimentacion"].h
    Q3 = m_pur * (h_al - h_ba) if con_alimentacion else 0.0
    x = agua.desde_ph(gv.p_domo, f.h - Q3 / m_pur)
    T_da = c["DA"].T - dT
    Q2 = m_rep * (h(T_da) - h(Tg))
    y = agua.desde_ph(gv.p_domo, x.h - Q2 / m_pur)
    eq = [_recuperador("Generador a reposición", Q1, (a("T_ref_generador_ent_C"), Tg_sal), (T1, Tg), p_BC),
          _recuperador("Purga a reposición", Q2, (x.T, y.T), (Tg, T_da), gv.p_domo)]
    if con_alimentacion:
        eq.append(_recuperador("Purga a alimentación", Q3, (f.T, x.T), (e["salida_BAA"].T, e["agua_alimentacion"].T),
                               max(gv.p_domo, p_BAA)))
    fin = agua.desde_pT(gv.p_domo, r("T_purga_final_C") + K0)
    # La reposición entraba al desaireador (E4). La alimentación extra subía por CAP3, CAP2 y CAP1: se
    # reparte según el salto de entalpía de cada uno.
    dP = betas["E4"] * (Q1 + Q2)
    for k in ("E1", "E2", "E3") if con_alimentacion else ():
        dP += betas[k] * m_pur * (c["sal_AP"][k].h - c["ent_AP"][k].h)
    ahorro = dP * eco.horas * 3600.0 * eco.p_venta
    return RecuperacionPurga(eq, Q_gen + m_pur * (f.h - fin.h), dP, ahorro, eco.CRF * sum(i.inversion for i in eq))


@dataclass
class DivisionRecalentador:
    Q_movido: float          # W de demanda fría que pasa de sobre a bajo el pliegue sal-agua
    T_pliegue: float         # K, agua donde el arreglo en serie tiene su menor diferencia
    dT_serie: float          # K con el mismo tanque frío
    dT_dividido: float
    d_sal: float             # kg respecto del Hito 2
    d_total: float           # USD/año respecto del Hito 2


def dividir_recalentador(pt, cfg, T_fria: float) -> DivisionRecalentador:
    h2 = O.evaluar(pt, cfg, GV.T_fria_requerida(pt, cfg), "serie")
    s, d = (GV.perfil_de_punto(pt, cfg, T_fria=T_fria, arreglo=a) for a in GV.ARREGLOS)
    n = O.evaluar(pt, cfg, T_fria, "dividido")
    return DivisionRecalentador(d.secciones["recalentador_frio"].Q, s.T_sat, s.dT_minimo, d.dT_minimo,
                                n.masa_sal - h2.masa_sal, n.total - h2.total)
