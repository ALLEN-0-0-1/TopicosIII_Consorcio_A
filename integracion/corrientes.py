"""Corrientes térmicas de la planta repotenciada para la tabla de problema (tarea T3.1, Hito 3).

Dos problemas, no uno
---------------------
La batería carga y descarga a horas distintas: la turbina, el condensador y el generador de vapor
solo operan en la descarga; las resistencias y la bomba de calor, solo en la carga. Si se juntaran
todas las corrientes en una tabla, el algoritmo "recuperaría" calor entre equipos que nunca están
encendidos a la vez. Por eso se construye un problema por período, unidos por los almacenes: lo que
en la carga es corriente fría (sal y agua que se calientan) en la descarga es fuente de calor.

Descarga (flujos en W, punto de operación cualquiera de la turbina)
-------------------------------------------------------------------
Frías: condensado, agua de alimentación, economizador, evaporador, sobrecalentador, recalentador y
agua de reposición. Calientes: extracciones, drenajes, vapor de sellos, escapes al condensador, purga,
refrigeración del generador y almacén bajo. La sal NO es corriente: es el servicio caliente cuyo
mínimo se busca. El mar es el servicio frío.

Las extracciones se pueden incluir o no (dos pasadas):
- Pasada 1, `con_extracciones=True`: vapor de caudal fijo. Responde si el tren existente recupera bien.
- Pasada 2, `con_extracciones=False`: el agua pide calor y las extracciones son servicios que cuestan
  potencia (integracion/servicios.py). Responde de dónde conviene sacar ese calor.

Drenajes en cascada: el drenaje de un calentador llega como líquido a la carcasa siguiente, a menor
presión, y ahí termina de ceder su calor. Se modela como una corriente que baja a presión constante
hasta la entalpía del drenaje siguiente: misma energía, sin inventar una temperatura intermedia.

Carga (flujos MEDIOS en W: energía del ciclo dividida por las horas de carga)
-----------------------------------------------------------------------------
Frías: sal, agua del almacén bajo y los dos evaporadores de la bomba de calor. Calientes: los dos
condensadores de la cascada y el mar que se enfría.

Tratamiento de agua: el balance del ciclo (T1.2-T2.2) no incluye reposición ni purga. Aquí se agregan
como corrientes adicionales, sin tocar el modelo de la turbina ([tratamiento_agua]).
"""
from __future__ import annotations

import numpy as np

import CoolProp.CoolProp as CP

from almacenamiento import generador_vapor as GV
from ciclo import carga as CG
from ciclo import fuera_diseno as F
from integracion.pinch import Corriente, compuesta
from parametros import dato, supuesto, supuesto_texto
from propiedades import agua, sal_solar
from propiedades.agua import Estado, PropiedadError

K0 = 273.15
N_TRAMO = 30       # puntos por corriente: la curva T-h del agua no es recta (numérico, no físico)
MARGEN_P_ALMACEN = 1.05  # presión del almacén bajo sobre la saturación, igual que en ciclo/carga.py


def _corriente(nombre: str, m: float, e1: Estado, e2: Estado, dT: float, grupo: str,
               p1: float | None = None, p2: float | None = None, n: int = N_TRAMO) -> Corriente:
    """Corriente de agua de e1 a e2 con caudal m [kg/s]. Con p1 ≠ p2 la presión baja lineal con el calor."""
    p1, p2 = e1.p if p1 is None else p1, e2.p if p2 is None else p2
    hs = np.linspace(e1.h, e2.h, n + 1)
    if abs(p1 - p2) < 1e-6 * p1 and p1 < agua.p_sat(640.0):
        # Agrega los bordes de la campana para que el quiebre quede exactamente en la saturación.
        borde = [agua.desde_px(p1, x).h for x in (0.0, 1.0)]
        hs = np.concatenate([hs, [h for h in borde if min(e1.h, e2.h) < h < max(e1.h, e2.h)]])
        hs = np.unique(hs)
        hs = hs if e2.h > e1.h else hs[::-1]
    pts = []
    for h in hs:
        T = agua.desde_ph(p1 + (p2 - p1) * (h - e1.h) / (e2.h - e1.h), float(h)).T
        pts.append((T, m * float(h)))
    return Corriente(nombre, tuple(pts), dT, grupo)


def _contribuciones() -> tuple[float, float, float]:
    r = lambda k: supuesto("integracion", k)  # noqa: E731
    return r("contribucion_tren_AP_K"), r("contribucion_tren_BP_K"), r("contribucion_nuevos_K")


def descarga(pt: F.Punto, cfg, gv: GV.PerfilGV, con_extracciones: bool = True,
             con_auxiliares: bool = True, T_bajo: tuple[float, float] | None = None) -> list[Corriente]:
    """Corrientes del período de descarga para un punto de operación.

    T_bajo: (fría, caliente) [K] del almacén bajo; None si no opera.
    con_auxiliares: incluye reposición, purga y refrigeración del generador.
    """
    if pt.op.apagadas:
        raise PropiedadError("Las corrientes de descarga suponen todas las extracciones conectadas")
    dAP, dBP, dN = _contribuciones()
    e, c, y, m = pt.estados, pt.corrientes, pt.y, pt.m_vivo
    mc = c["m_c"] * m
    p_BC, p_DA = cfg.p_BC, c["DA"].p
    f, g = agua.desde_px(gv.p_domo, 0.0), agua.desde_px(gv.p_domo, 1.0)
    e_sh = agua.desde_pT(pt.p_caldera, cfg.T_vivo)
    alim = agua.desde_ph(gv.p_domo, e["agua_alimentacion"].h)
    cs = [
        _corriente("Condensado hasta el CBP5", mc, c["salida_BC"], c["c_sal_BP"], dBP, "tren BP"),
        _corriente("Condensado en el desaireador", mc, c["c_sal_BP"], agua.desde_ph(p_BC, c["DA"].h), dAP, "tren AP"),
        _corriente("Agua de alimentación", m, e["salida_BAA"], e["agua_alimentacion"], dAP, "tren AP"),
        _corriente("Economizador", m, alim, f, dN, "generador de vapor"),
        _corriente("Evaporador", m, f, g, dN, "generador de vapor", n=1),
        _corriente("Sobrecalentador", m, g, e_sh, dN, "generador de vapor"),
        _corriente("Recalentador", pt.m_grupo["MP1"], e["crh"], e["rh"], dN, "generador de vapor"),
        _corriente("Escape de la turbina BP", pt.m_grupo["BP4"], e["escape_BP"], e["pozo"], dBP, "condensador", n=1),
        _corriente("Escape de la turbina de la BAA", pt.y_TBAA * m, e["escape_TBAA"], e["pozo"], dBP,
                   "condensador", n=1),
        _corriente("Vapor de sellos", c["f_cvs"] * m, agua.desde_ph(c["dren_CVS"].p, e["adm"].h), c["dren_CVS"],
                   dBP, "tren BP"),
    ]
    if con_extracciones:
        # Tren AP: E1 -> E2 -> E3 -> desaireador. Tren BP: E5 -> E6 -> E7 -> condensador.
        for claves, dren, est, dT, grupo in (
                (("E1", "E2", "E3"), c["dren_AP"], {"E1": e["E1"], "E2": e["crh"], "E3": e["E3"]}, dAP, "tren AP"),
                (("E5", "E6", "E7"), c["dren_BP"], {k: e[k] for k in ("E5", "E6", "E7")}, dBP, "tren BP")):
            D, d0 = 0.0, None
            for k in claves:
                d = dren[k]
                if d0 is not None:
                    cs.append(_corriente(f"Drenaje hacia {k}", D * m, d0, agua.desde_ph(d0.p, d.h), dT, grupo))
                cs.append(_corriente(f"Extracción {k}", y[k] * m, agua.desde_ph(d.p, est[k].h), d, dT, "extracciones"))
                D, d0 = D + y[k], d
            fin, nombre = (c["DA"], "Drenaje AP hacia el desaireador") if grupo == "tren AP" else \
                          (e["pozo"], "Drenaje BP hacia el condensador")
            cs.append(_corriente(nombre, D * m, d0, agua.desde_ph(d0.p, fin.h), dT, grupo))
        cs.append(_corriente("Extracción E4", y["E4"] * m, agua.desde_ph(p_DA, e["E4"].h), c["DA"], dAP,
                             "extracciones"))
    if T_bajo is not None and pt.Q_externo > 0:
        p_alm = agua.p_sat(T_bajo[1]) * MARGEN_P_ALMACEN
        a, b = agua.desde_pT(p_alm, T_bajo[1]), agua.desde_pT(p_alm, T_bajo[0])
        cs.append(_corriente("Almacén bajo", pt.Q_externo / (a.h - b.h), a, b, dN, "almacén bajo"))
    if con_auxiliares:
        r = lambda k: supuesto("tratamiento_agua", k)  # noqa: E731
        m_rep, m_pur = r("reposicion_frac") * m, r("purga_frac") * m
        cs += [
            _corriente("Reposición hasta el desaireador", m_rep, agua.desde_pT(p_BC, r("T_reposicion_C") + K0),
                       agua.desde_ph(p_BC, c["DA"].h), dBP, "tratamiento de agua"),
            _corriente("Reposición en el tren AP", m_pur, e["salida_BAA"], e["agua_alimentacion"], dAP,
                       "tratamiento de agua"),
            _corriente("Reposición en el economizador", m_pur, alim, f, dN, "tratamiento de agua"),
            _corriente("Purga del domo", m_pur, f, agua.desde_pT(gv.p_domo, r("T_purga_final_C") + K0), dN,
                       "tratamiento de agua"),
        ]
        Q_gen = pt.W_turbina - pt.P_bruta
        T1, T2 = (supuesto("auxiliares_calor", k) + K0 for k in ("T_ref_generador_ent_C", "T_ref_generador_sal_C"))
        cs.append(Corriente("Refrigeración del generador", ((T1, Q_gen), (T2, 0.0)), dN, "auxiliares"))
    return cs


def sal(gv: GV.PerfilGV, dT: float | None = None, n: int = 200) -> Corriente:
    """La sal de descarga como corriente caliente de caudal fijo (curvas balanceadas y pinch del GV)."""
    dT = supuesto("integracion", "contribucion_nuevos_K") if dT is None else dT
    Ts = np.linspace(gv.T_caliente, gv.T_fria, n + 1)
    return Corriente("Sal solar", tuple((float(T), gv.m_sal * sal_solar.delta_h(gv.T_fria, float(T))) for T in Ts),
                     dT, "sal")


def carga(rt: CG.CicloRT, horas: float | None = None) -> list[Corriente]:
    """Corrientes medias del período de carga (energía por ciclo / horas de carga a 150 MWe)."""
    seg = (rt.horas_carga() if horas is None else horas) * 3600.0
    dN = supuesto("integracion", "contribucion_nuevos_K")
    T_h, T_f = GV.T_sal_caliente(), rt.T_fria
    Q_sal = rt.E_res * dato("consorcio_a", "resistencia", "eficiencia") / seg
    dh = sal_solar.delta_h(T_f, T_h)
    cs = [Corriente("Sal en carga", tuple((float(T), Q_sal * sal_solar.delta_h(T_f, float(T)) / dh)
                                          for T in np.linspace(T_f, T_h, N_TRAMO + 1)), dN, "resistencias")]
    if rt.bc is None:
        return cs
    # Bomba de calor en cascada. Sus intercambiadores ya tienen acercamientos propios de 4,5-5 K
    # ([bomba_calor]): la contribución es la mitad del menor de ellos por corriente.
    bc = rt.bc
    dB = min(supuesto("bomba_calor", k) for k in ("aprox_evaporador_K", "dT_cascada_K", "aprox_subenfriamiento_K")) / 2
    Tc, Tk = rt.T_bajo
    Q_b = rt.Q_bajo * rt.t_desc / seg
    alto, bajo = supuesto_texto("bomba_calor", "fluido_alto"), supuesto_texto("bomba_calor", "fluido_bajo")
    # Etapa alta. El desobrecalentamiento se asigna a la temperatura de condensación: la descarga
    # sobrecalentada del compresor se enfría con inyección de agua y no llega al almacén como tal.
    h3 = CP.PropsSI("H", "T", bc.T_cond, "Q", 0, alto)
    h_sub = CP.PropsSI("H", "T", bc.T_sub, "P", bc.alta.p_cond * (1 + 1e-6), alto)
    m_a = Q_b / (bc.alta.q_cond + h3 - h_sub)
    Q_int = Q_b * (1.0 - 1.0 / bc.COP_alta)
    Q_fue = bc.calor_fuente(Q_b)
    Q_sub = m_a * (h3 - h_sub)
    # Etapa baja: condensación con el vapor sobrecalentado real de la descarga.
    hg = CP.PropsSI("H", "T", bc.T_int, "Q", 1, bajo)
    hl = CP.PropsSI("H", "T", bc.T_int, "Q", 0, bajo)
    x_sh = (bc.baja.q_cond - (hg - hl)) / bc.baja.q_cond
    cs += [
        Corriente("Agua del almacén bajo", ((Tc, 0.0), (Tk, Q_b)), dB, "bomba de calor"),
        Corriente("Condensador etapa alta (agua)", ((bc.T_cond, Q_b), (bc.T_cond, Q_sub), (bc.T_sub, 0.0)), dB,
                  "bomba de calor"),
        Corriente("Evaporador etapa alta (agua)", ((bc.T_int - supuesto("bomba_calor", "dT_cascada_K"), 0.0),
                                                   (bc.T_int - supuesto("bomba_calor", "dT_cascada_K"), Q_int)), dB,
                  "bomba de calor"),
        Corriente("Condensador etapa baja (amoníaco)", ((bc.baja.T_desc, Q_int), (bc.T_int, Q_int * (1 - x_sh)),
                                                        (bc.T_int, 0.0)), dB, "bomba de calor"),
        Corriente("Evaporador etapa baja (amoníaco)", ((bc.T_ev, 0.0), (bc.T_ev, Q_fue)), dB, "bomba de calor"),
        Corriente("Mar que se enfría", ((bc.T_fuente[0], Q_fue), (bc.T_fuente[1], 0.0)), dB, "bomba de calor"),
    ]
    return cs


def acercamiento_sal(corrientes: list[Corriente], gv: GV.PerfilGV, T_fria: float | None = None) -> tuple[float, float]:
    """(diferencia mínima sal - agua [K], T del agua [K]) si el generador fuera la red ideal.

    Usa la compuesta fría del generador de vapor contra la sal. Es una cota: supone que cada tramo de
    agua se calienta con la sal de la temperatura justa. En la configuración de T2.1 el recalentador
    toma sal solo sobre el evaporador, aunque su vapor entra a ~313 °C, más frío que la saturación;
    la diferencia entre esta cota y gv.dT_minimo mide lo que cuesta ese arreglo.
    T_fria: otra temperatura del tanque frío, con el caudal de sal que cierra el balance.
    """
    frias = [c for c in corrientes if c.grupo == "generador de vapor"]
    if not frias:
        raise ValueError("No hay corrientes del generador de vapor")
    T_f = gv.T_fria if T_fria is None else T_fria
    Q = sum(c.Q for c in frias)
    m_sal = Q / sal_solar.delta_h(T_f, gv.T_caliente)
    # El mínimo está en un vértice de la compuesta del agua: la sal es casi una recta.
    pares = [(GV.T_sal_desde_dh(T_f, H / m_sal) - T, T) for H, T in compuesta(frias, caliente=False)]
    return min(pares)
