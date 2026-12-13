"""Condensador con agua de mar acoplado a la turbina fuera de diseño (tarea T1.5, Hito 1).

Qué resuelve
------------
1. La curva de presión de condensación en función de la temperatura del mar y del flujo de vapor
   de escape (pedido de 1.5).
2. Qué restricción de la máquina se activa primero al subir la carga, para cada temperatura de mar.

Por qué hay que acoplar
-----------------------
La presión de condensación depende del calor rechazado (Q = UA·LMTD = ṁ_cw·Δh_mar), y el calor
rechazado depende de la presión: a menor presión la turbina expande más, saca más trabajo y rechaza
algo menos de calor, pero el vapor sale con MUCHO más volumen específico (v_g casi se duplica entre 5
y 2,5 kPa). Ese volumen es el que vigila la restricción de +15 % de flujo volumétrico de escape.
Se resuelve por punto fijo en p_cond:

    p_cond supuesta --> turbina fuera de diseño (T1.4) --> Q_cond --> condensador (UA, ṁ_cw fijos) --> p_cond nueva

Converge en pocas iteraciones porque Q_cond cambia poco con p_cond (≈0,3 % por kPa).

Modelo del condensador: hipótesis A de T1.3 (adoptada)
------------------------------------------------------------------
- UA constante, calibrado para 5,0 kPa con mar a 13,5 °C al 100 % de carga.
- Caudal de agua de mar constante (bombas de velocidad fija), elegido para que el salto del mar sea
  exactamente 8 K al 105 % de admisión en el mar más desfavorable. Ahora se recalcula con el calor
  rechazado del modelo ACOPLADO (no 1,05·Q_diseño como en T1.3): al 105 % la turbina rechaza
  algo más de 1,05 veces el calor de diseño (más pérdida de escape), y con el criterio antiguo el
  salto superaría 8 K.
- Calibración simultánea: UA depende de ṁ_cw y ṁ_cw de UA (vía p_cond a 105 %) → punto fijo.
"""
from __future__ import annotations

from dataclasses import dataclass

from ciclo import condensador as C
from ciclo import fuera_diseno as F
from parametros import dato
from propiedades import agua_mar as M
from propiedades.agua import PropiedadError

K0 = 273.15  # solo para convertir los °C de los .toml


@dataclass(frozen=True)
class CondensadorMar:
    UA: float      # W/K
    m_cw: float    # kg/s de agua de mar
    S: float       # kg/kg


@dataclass
class PuntoPlanta:
    T_mar: float                  # K
    turbina: F.Punto
    cond: C.PuntoCondensador
    iteraciones: int
    avisos: list[str]

    @property
    def p_cond(self) -> float:
        return self.cond.p

    @property
    def dT_mar(self) -> float:
        return self.cond.diag.dT


def resolver_con_mar(ref: F.Referencia, cond: CondensadorMar, m_frac: float, T_mar: float,
                     modo: str = "deslizante", tol: float = 1e-7, max_iter: int = 60,
                     op: F.OperacionTren | None = None) -> PuntoPlanta:
    """Punto de operación con el condensador acoplado (punto fijo en p_cond).

    op: operación del tren de regeneración (T2.1); None = tren completo de T1.4.
    """
    p = ref.diseno.p["cond"]
    for it in range(1, max_iter + 1):
        pt = F.resolver_fuera_diseno(ref, m_frac, modo, p_cond=p, op=op)
        pc = C.presion_condensacion(pt.Q_cond, cond.m_cw, T_mar, cond.UA, S=cond.S)
        if abs(pc.p / p - 1.0) < tol:
            pt = F.resolver_fuera_diseno(ref, m_frac, modo, p_cond=pc.p, op=op)
            av = list(pt.avisos)
            if pc.diag.dT > dato("unidad", "restricciones", "dT_agua_mar_max_K") + 1e-6:
                av.append(f"Salto del agua de mar {pc.diag.dT:.2f} K > 8 K")
            return PuntoPlanta(T_mar, pt, pc, it, av)
        p = pc.p
    raise PropiedadError(f"Acople turbina-condensador no convergió (m_frac={m_frac}, T_mar={T_mar - K0:.1f} °C)")


def calibrar_condensador(ref: F.Referencia, tol: float = 1e-8, max_iter: int = 50) -> CondensadorMar:
    """Hipótesis A con el calor rechazado del modelo acoplado.

    Condiciones simultáneas:
      (a) 100 % de admisión, mar 13,5 °C  ->  p_cond = 5,0 kPa (Tabla 1)       -> fija UA
      (b) 105 % de admisión, peor mar      ->  ΔT_mar = 8 K (límite)              -> fija ṁ_cw
    En (a) la turbina es exactamente el diseño (Q_cond conocido). En (b) el calor rechazado cambia
    un poco con la temperatura del mar (con mar caliente p_cond sube, la turbina saca menos trabajo
    y rechaza algo más de calor), así que se evalúa en las tres temperaturas de la Tabla 1 y se
    toma el mayor caudal requerido (resulta el mar caliente, 16,5 °C).
    """
    S = M.salinidad_declarada()
    T_media = dato("unidad", "agua_mar", "T_media_C") + K0
    mares = [dato("unidad", "agua_mar", k) + K0 for k in ("T_min_C", "T_media_C", "T_max_C")]
    f_max = dato("unidad", "restricciones", "flujo_admision_max_frac")
    dT_max = dato("unidad", "restricciones", "dT_agua_mar_max_K")
    Q_d, p_d = ref.diseno.Q_cond, ref.diseno.p["cond"]
    m_cw = M.caudal_para_dT(f_max * Q_d, T_media, dT_max, S=S)  # arranque: criterio de T1.3
    for _ in range(max_iter):
        UA = C.UA_desde_punto(Q_d, m_cw, T_media, p_d, S=S)
        cond = CondensadorMar(UA, m_cw, S)
        req = []
        for T in mares:
            pp = resolver_con_mar(ref, cond, f_max, T)
            req.append(M.caudal_para_dT(pp.turbina.Q_cond, T, dT_max, S=S))
        m_nuevo = max(req)
        if abs(m_nuevo / m_cw - 1.0) < tol:
            return CondensadorMar(C.UA_desde_punto(Q_d, m_nuevo, T_media, p_d, S=S), m_nuevo, S)
        m_cw = m_nuevo
    raise PropiedadError("La calibración del condensador no convergió")


def carga_limite(ref: F.Referencia, cond: CondensadorMar, T_mar: float, modo: str = "deslizante",
                 lo: float | None = None, hi: float | None = None,
                 n_grilla: int = 14) -> dict[str, float | None]:
    """Carga (fracción de admisión) a la que se activa cada restricción al subir desde el 40 %.

    Devuelve {restricción: m_frac de activación o None si no se activa en [40 %, 105 %]}.
    Restricciones que crecen con la carga: flujo volumétrico máximo (+15 %), ΔT del mar (8 K),
    humedad de escape (12 %) y flujo de admisión (105 %, que es el borde del barrido).
    Se busca por bisección sobre la carga cada margen que cambia de signo.
    """
    r = lambda k: dato("unidad", "restricciones", k)  # noqa: E731
    lo = r("flujo_admision_min_frac") if lo is None else lo
    hi = r("flujo_admision_max_frac") if hi is None else hi
    V0 = ref.diseno.V_escape

    def margenes(m):
        pp = resolver_con_mar(ref, cond, m, T_mar, modo)
        return {"flujo volumétrico de escape ≤ 115 %": r("flujo_vol_escape_max_frac") - pp.turbina.V_escape / V0,
                "salto del agua de mar ≤ 8 K": r("dT_agua_mar_max_K") - pp.dT_mar,
                "humedad de escape ≤ 12 %": r("humedad_escape_max") - pp.turbina.humedad_escape}

    # Los márgenes NO son monótonos con la carga: el flujo volumétrico de escape, por ejemplo, tiene
    # un máximo intermedio (al subir la carga sube ṁ pero también p_cond, y v_g cae). Por eso se
    # barre una grilla y se refina por bisección el PRIMER cruce desde abajo.
    import numpy as np
    grilla = list(np.linspace(lo, hi, n_grilla))
    vals = [margenes(m) for m in grilla]
    res: dict[str, float | None] = {}
    for k in vals[0]:
        res[k] = None
        for i, v in enumerate(vals):
            if v[k] <= 0:
                if i == 0:
                    res[k] = float(lo)   # ya violada en el mínimo técnico
                    break
                a, b = grilla[i - 1], grilla[i]
                while b - a > 1e-4:
                    c = 0.5 * (a + b)
                    if margenes(c)[k] > 0:
                        a = c
                    else:
                        b = c
                res[k] = float(0.5 * (a + b))
                break
    res["flujo de admisión ≤ 105 %"] = hi
    return res
