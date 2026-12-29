"""Bomba de calor de carga en cascada (tarea T2.2, Hito 2): COP real contra Carnot y Lorenz.

Qué hace
--------
Carga el almacén bajo de agua presurizada (≤ 200 °C, Tabla 2) tomando calor del mar (C5/C6 de la
configuración). Un salto de ~200 K no se hace con un solo fluido (el agua a 5 °C tiene un volumen
específico de ~147 m³/kg: compresor imposible), así que se usan dos ciclos en cascada (C10):

    mar (13,5 -> 8,5 °C) --> [amoníaco: evapora ~4 °C, condensa a T_int]
                         --> intercambiador de cascada (ΔT_cascada)
                         --> [agua: evapora a T_int - ΔT_cascada, condensa a T_alm_caliente + acercamiento,
                              y el condensado se SUBENFRÍA contra el agua fría del almacén]

Por qué el subenfriamiento importa: el sumidero no está a temperatura constante, el agua del
almacén se calienta de T_fría a T_caliente. Un condensador a temperatura fija desperdicia ese
deslizamiento; subenfriar el condensado hasta T_fría + acercamiento entrega calor extra sin trabajo
extra de compresor (más calor por el mismo kg comprimido).

COP de la cascada (balance de las dos etapas, el calor de condensación de la baja es el de
evaporación de la alta):
    1/COP = 1/COP_alta + (1 - 1/COP_alta)/COP_baja

Cotas que pide 2.2 (ec. 3 del enunciado):
    Carnot: T_sum,sal/(T_sum,sal - T_fue,sal): máquina reversible entre las temperaturas extremas de
            las corrientes (agua del almacén a la salida, mar a la salida). Ignora el deslizamiento.
    Lorenz: T̄_sum/(T̄_sum - T̄_fue), con T̄ = Δh/Δs de cada corriente (agua del almacén y mar).
            Para cp casi constante, T̄ = (T2 - T1)/ln(T2/T1) (media logarítmica).

Se reutiliza el ciclo simple de C6 (propiedades/fluido_bc.py). La temperatura intermedia se elige
por barrido (máximo COP). Convenciones: SI estricto; ningún NaN.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import CoolProp.CoolProp as CP

from parametros import dato, supuesto, supuesto_texto
from propiedades.agua import PropiedadError
from propiedades.fluido_bc import CicloBC, ciclo_simple

K0 = 273.15
PASO_T_INT = 1.0  # K, resolución del barrido de la temperatura intermedia (numérico, no físico)


def T_media_termo(T1: float, T2: float) -> float:
    """T̄ = Δh/Δs de una corriente con cp constante (media logarítmica) [K]."""
    if T1 <= 0 or T2 <= 0:
        raise PropiedadError("Temperaturas no positivas en la media termodinámica")
    return T1 if abs(T2 - T1) < 1e-9 else (T2 - T1) / math.log(T2 / T1)


@dataclass
class Cascada:
    COP: float
    COP_carnot: float
    COP_lorenz: float
    T_int: float              # K, condensación de la etapa baja
    baja: CicloBC
    alta: CicloBC
    COP_alta: float           # con subenfriamiento
    T_ev: float               # K
    T_cond: float             # K
    T_sub: float              # K, salida del condensado subenfriado
    T_fuente: tuple[float, float]   # K (entrada, salida) del mar
    T_sumidero: tuple[float, float]  # K (entrada, salida) del agua del almacén

    @property
    def fraccion_lorenz(self) -> float:
        return self.COP / self.COP_lorenz

    def calor_fuente(self, Q_sumidero: float) -> float:
        """Calor que se toma del mar [W] para entregar Q_sumidero: Q_sum·(1 - 1/COP)."""
        return Q_sumidero * (1.0 - 1.0 / self.COP)


def _compresion_etapas(c: CicloBC, h3: float, h_sub: float, n: int, eta: float) -> CicloBC:
    """Reemplaza la compresión única de `c` por n etapas de igual razón de presiones.

    Entre etapas se inyecta condensado subenfriado, que se evapora y enfría el vapor hasta el mismo
    recalentamiento de la succión. El vapor más frío ocupa menos volumen y cuesta menos comprimirlo, y el
    agua inyectada llega al condensador: no se pierde calor. Los valores por kg quedan referidos al vapor
    que condensa, igual que en el ciclo simple."""
    f = c.fluido
    r = c.razon_p ** (1.0 / n)
    p, m, W, T_max = c.p_ev, 1.0, 0.0, 0.0
    h2 = 0.0
    for i in range(n):
        T1 = CP.PropsSI("T", "P", p, "Q", 1, f) + c.SH
        h1, s1 = CP.PropsSI("H", "T", T1, "P", p, f), CP.PropsSI("S", "T", T1, "P", p, f)
        if i:
            m *= (h2 - h_sub) / (h1 - h_sub)       # balance de energía de la inyección
        p *= r
        h2 = h1 + (CP.PropsSI("H", "P", p, "S", s1, f) - h1) / eta
        W += m * (h2 - h1)
        T_max = max(T_max, CP.PropsSI("T", "P", p, "H", h2, f))
    w, q = W / m, h2 - h3
    return replace(c, razon_p=r, T_desc=T_max, w=w, q_cond=q, COP=q / w, VHC=c.VHC / c.q_cond * q * m)


def cascada(T_sum_ent: float, T_sum_sal: float, T_mar: float | None = None, etapas: int = 1) -> Cascada:
    """Cascada amoníaco/agua con subenfriamiento para un sumidero T_sum_ent -> T_sum_sal [K].

    etapas: de compresión del vapor de agua (1 = Hito 2; razon_p y T_desc son por etapa)."""
    if etapas < 1:
        raise ValueError("El compresor necesita al menos una etapa")
    if T_sum_sal > dato("consorcio_a", "bomba_calor", "T_sumidero_max_C") + K0 + 1e-9:
        raise PropiedadError("El sumidero de la bomba de calor supera 200 °C (Tabla 2)")
    eta = dato("consorcio_a", "bomba_calor", "eta_isentropica_compresor")
    T_mar = dato("unidad", "agua_mar", "T_media_C") + K0 if T_mar is None else T_mar
    T_mar_sal = T_mar - supuesto("bomba_calor", "dT_mar_K")
    T_ev = T_mar_sal - supuesto("bomba_calor", "aprox_evaporador_K")
    T_cond = T_sum_sal + supuesto("bomba_calor_C6", "acercamiento_cond_K")
    T_sub = T_sum_ent + supuesto("bomba_calor", "aprox_subenfriamiento_K")
    dT_cas = supuesto("bomba_calor", "dT_cascada_K")
    baja_f, alta_f = supuesto_texto("bomba_calor", "fluido_bajo"), supuesto_texto("bomba_calor", "fluido_alto")
    if T_sub >= T_cond:
        raise PropiedadError("El subenfriamiento no tiene sentido: el agua fría del almacén está sobre la condensación")
    mejor = None
    T_int = T_ev + 20.0
    while T_int < T_cond - 20.0:
        try:
            cb = ciclo_simple(baja_f, T_ev, T_int, eta)
            ca = ciclo_simple(alta_f, T_int - dT_cas, T_cond, eta)
        except (PropiedadError, ValueError):
            T_int += PASO_T_INT
            continue
        h3 = CP.PropsSI("H", "T", T_cond, "Q", 0, alta_f)
        h_sub = CP.PropsSI("H", "T", T_sub, "P", ca.p_cond * (1 + 1e-6), alta_f)
        if etapas > 1:
            ca = _compresion_etapas(ca, h3, h_sub, etapas, eta)
        h2 = h3 + ca.q_cond
        cop_a = (h2 - h_sub) / ca.w
        cop = 1.0 / (1.0 / cop_a + (1.0 - 1.0 / cop_a) / cb.COP)
        if mejor is None or cop > mejor[0]:
            mejor = (cop, T_int, cb, ca, cop_a)
        T_int += PASO_T_INT
    if mejor is None:
        raise PropiedadError("Ninguna temperatura intermedia da una cascada válida")
    cop, T_int, cb, ca, cop_a = mejor
    T_fue = T_media_termo(T_mar_sal, T_mar)
    T_sum = T_media_termo(T_sum_ent, T_sum_sal)
    return Cascada(COP=cop, COP_carnot=T_sum_sal / (T_sum_sal - T_mar_sal), COP_lorenz=T_sum / (T_sum - T_fue),
                   T_int=T_int, baja=cb, alta=ca, COP_alta=cop_a, T_ev=T_ev, T_cond=T_cond, T_sub=T_sub,
                   T_fuente=(T_mar, T_mar_sal), T_sumidero=(T_sum_ent, T_sum_sal))
