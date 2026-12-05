"""Exergía física y química con estado muerto parametrizable (capacidad C7 del enunciado).

Qué es la exergía (en una línea)
--------------------------------
El trabajo máximo que se puede obtener llevando un sistema al equilibrio con el ambiente. El
ambiente aquí es el de Coronel: el mar a 13,5 °C (que es donde la planta rechaza el calor), 1 atm,
y la atmósfera con su humedad y su CO2.

Dos partes
----------
- FÍSICA (termomecánica): por estar a otra T y p que el ambiente. Para un flujo:
      ex_f = (h - h0) - T0·(s - s0)          con h0, s0 del MISMO fluido a (T0, p0)
  El término T0·(s - s0) es la parte del calor que inevitablemente termina en el ambiente.
- QUÍMICA: por tener otra composición que el ambiente. Para un gas ideal i presente en la
  atmósfera de referencia con fracción molar x_i0:
      ex_ch,i = -R̄·T0·ln(x_i0)               (trabajo de llevarlo de puro a su presión parcial)
  y para una mezcla:  ex_ch = Σ x_i·ex_ch,i + R̄·T0·Σ x_i·ln(x_i)   (el segundo término es ≤ 0:
  mezclar destruye exergía).
  El agua líquida pura tiene exergía química porque el aire no está saturado:
      ex_ch,H2O(l) = -R_w·T0·ln(HR0)          (≈ 0,53 kJ/mol con HR 80 % y 13,5 °C)

Estado muerto parametrizable
----------------------------
Todas las funciones reciben un EstadoMuerto. Por defecto se lee de supuestos.toml [estado_muerto]
(T0, p0, HR0 y composición del aire seco y del CO2). Así la sensibilidad a T0 (mar en invierno o
verano) es un argumento, no un cambio de código.

Fuentes del método: Kotas (1995), The Exergy Method of Thermal Plant Analysis, cap. 2-3 y apéndice;
Bejan, Tsatsaronis y Moran (1996), Thermal Design and Optimization, cap. 3; Szargut, Morris y
Steward (1988), Exergy Analysis of Thermal, Chemical and Metallurgical Processes. Exergía química
del aire húmedo: Wepfer, Gaggioli y Obert (1979), ASHRAE Transactions 85(1), 469-479.

Convenciones: SI estricto (J/kg, J/mol, K, Pa). Ninguna función devuelve NaN.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace


from parametros import supuesto
from propiedades import agua, agua_mar, aire_humedo, sal_solar
from propiedades.agua import Estado, PropiedadError

R_UNIV = 8.314462618          # J/(mol·K), CODATA 2018 (exacto en el SI 2019)
M_H2O = 0.018015268           # kg/mol (IAPWS)
M_AIRE_SECO = 0.028965        # kg/mol (Lemmon et al. 2000, aire seco estándar)
RAZON_M = M_AIRE_SECO / M_H2O  # 1,6078: convierte W [kg/kg] en moles de agua por mol de aire seco
K0 = 273.15

# Exergías químicas estándar de especies que NO están en la atmósfera (kJ/mol, T0 = 298,15 K,
# p0 = 1 atm), modelo de Szargut (Morris y Szargut 1986, tabuladas en Kotas 1995, apéndice C).
# Se usan sin corrección por T0: la corrección es < 1 % entre 285 y 300 K (Kotas, sec. 2.10).
EX_CH_ESTANDAR_KJ_MOL = {"CH4": 831.65, "CO": 275.10, "H2": 236.10, "C": 410.26, "S": 609.6}


@dataclass(frozen=True)
class EstadoMuerto:
    T0: float          # K
    p0: float          # Pa
    HR0: float         # humedad relativa del aire ambiente
    x_seco: dict       # fracciones molares del aire SECO (N2, O2, Ar, CO2), suman 1

    @classmethod
    def desde_parametros(cls) -> "EstadoMuerto":
        x_co2 = supuesto("estado_muerto", "x_CO2")
        x_o2 = supuesto("estado_muerto", "x_O2_seco")
        x_ar = supuesto("estado_muerto", "x_Ar_seco")
        return cls(T0=supuesto("estado_muerto", "T_C") + K0,
                   p0=supuesto("estado_muerto", "p_kPa") * 1e3,
                   HR0=supuesto("estado_muerto", "HR"),
                   x_seco={"N2": 1.0 - x_o2 - x_ar - x_co2, "O2": x_o2, "Ar": x_ar, "CO2": x_co2})

    def con(self, **cambios) -> "EstadoMuerto":
        return replace(self, **cambios)

    @property
    def x_H2O(self) -> float:
        """Fracción molar de vapor en la atmósfera de referencia: HR0·p_sat(T0)/p0."""
        return self.HR0 * agua.p_sat(self.T0) / self.p0

    @property
    def atmosfera(self) -> dict:
        """Composición molar del aire HÚMEDO de referencia (la que fija la exergía química)."""
        xw = self.x_H2O
        x = {k: v * (1.0 - xw) for k, v in self.x_seco.items()}
        x["H2O"] = xw
        return x

    @property
    def W0(self) -> float:
        """Razón de humedad del ambiente, kg/kg_as."""
        return aire_humedo.estado_pTR(self.p0, self.T0, self.HR0).W


def _em(em: EstadoMuerto | None) -> EstadoMuerto:
    return em or EstadoMuerto.desde_parametros()


# ---------------------------------------------------------------------------
# Exergía física
# ---------------------------------------------------------------------------
def fisica_agua(e: Estado, em: EstadoMuerto | None = None) -> float:
    """Exergía física específica de agua o vapor (J/kg). Referencia: agua líquida a (T0, p0)."""
    em = _em(em)
    e0 = agua.desde_pT(em.p0, em.T0)
    return (e.h - e0.h) - em.T0 * (e.s - e0.s)


def fisica_agua_mar(T: float, p: float | None = None, S: float | None = None,
                    em: EstadoMuerto | None = None) -> float:
    """Exergía física del agua de mar (J/kg) a la MISMA salinidad (MITSW).

    La descarga del condensador vuelve al mar con su salinidad: solo importa la parte térmica.
    Como la referencia de h y s de MITSW es arbitraria, solo se usan diferencias (está bien así).
    """
    em = _em(em)
    p = em.p0 if p is None else p
    e = agua_mar.estado(T, p, S)
    e0 = agua_mar.estado(em.T0, em.p0, e.S)
    return (e.h - e0.h) - em.T0 * (e.s - e0.s)


def fisica_aire_humedo(ea: aire_humedo.EstadoAire, em: EstadoMuerto | None = None) -> float:
    """Exergía física del aire húmedo (J/kg_as) a W constante (Wepfer et al. 1979).

    Se lleva el aire a (T0, p0) SIN cambiar su humedad. Si a T0 ese aire estaría sobresaturado,
    el estado de referencia no existe como gas y se lanza PropiedadError (habría que separar el
    condensado: caso no usado en este proyecto).
    """
    em = _em(em)
    e0 = aire_humedo.estado_pTW(em.p0, em.T0, ea.W)
    return (ea.h - e0.h) - em.T0 * (ea.s - e0.s)


def fisica_sal(T1: float, T2: float, em: EstadoMuerto | None = None) -> float:
    """Cambio de exergía física de la sal solar entre dos estados líquidos (J/kg).

    No existe exergía 'absoluta' de la sal líquida respecto del ambiente: a T0 está sólida.
    """
    return sal_solar.delta_ex(T1, T2, _em(em).T0)


def factor_carnot(T: float, em: EstadoMuerto | None = None) -> float:
    """1 - T0/T: fracción de un calor a temperatura T que es exergía."""
    if T <= 0:
        raise PropiedadError(f"Temperatura no positiva: {T}")
    return 1.0 - _em(em).T0 / T


def T_media_termodinamica(dh: float, ds: float) -> float:
    """T̄ = Δh/Δs: temperatura a la que un calor 'sin deslizamiento' tendría la misma exergía."""
    if ds == 0:
        raise PropiedadError("Δs = 0: la temperatura media no está definida")
    return dh / ds


# ---------------------------------------------------------------------------
# Exergía química
# ---------------------------------------------------------------------------
def quimica_especie(especie: str, em: EstadoMuerto | None = None) -> float:
    """Exergía química molar (J/mol) de una especie gaseosa pura a (T0, p0).

    Si la especie está en la atmósfera de referencia: -R̄·T0·ln(x_i0) (parametrizada).
    Si no: valor estándar de Szargut (EX_CH_ESTANDAR_KJ_MOL).
    """
    em = _em(em)
    atm = em.atmosfera
    if especie in atm:
        return -R_UNIV * em.T0 * math.log(atm[especie])
    if especie in EX_CH_ESTANDAR_KJ_MOL:
        return EX_CH_ESTANDAR_KJ_MOL[especie] * 1e3
    raise PropiedadError(f"No hay exergía química declarada para '{especie}'")


def quimica_mezcla_gases(x: dict, em: EstadoMuerto | None = None) -> float:
    """Exergía química molar (J/mol) de una mezcla de gases ideales de composición x."""
    em = _em(em)
    suma = sum(x.values())
    if abs(suma - 1.0) > 1e-9 or min(x.values()) < 0:
        raise PropiedadError(f"Las fracciones molares deben ser ≥ 0 y sumar 1 (suman {suma})")
    return (sum(xi * quimica_especie(i, em) for i, xi in x.items())
            + R_UNIV * em.T0 * sum(xi * math.log(xi) for xi in x.values() if xi > 0))


def quimica_agua_liquida(em: EstadoMuerto | None = None) -> float:
    """Exergía química del agua líquida pura (J/kg): -R_w·T0·ln(HR0). Nula si el aire está saturado."""
    em = _em(em)
    return -R_UNIV / M_H2O * em.T0 * math.log(em.HR0)


def quimica_aire_humedo(W: float, em: EstadoMuerto | None = None) -> float:
    """Exergía química del aire húmedo (J/kg_as) respecto del aire ambiente (Wepfer et al. 1979):

        ex_ch = R_a·T0·[ (1 + W̃)·ln((1 + W̃0)/(1 + W̃)) + W̃·ln(W̃/W̃0) ],   W̃ = 1,6078·W

    Es la exergía de "secar" o "humedecer" el aire hasta la humedad ambiente; es nula si W = W0.
    """
    em = _em(em)
    if W < 0:
        raise PropiedadError("W no puede ser negativa")
    R_a = R_UNIV / M_AIRE_SECO
    Wt, Wt0 = RAZON_M * W, RAZON_M * em.W0
    termino = Wt * math.log(Wt / Wt0) if Wt > 0 else 0.0
    return R_a * em.T0 * ((1.0 + Wt) * math.log((1.0 + Wt0) / (1.0 + Wt)) + termino)


