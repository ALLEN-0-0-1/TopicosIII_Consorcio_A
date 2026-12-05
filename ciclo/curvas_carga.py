"""Curvas de heat rate y potencia neta entre 40 % y 105 % de carga (tarea T1.6, Hito 1).

Qué entrega
-----------
Para cada caudal de admisión entre 40 % y 105 %, con el condensador acoplado (T1.5) y el mar a la
temperatura pedida, en presión deslizante y en estrangulamiento:
potencia bruta, consumos propios, potencia neta, calor al vapor, heat rate neto (base PCS, con la
caldera original) y heat rate "de ciclo" (calor al vapor / potencia neta, sin caldera).

Por qué dos heat rates
----------------------
El heat rate neto con caldera es el de la unidad ORIGINAL (comparable con los 9600 kJ/kWh). En la
repotenciación la caldera desaparece y el calor lo entrega el generador de vapor de la sal: lo que
se hereda al Hito 2 es el heat rate de ciclo (cuánto calor al vapor cuesta cada kWh neto).

Física de la comparación deslizante vs estrangulamiento
-------------------------------------------------------
- Estrangulamiento: la caldera sigue a 16,7 MPa y la válvula lamina el vapor hasta la presión que
  pide Stodola. La laminación es isentálpica: no pierde energía pero sí exergía (genera entropía),
  y esa pérdida crece al bajar la carga.
- Deslizante: la válvula queda abierta y la presión de caldera baja con la carga. No hay
  laminación y además la bomba de alimentación trabaja menos (en esta planta la mueve una turbina
  con vapor del cruce, así que el ahorro aparece como menos vapor desviado de la BP).
  El precio: con menor presión de admisión baja la temperatura media de adición de calor
  (la saturación es más baja) y el agua de alimentación llega igual de fría que en el otro modo.

Hipótesis (además de las de T1.4 y T1.5)
----------------------------------------
- Consumos propios: parte fija + parte proporcional al caudal (supuestos.toml [consumos_carga_parcial]).
- η_caldera y η_gen constantes con la carga (la caldera se retira en la repotenciación; η_gen real
  cae ~0,3-0,5 puntos al 40 %, efecto menor declarado).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from ciclo import condensador_planta as CP
from ciclo import fuera_diseno as F
from salidas.tablas import Columna, escribir_tabla
from parametros import dato, supuesto

SEGUNDOS_POR_HORA = 3600.0
K0 = 273.15


@dataclass
class FilaCurva:
    modo: str
    T_mar_C: float
    carga_frac: float            # caudal de admisión / diseño
    P_bruta_MW: float
    consumos_MW: float
    P_neta_MW: float
    Q_vapor_MW: float
    HR_neto_kJ_kWh: float        # con la caldera original (PCS)
    HR_ciclo_kJ_kWh: float       # calor al vapor / potencia neta
    eta_neta_ciclo: float
    p_caldera_MPa: float
    p_cond_kPa: float
    T_agua_alim_C: float
    V_escape_frac: float
    humedad_escape: float
    dT_mar_K: float
    avisos: str


def consumos(cfg, m_frac: float, frac_fija: float | None = None) -> float:
    """Consumos propios [W] = 6 %·P_bruta_diseño·(f_fija + (1 - f_fija)·ṁ/ṁ0)."""
    f = supuesto("consumos_carga_parcial", "frac_fija") if frac_fija is None else frac_fija
    return cfg.consumos_frac * cfg.P_bruta * (f + (1.0 - f) * m_frac)


def punto(ref: F.Referencia, cond: CP.CondensadorMar, m_frac: float, T_mar: float, modo: str,
          frac_fija: float | None = None) -> FilaCurva:
    cfg = ref.cfg
    pp = CP.resolver_con_mar(ref, cond, m_frac, T_mar, modo)
    t = pp.turbina
    W_aux = consumos(cfg, m_frac, frac_fija)
    P_neta = t.P_bruta - W_aux
    if P_neta <= 0:
        raise ValueError(f"Potencia neta no positiva a {m_frac:.0%}")
    return FilaCurva(
        modo=modo, T_mar_C=T_mar - K0, carga_frac=m_frac,
        P_bruta_MW=t.P_bruta / 1e6, consumos_MW=W_aux / 1e6, P_neta_MW=P_neta / 1e6,
        Q_vapor_MW=t.Q_vapor / 1e6,
        HR_neto_kJ_kWh=SEGUNDOS_POR_HORA * t.Q_vapor / cfg.eta_caldera / P_neta,
        HR_ciclo_kJ_kWh=SEGUNDOS_POR_HORA * t.Q_vapor / P_neta,
        eta_neta_ciclo=P_neta / t.Q_vapor,
        p_caldera_MPa=t.p_caldera / 1e6, p_cond_kPa=pp.p_cond / 1e3,
        T_agua_alim_C=t.T_agua_alim - K0, V_escape_frac=t.V_escape / ref.diseno.V_escape,
        humedad_escape=t.humedad_escape, dT_mar_K=pp.dT_mar, avisos="; ".join(pp.avisos))


def curva(ref, cond, T_mar: float | None = None, modos=F.MODOS, cargas=None,
          frac_fija: float | None = None) -> list[FilaCurva]:
    T_mar = dato("unidad", "agua_mar", "T_media_C") + K0 if T_mar is None else T_mar
    if cargas is None:
        cargas = np.round(np.arange(dato("unidad", "restricciones", "flujo_admision_min_frac"),
                                    dato("unidad", "restricciones", "flujo_admision_max_frac") + 1e-9, 0.05), 3)
    return [punto(ref, cond, float(m), T_mar, modo, frac_fija) for modo in modos for m in cargas]


# Columnas de la tabla para personas (salidas/tablas.py): nombre con unidad y decimales con sentido
# físico. Las fracciones se muestran en % (escala 100).
COLUMNAS_CSV = [
    Columna("modo", "Modo de operación"),
    Columna("T_mar_C", "T agua de mar [°C]", 1),
    Columna("carga_frac", "Caudal de admisión [% diseño]", 0, 100),
    Columna("P_bruta_MW", "Potencia bruta [MW]", 1),
    Columna("consumos_MW", "Consumos propios [MW]", 1),
    Columna("P_neta_MW", "Potencia neta [MW]", 1),
    Columna("Q_vapor_MW", "Calor al vapor [MW]", 1),
    Columna("HR_neto_kJ_kWh", "Heat rate neto PCS [kJ/kWh]", 0),
    Columna("HR_ciclo_kJ_kWh", "Heat rate del ciclo sin caldera [kJ/kWh]", 0),
    Columna("eta_neta_ciclo", "Rendimiento neto del ciclo [%]", 2, 100),
    Columna("p_caldera_MPa", "Presión de caldera [MPa]", 2),
    Columna("p_cond_kPa", "Presión de condensación [kPa]", 2),
    Columna("T_agua_alim_C", "T agua de alimentación [°C]", 1),
    Columna("V_escape_frac", "Flujo volumétrico de escape [% diseño]", 1, 100),
    Columna("humedad_escape", "Humedad de escape [%]", 2, 100),
    Columna("dT_mar_K", "Salto del agua de mar [K]", 2),
    Columna("avisos", "Avisos"),
]


def guardar_csv(filas: list[FilaCurva], ruta: Path) -> Path:
    """Tabla legible en Excel (ver salidas/tablas.py), ordenada por modo, mar y carga."""
    orden = sorted(filas, key=lambda f: (f.modo, f.T_mar_C, f.carga_frac))
    return escribir_tabla(ruta, [asdict(f) for f in orden], COLUMNAS_CSV)
