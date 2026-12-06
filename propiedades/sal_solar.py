"""Propiedades de la sal solar, 60 % NaNO3 / 40 % KNO3 en masa (capacidad C5 del enunciado).

Origen: módulo "sal_solarV1" y comparación "comparacion_fuentesV2" escritos por el grupo
(05/12/2026), adaptados a las convenciones del repositorio: temperatura en K, PropiedadError, rango
leído de supuestos.toml, y se agregan Δh y Δs, que hacen falta para los balances de energía del
almacenamiento y para la exergía (C7).

Por qué correlaciones propias
-----------------------------
La sal solar no está en CoolProp (C5). Se usan las correlaciones de Zavoico (2001), Sandia, que son
el estándar de diseño de centrales de torre (las usan NREL SAM y SolarTherm). Con T en °C:
    ρ  = 2090 - 0,636·T                                  kg/m³
    cp = 1443 + 0,172·T                                  J/(kg·K)
    μ  = (22,714 - 0,120·T + 2,281e-4·T² - 1,474e-7·T³)·1e-3   Pa·s
    k  = 0,443 + 1,9e-4·T                                W/(m·K)
Rango declarado por la fuente: 300-600 °C (573-873 K; Serrano-López et al. 2013, doi:10.1016/j.cep.2013.07.008).
El modelo se usa SOLO en ese rango (decisión de Alejandro, 06/12/2026: no se extrapola). Ojo: el rango
de uso del proyecto es 290-565 °C (Tabla 2), así que la banda 290-300 °C del tanque frío queda sin
modelo adoptado y una llamada ahí lanza PropiedadError. Decisión de Alejandro (06/12/2026): el tanque
frío opera a 300 °C (supuestos.toml [sal_solar] T_tanque_frio_C), así que la banda no se usa.

Fuentes de contraste (Frantz et al. 2023, Bauer et al. 2013, Janz 1988): propiedades/sal_solar_fuentes.py,
cada una con su propio rango de validez.

Lo que más importa para el proyecto es cp: la energía almacenada es m·∫cp dT. Entre fuentes, cp
difiere 1-3 % (ver pruebas), lo que se traslada directo al inventario de sal del Hito 2.

Entalpía y entropía (líquido incompresible, solo dependen de T)
--------------------------------------------------------------
Con cp = a + b·(T - 273,15) y T en K:
    Δh = ∫cp dT   = a·(T2 - T1) + (b/2)·[(T2 - 273,15)² - (T1 - 273,15)²]
    Δs = ∫cp/T dT = (a - 273,15·b)·ln(T2/T1) + b·(T2 - T1)
El término v·Δp de la entalpía se desprecia (bombeo de un líquido denso: < 0,1 % de Δh). Solo hay
DIFERENCIAS: la sal se congela a 238 °C, así que no existe un estado de referencia líquido al estado
muerto del mar. Para la exergía (C7) se usa Δex = Δh - T0·Δs entre dos estados líquidos.

Convenciones: SI estricto (K, kg/m³, J/kg, Pa·s). Ninguna función devuelve NaN ni extrapola fuera
del rango declarado.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from parametros import dato, supuesto
from propiedades.agua import PropiedadError

K0 = 273.15  # K: las correlaciones de la fuente usan °C

# Coeficientes de Zavoico (2001), T en °C. Son datos de la fuente, no supuestos.
RHO_A, RHO_B = 2090.0, -0.636
CP_A, CP_B = 1443.0, 0.172
MU = (22.714, -0.120, 2.281e-4, -1.474e-7)  # mPa·s
K_A, K_B = 0.443, 1.9e-4
MPA_S_A_PA_S = 1e-3


def rango() -> tuple[float, float]:
    """Rango de validez en K (supuestos.toml [sal_solar]); nunca bajo la congelación."""
    lo = supuesto("sal_solar", "T_min_validez_C") + K0
    hi = supuesto("sal_solar", "T_max_validez_C") + K0
    T_cong = dato("consorcio_a", "sal_solar", "T_congelacion_C") + K0
    if lo <= T_cong:
        raise PropiedadError("El rango declarado de la sal llega a la congelación: revisar supuestos.toml")
    return lo, hi


def _validar(T: float) -> float:
    lo, hi = rango()
    if not math.isfinite(T) or not lo <= T <= hi:
        raise PropiedadError(f"Sal solar: T = {T:.2f} K ({T - K0:.1f} °C) fuera del rango "
                             f"{lo - K0:.0f}-{hi - K0:.0f} °C de las correlaciones")
    return T - K0


def densidad(T: float) -> float:
    return RHO_A + RHO_B * _validar(T)


def cp(T: float) -> float:
    return CP_A + CP_B * _validar(T)


def viscosidad(T: float) -> float:
    t = _validar(T)
    return (MU[0] + MU[1] * t + MU[2] * t**2 + MU[3] * t**3) * MPA_S_A_PA_S


def conductividad(T: float) -> float:
    return K_A + K_B * _validar(T)


def delta_h(T1: float, T2: float) -> float:
    """h(T2) - h(T1) en J/kg (integral exacta de cp)."""
    t1, t2 = _validar(T1), _validar(T2)
    return CP_A * (t2 - t1) + 0.5 * CP_B * (t2**2 - t1**2)


def delta_s(T1: float, T2: float) -> float:
    """s(T2) - s(T1) en J/(kg·K) (integral exacta de cp/T, T en K)."""
    _validar(T1), _validar(T2)
    return (CP_A - K0 * CP_B) * math.log(T2 / T1) + CP_B * (T2 - T1)


def delta_ex(T1: float, T2: float, T0: float) -> float:
    """Cambio de exergía física ex(T2) - ex(T1) = Δh - T0·Δs, con T0 el estado muerto [K]."""
    return delta_h(T1, T2) - T0 * delta_s(T1, T2)


@dataclass(frozen=True)
class EstadoSal:
    T: float     # K
    rho: float   # kg/m³
    cp: float    # J/(kg·K)
    mu: float    # Pa·s
    k: float     # W/(m·K)


def estado(T: float) -> EstadoSal:
    return EstadoSal(T, densidad(T), cp(T), viscosidad(T), conductividad(T))
