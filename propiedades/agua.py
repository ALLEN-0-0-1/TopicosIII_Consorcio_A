"""Propiedades de agua y vapor (capacidad C1) sobre CoolProp.

Convenciones:
- Todo en SI estricto dentro del módulo: Pa, K, J/kg, J/(kg K), m3/kg.
- La conversión a MPa, °C o kJ/kg se hace solo al mostrar resultados (ver `unidades`).
- Ninguna función devuelve NaN: si CoolProp falla, se lanza PropiedadError con el contexto.
"""
from __future__ import annotations

from dataclasses import dataclass
import CoolProp.CoolProp as CP

BACKEND = "HEOS"  # IAPWS-95. Alternativa: "IF97" (formulación industrial de las tablas de vapor)
_AS = CP.AbstractState(BACKEND, "Water")


class PropiedadError(ValueError):
    """Estado fuera de rango o mal definido."""


def usar_backend(nombre: str) -> None:
    """Cambia el backend global ("HEOS" o "IF97"), p. ej. para la validación."""
    global BACKEND, _AS
    BACKEND = nombre
    _AS = CP.AbstractState(nombre, "Water")


@dataclass(frozen=True)
class Estado:
    p: float        # Pa
    T: float        # K
    h: float        # J/kg
    s: float        # J/(kg K)
    v: float        # m3/kg
    x: float | None  # título; None si es líquido subenfriado o vapor sobrecalentado

    @property
    def humedad(self) -> float:
        """Fracción de líquido (1 - x); 0 fuera de la campana."""
        return 0.0 if self.x is None else 1.0 - self.x


# Rango de validez declarado de cada formulación. CoolProp EXTRAPOLA fuera de él sin avisar
# (p. ej. entrega h a 5000 K), así que el rango se verifica aquí explícitamente.
RANGO = {
    "HEOS": {"T": (273.16, 1273.15), "p_max": 1000e6},  # IAPWS-95
    "IF97": {"T": (273.15, 1073.15), "p_max": 100e6},   # IAPWS-IF97, regiones 1-4
}


def _estado(par: int, a: float, b: float, desc: str) -> Estado:
    try:
        _AS.update(par, a, b)
        q = _AS.Q()
        x = q if 0.0 <= q <= 1.0 else None
        e = Estado(p=_AS.p(), T=_AS.T(), h=_AS.hmass(), s=_AS.smass(),
                   v=1.0 / _AS.rhomass(), x=x)
    except ValueError as err:
        raise PropiedadError(f"CoolProp no pudo resolver el estado {desc}: {err}") from err
    r = RANGO[BACKEND]
    if not (r["T"][0] <= e.T <= r["T"][1]) or e.p > r["p_max"]:
        raise PropiedadError(f"Estado {desc} fuera del rango de validez de {BACKEND}: "
                             f"T={e.T:.1f} K, p={e.p/1e6:.3g} MPa")
    return e


# --- Constructores de estado -------------------------------------------------
def desde_pT(p: float, T: float) -> Estado:
    """No usar en saturación: (p, T) no define el título. Usar desde_px."""
    return _estado(CP.PT_INPUTS, p, T, f"(p={p:.6g} Pa, T={T:.6g} K)")


def desde_ph(p: float, h: float) -> Estado:
    return _estado(CP.HmassP_INPUTS, h, p, f"(p={p:.6g} Pa, h={h:.6g} J/kg)")


def desde_ps(p: float, s: float) -> Estado:
    return _estado(CP.PSmass_INPUTS, p, s, f"(p={p:.6g} Pa, s={s:.6g} J/kgK)")


def desde_px(p: float, x: float) -> Estado:
    return _estado(CP.PQ_INPUTS, p, x, f"(p={p:.6g} Pa, x={x})")


def desde_Tx(T: float, x: float) -> Estado:
    return _estado(CP.QT_INPUTS, x, T, f"(T={T:.6g} K, x={x})")


def T_sat(p: float) -> float:
    return desde_px(p, 0.0).T


def p_sat(T: float) -> float:
    return desde_Tx(T, 0.0).p


# --- Procesos ----------------------------------------------------------------
def expansion(e1: Estado, p2: float, eta_s: float) -> tuple[Estado, float]:
    """Expansión adiabática con rendimiento isentrópico. Devuelve (estado 2, trabajo w>0 en J/kg)."""
    if not 0.0 < eta_s <= 1.0:
        raise PropiedadError(f"eta_s fuera de (0, 1]: {eta_s}")
    if p2 >= e1.p:
        raise PropiedadError("En una expansión p2 debe ser menor que p1")
    h2s = desde_ps(p2, e1.s).h
    h2 = e1.h - eta_s * (e1.h - h2s)
    return desde_ph(p2, h2), e1.h - h2


def bombeo(e1: Estado, p2: float, eta: float) -> tuple[Estado, float]:
    """Compresión de líquido con rendimiento isentrópico. Devuelve (estado 2, trabajo w>0 consumido)."""
    if not 0.0 < eta <= 1.0:
        raise PropiedadError(f"eta fuera de (0, 1]: {eta}")
    if p2 <= e1.p:
        raise PropiedadError("En un bombeo p2 debe ser mayor que p1")
    h2s = desde_ps(p2, e1.s).h
    h2 = e1.h + (h2s - e1.h) / eta
    return desde_ph(p2, h2), h2 - e1.h


def estrangulamiento(e1: Estado, p2: float) -> Estado:
    """Válvula: proceso isentálpico."""
    return desde_ph(p2, e1.h)


def mezcla_adiabatica(corrientes: list[tuple[float, Estado]], p: float) -> tuple[float, Estado]:
    """Mezcla adiabática a presión p. corrientes = [(caudal kg/s, estado), ...]."""
    m = sum(mi for mi, _ in corrientes)
    if m <= 0:
        raise PropiedadError("El caudal total de la mezcla debe ser positivo")
    h = sum(mi * ei.h for mi, ei in corrientes) / m
    return m, desde_ph(p, h)


# --- Unidades de presentación -------------------------------------------------
class unidades:
    @staticmethod
    def MPa(p): return p / 1e6
    @staticmethod
    def kPa(p): return p / 1e3
    @staticmethod
    def degC(T): return T - 273.15
    @staticmethod
    def kJkg(h): return h / 1e3
    @staticmethod
    def K(T_C): return T_C + 273.15
