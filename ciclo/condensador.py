"""Condensador de superficie refrigerado con agua de mar (tareas T1.3 y T1.5).

Qué hace este módulo
--------------------
Responde las preguntas que el proyecto le hace al condensador existente de Bocamina II:

1. ``diagnostico_temperaturas``: ¿son compatibles entre sí una presión de condensación, una
   temperatura de captación y un salto del agua de mar? (verificación de consistencia, T1.3).
   Solo usa temperaturas: no necesita conocer el calor rechazado ni el tamaño del equipo.
2. ``UA_desde_punto``: calibra la conductancia UA [W/K] del condensador a partir de un punto
   de operación conocido (el punto de diseño).
3. ``presion_condensacion``: con UA y caudal de circulación fijos, ¿a qué presión condensa el
   vapor cuando cambian la temperatura del mar o el calor rechazado? (base de la curva de T1.5).

Física del condensador (por qué las ecuaciones son estas)
---------------------------------------------------------
Del lado del vapor, el fluido condensa a temperatura constante T_sat(p). Del lado del agua de
mar, el agua se calienta de T_e a T_s. No hay cruce posible: T_s < T_sat siempre.

  ΔT  = T_s - T_e                 salto del agua de mar (límite ambiental: 8 K)
  TTD = T_sat - T_s               diferencia terminal ("terminal temperature difference")
  ITD = T_sat - T_e = ΔT + TTD    diferencia inicial de temperaturas

Por lo tanto  T_sat = T_e + ΔT + TTD : la presión de condensación queda fijada por la
temperatura del mar MÁS dos "escalones". El primero (ΔT) lo fija el caudal de circulación
(balance de energía del agua de mar); el segundo (TTD) lo fija el tamaño y la limpieza del
equipo (transferencia de calor).

Como un lado tiene temperatura constante, la efectividad del intercambiador es

  ε = ΔT / ITD = 1 - exp(-NTU),   NTU = UA / (ṁ_cw · cp)

y la diferencia media logarítmica es LMTD = ΔT / ln(ITD / TTD). Ambas formas son la misma
ecuación: Q = UA · LMTD = ṁ_cw · cp · ΔT.

Hipótesis del modelo (declaradas en parametros/supuestos.toml, sección [condensador])
------------------------------------------------------------------------------------
- Condensación a una sola presión (condensador de una carcasa; sin subenfriamiento del
  condensado ni efecto del aire no condensable sobre T_sat).
- UA constante: se ignora la variación del coeficiente global con la temperatura del agua y
  con la carga del lado vapor. Es la primera aproximación; T1.5 puede refinarla (p. ej. con
  correcciones tipo HEI o las relaciones de Laskowski para condiciones fuera de diseño).
- El calor del agua de mar se calcula con diferencias de entalpía de MITSW (agua_mar.py), no con
  cp·ΔT de agua dulce: el enunciado (C3) exige agua de mar.

Convenciones: SI estricto (Pa, K, J/kg, W, W/K). Ninguna función devuelve NaN.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from propiedades import agua
from propiedades import agua_mar
from propiedades.agua import PropiedadError


# ---------------------------------------------------------------------------
# 1. Diagnóstico solo con temperaturas (consistencia de datos, T1.3)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class DiagnosticoTemperaturas:
    """Escalones de temperatura de un punto de operación del condensador. Todo en K."""
    T_sat: float   # K  temperatura de saturación a la presión de condensación
    T_e: float     # K  captación de agua de mar
    T_s: float     # K  descarga de agua de mar
    dT: float      # K  salto del agua de mar
    TTD: float     # K  T_sat - T_s
    ITD: float     # K  T_sat - T_e
    LMTD: float    # K  diferencia media logarítmica
    eps: float     # -  efectividad ΔT/ITD
    NTU: float     # -  número de unidades de transferencia, -ln(1-ε)


def diagnostico_temperaturas(p_cond: float, T_e: float, dT: float) -> DiagnosticoTemperaturas:
    """Escalones de temperatura si el vapor condensa a p_cond [Pa], el mar entra a T_e [K] y
    se calienta dT [K].

    Es la verificación de T1.3: si el TTD resultante sale fuera de lo razonable para un
    condensador de superficie, los tres datos no son coherentes entre sí.
    Lanza PropiedadError si el agua saldría a T_sat o más (intercambiador imposible).
    """
    if dT <= 0:
        raise PropiedadError(f"El salto del agua de mar debe ser positivo: dT={dT} K")
    T_sat = agua.T_sat(p_cond)
    T_s = T_e + dT
    TTD = T_sat - T_s
    ITD = T_sat - T_e
    if TTD <= 0:
        raise PropiedadError(
            f"Imposible: el agua de mar saldría a {T_s - 273.15:.2f} °C, sobre la saturación "
            f"{T_sat - 273.15:.2f} °C a {p_cond / 1e3:.3g} kPa (TTD={TTD:.2f} K)")
    eps = dT / ITD
    return DiagnosticoTemperaturas(
        T_sat=T_sat, T_e=T_e, T_s=T_s, dT=dT, TTD=TTD, ITD=ITD,
        LMTD=dT / math.log(ITD / TTD), eps=eps, NTU=-math.log(1.0 - eps))


def presion_con_TTD(T_e: float, dT: float, TTD: float) -> float:
    """Presión de condensación [Pa] que resulta de T_sat = T_e + dT + TTD.

    Responde: "con un condensador razonable (TTD dado), ¿qué presión daría este mar?".
    """
    if TTD <= 0 or dT <= 0:
        raise PropiedadError(f"dT y TTD deben ser positivos: dT={dT}, TTD={TTD}")
    return agua.p_sat(T_e + dT + TTD)


# ---------------------------------------------------------------------------
# 2. Modelo con UA y caudal fijos (calibración y operación, T1.3 -> T1.5)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class PuntoCondensador:
    """Resultado de un punto de operación con UA y caudal conocidos."""
    p: float       # Pa   presión de condensación
    Q: float       # W    calor rechazado al mar
    m_cw: float    # kg/s caudal de agua de mar
    UA: float      # W/K  conductancia global
    diag: DiagnosticoTemperaturas


def UA_desde_punto(Q: float, m_cw: float, T_e: float, p_cond: float,
                   S: float | None = None) -> float:
    """Calibra UA [W/K] para que el condensador rechace Q [W] a p_cond [Pa] con caudal m_cw.

    Pasos: (1) balance de energía del mar con MITSW -> T_s; (2) LMTD con T_sat(p_cond);
    (3) UA = Q / LMTD.
    """
    if Q <= 0:
        raise PropiedadError(f"Q debe ser positivo: {Q} W")
    T_s = agua_mar.T_salida(Q, m_cw, T_e, S=S)
    d = diagnostico_temperaturas(p_cond, T_e, T_s - T_e)
    return Q / d.LMTD


def presion_condensacion(Q: float, m_cw: float, T_e: float, UA: float,
                         S: float | None = None) -> PuntoCondensador:
    """Presión de condensación [Pa] con UA [W/K] y caudal m_cw [kg/s] fijos.

    Física: el balance del mar fija T_s (y el ΔT). La transferencia fija cuánto debe estar
    T_sat sobre el agua: ln(ITD/TTD) = NTU = UA / (ṁ·cp_medio). Despejando,
        T_sat = (r·T_s - T_e) / (r - 1),  con r = exp(NTU).
    Se usa el cp medio que resulta del propio balance con entalpías (Δh/ΔT), de modo que
    las formas Q = ṁ·Δh y Q = UA·LMTD son exactamente consistentes.
    """
    if UA <= 0:
        raise PropiedadError(f"UA debe ser positivo: {UA} W/K")
    T_s = agua_mar.T_salida(Q, m_cw, T_e, S=S)
    dT = T_s - T_e
    cp_medio = Q / (m_cw * dT)
    r = math.exp(UA / (m_cw * cp_medio))
    T_sat = (r * T_s - T_e) / (r - 1.0)
    p = agua.p_sat(T_sat)
    return PuntoCondensador(p=p, Q=Q, m_cw=m_cw, UA=UA,
                            diag=diagnostico_temperaturas(p, T_e, dT))
