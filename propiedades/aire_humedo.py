"""Propiedades del aire húmedo (capacidad C2 del enunciado) sobre CoolProp HAPropsSI.

Origen: módulo C2 escrito por el grupo (cuaderno "C2_modulo aire humedo", 05/12/2026), adaptado a
las convenciones del repositorio (PropiedadError, docstrings, sin instalación de paquetes dentro del
código y sin el balance de prueba antiguo que venía pegado al final del cuaderno).

Por qué aire HÚMEDO y no aire seco
---------------------------------
El enunciado (C2) no acepta tratar el aire húmedo como gas seco. El vapor de agua cambia la
entalpía del aire de forma importante: a 13,5 °C y 80 % de humedad relativa el aire lleva ~7,7 g
de agua por kg de aire seco, y esa agua aporta ~19 kJ/kg de entalpía latente, más de la mitad de la
entalpía total. Si el aire se enfría bajo su punto de rocío, el agua condensa y libera ese calor.

Base de cálculo
---------------
Todo es POR KILOGRAMO DE AIRE SECO (kg_as), que es la base de la psicrometría: el aire seco pasa
inalterado por los procesos, mientras que la cantidad de agua cambia (condensa o se evapora).
HAPropsSI usa el modelo de gas real de Hyland y Wexler con factores de mejora (ASHRAE RP-1485,
Herrmann, Kretzschmar y Gatley 2009, HVAC&R Research 15(5) 961-986, doi:10.1080/10789669.2009.10390874).

Estado de referencia (importa para la exergía, C7)
--------------------------------------------------
HAPropsSI fija h = 0 para el aire seco a 0 °C y para el agua líquida en el punto triple. CoolProp
'Water' (IAPWS-95) también fija el líquido en el punto triple, así que la entalpía del condensado
calculada con propiedades/agua.py es coherente con la del aire húmedo (diferencia < 1 J/kg).

Convenciones: SI estricto (Pa, K, J/kg_as, m³/kg_as). Ninguna función devuelve NaN.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import CoolProp.CoolProp as CP

from propiedades import agua
from propiedades.agua import PropiedadError

# Rango que se acepta en este módulo (más estrecho que el de HAPropsSI, -143 a 350 °C): cubre
# cualquier intercambio con el ambiente de Coronel y el aire de una bomba de calor.
T_MIN = 200.0     # K
T_MAX = 473.15    # K
T_CONGELACION = 273.15  # K: bajo esto el condensado sería hielo (no modelado)


@dataclass(frozen=True)
class EstadoAire:
    p: float      # Pa
    T: float      # K
    R: float      # humedad relativa, 0-1
    W: float      # razón de humedad, kg_v/kg_as
    T_dp: float   # K, punto de rocío
    T_wb: float   # K, bulbo húmedo
    h: float      # J/kg_as
    s: float      # J/(kg_as·K)
    v: float      # m³/kg_as
    cp: float     # J/(kg_as·K)

    @property
    def rho_as(self) -> float:
        """kg de aire seco por m³ de mezcla."""
        return 1.0 / self.v


def _ha(salida: str, *entradas) -> float:
    try:
        x = CP.HAPropsSI(salida, *entradas)
    except ValueError as err:
        raise PropiedadError(f"HAPropsSI no pudo calcular {salida} con {entradas}: {err}") from err
    if not math.isfinite(x):
        raise PropiedadError(f"HAPropsSI devolvió {x} para {salida} con {entradas}")
    return x


def _validar(p: float, T: float, R: float | None = None, W: float | None = None) -> None:
    if p <= 0:
        raise PropiedadError(f"La presión debe ser positiva (p = {p} Pa)")
    if not T_MIN <= T <= T_MAX:
        raise PropiedadError(f"Temperatura fuera del rango del módulo [{T_MIN}, {T_MAX}] K (T = {T} K)")
    if R is not None and not 0.0 <= R <= 1.0:
        raise PropiedadError(f"La humedad relativa debe estar entre 0 y 1 (R = {R})")
    if W is not None and W < 0.0:
        raise PropiedadError(f"La razón de humedad no puede ser negativa (W = {W})")


def estado_pTR(p: float, T: float, R: float) -> EstadoAire:
    """Estado del aire húmedo dados p [Pa], T [K] y humedad relativa R [0-1]."""
    _validar(p, T, R=R)
    e = ("P", p, "T", T, "R", R)
    return EstadoAire(p=p, T=T, R=R, W=_ha("W", *e), T_dp=_ha("D", *e), T_wb=_ha("B", *e),
                      h=_ha("H", *e), s=_ha("S", *e), v=_ha("V", *e), cp=_ha("C", *e))


def estado_pTW(p: float, T: float, W: float) -> EstadoAire:
    """Estado dados p, T y razón de humedad W [kg_v/kg_as]. Rechaza aire sobresaturado."""
    _validar(p, T, W=W)
    W_sat = _ha("W", "P", p, "T", T, "R", 1.0)
    if W > W_sat * (1.0 + 1e-9):
        raise PropiedadError(f"Aire sobresaturado: W = {W:.6f} > W_sat = {W_sat:.6f} kg/kg_as")
    R = 1.0 if W >= W_sat else _ha("R", "P", p, "T", T, "W", W)
    return estado_pTR(p, T, R)


@dataclass(frozen=True)
class ResultadoIntercambio:
    estado: EstadoAire
    q: float        # J/kg_as, calor AGREGADO al aire (negativo si se enfría)
    m_cond: float   # kg de agua condensada por kg_as


def intercambio_calor(e1: EstadoAire, T2: float) -> ResultadoIntercambio:
    """Calentamiento o enfriamiento a presión constante hasta T2 [K].

    Física (balance de energía por kg_as):  q = h2 - h1 + m_cond·h_f(T2)
    - Si T2 ≥ punto de rocío: proceso sensible, W constante, no condensa.
    - Si T2 < punto de rocío: el aire sale saturado (R = 1) y el exceso de agua sale como líquido
      saturado a T2, llevándose su entalpía h_f (IAPWS, misma referencia que HAPropsSI).
    """
    if T2 >= e1.T_dp:
        e2 = estado_pTW(e1.p, T2, e1.W)
        return ResultadoIntercambio(e2, e2.h - e1.h, 0.0)
    if T2 < T_CONGELACION:
        raise PropiedadError(f"T2 = {T2 - 273.15:.2f} °C: el condensado se congelaría (no modelado)")
    e2 = estado_pTR(e1.p, T2, 1.0)
    m_cond = e1.W - e2.W
    h_f = agua.desde_Tx(T2, 0.0).h
    return ResultadoIntercambio(e2, (e2.h - e1.h) + m_cond * h_f, m_cond)


def mezcla_adiabatica(e1: EstadoAire, m1: float, e2: EstadoAire, m2: float) -> tuple[EstadoAire, float]:
    """Mezcla adiabática de dos corrientes a la misma presión. m1, m2 en kg_as/s.

    Se conservan el aire seco, el agua y la energía:  W3 = Σm·W / Σm ;  h3 = Σm·h / Σm.
    Devuelve (estado de mezcla, caudal de aire seco).
    """
    if m1 < 0 or m2 < 0 or m1 + m2 == 0:
        raise PropiedadError("Los caudales de aire seco deben ser no negativos y no ambos nulos")
    if abs(e1.p - e2.p) > 1.0:
        raise PropiedadError("Las corrientes a mezclar deben estar a la misma presión")
    m3 = m1 + m2
    W3 = (m1 * e1.W + m2 * e2.W) / m3
    h3 = (m1 * e1.h + m2 * e2.h) / m3
    T3 = _ha("T", "P", e1.p, "H", h3, "W", W3)
    return estado_pTW(e1.p, T3, W3), m3
