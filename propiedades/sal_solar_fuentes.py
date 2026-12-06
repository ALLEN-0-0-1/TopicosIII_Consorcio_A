"""Fuentes de contraste de la sal solar 60/40 (validación de C5), cada una con su rango de validez.

Por qué existe este módulo
--------------------------
El modelo adoptado es Zavoico (2001), en propiedades/sal_solar.py. Para validarlo se compara con
correlaciones de otras fuentes. Antes esas correlaciones estaban copiadas en la prueba, en la figura
y en la tabla de validación, y se evaluaban todas en 290-565 °C aunque ninguna fuente las define ahí.
Aquí quedan escritas UNA vez, cada una con el rango de temperatura para el que su fuente la define
(leído de parametros/supuestos.toml [sal_solar_fuentes]). Fuera de ese rango se lanza PropiedadError:
no se amplía el rango de ningún modelo.

Fuentes (t en °C, T en K)
-------------------------
Frantz et al. (2023), Int. J. Heat Mass Transf. 201, 123563, doi:10.1016/j.ijheatmasstransfer.2022.123563.
  Tabla 2, revisión crítica del estado del arte hecha para deducir números de Nusselt (DLR):
    cp = 1529 J/(kg·K), constante (±3,3 %): promedio de Jung, Bradshaw, D'Aguanno, Rogers y Janz y
         Muñoz-Sánchez; las mediciones no muestran tendencia con T dentro de su incertidumbre.
    ρ  = 2118 - 0,7185·t kg/m³ (±0,4 %): es la correlación VAR de Bauer et al. (2018).
    k  = 0,54692 - 2,2849e-4·t W/(m·K) (±4,2 %): modelo teórico de Zhao et al. (2015) para mezclas
         binarias, alimentado con datos de las sales puras medidos solo entre 250 y 500 °C.
    μ  = 0,08703·exp(16990,8686/(R·T)) mPa·s: Janz (1988) interpolado entre 50 y 75 mol-% NaNO3.
  Rango: 300-550 °C (sus ensayos); k solo hasta 500 °C (la fuente dice que sobre 500 °C es extrapolada).
Bauer et al. (2013), Applied Energy 111, 1114-1119, doi:10.1016/j.apenergy.2013.04.072.
    ρ = 2106 - 0,66795·t ; cp = 1540,4 + 0,030924·t ; k = 0,3804 + 3,452e-4·t
  El resumen informa dispersión entre autores de ±1,5 % en ρ, ±7 % en cp y ±15 % en k.
  Verificado contra el PDF (Fig. 1): los coeficientes coinciden y las curvas promedio cubren
  250-500 °C (cp hasta ~520 °C). Aquí se usa 300-500 °C, el tramo común con Zavoico.
Janz (1988), J. Phys. Chem. Ref. Data 17, Suppl. 2, sistema XLV NaNO3-KNO3.
    ρ = 2,2905 - 6,7242e-4·T g/cm³ ; μ = 0,08720·exp(16980,40/(R·T)) mPa·s
  No son ecuaciones impresas en el libro sino ajustes a sus valores tabulados para la sal solar:
  ρ es la ec. (45.1) evaluada en 60 mol-% NaNO3 (reproduce la Tabla 45.2 a la tercera decimal);
  μ reproduce la Tabla 45.7 interpolada a ~64 mol-% NaNO3 dentro de 0,2-2,2 % entre 600 y 720 K.
  Janz solo tabula entre 625 y 720 K (densidad) y 570 y 720 K (viscosidad, 75 mol-%), así que se
  usa el tramo común 625-720 K (351,85-446,85 °C) para no extrapolar (supuestos.toml).

Convenciones: SI (T en K, resultado en kg/m³, J/(kg·K), Pa·s, W/(m·K)); nunca NaN.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

from parametros import supuesto
from propiedades.agua import PropiedadError

K0 = 273.15
_MPA_S = 1e-3  # mPa·s -> Pa·s
PROPIEDADES = ("rho", "cp", "mu", "k")


def _R() -> float:
    return supuesto("sal_solar_fuentes", "frantz_R_J_molK")


@dataclass(frozen=True)
class Correlacion:
    """Una propiedad de una fuente: función de T [K] en SI y rango de validez [K]."""
    fuente: str
    propiedad: str
    f: Callable[[float], float]
    T_min: float
    T_max: float

    def __call__(self, T: float) -> float:
        if not math.isfinite(T) or not self.T_min <= T <= self.T_max:
            raise PropiedadError(
                f"{self.fuente}, {self.propiedad}: T = {T - K0:.1f} °C fuera de su rango de validez "
                f"{self.T_min - K0:.0f}-{self.T_max - K0:.0f} °C (no se extrapola)")
        return self.f(T)


def _rango(clave_min: str, clave_max: str) -> tuple[float, float]:
    return (supuesto("sal_solar_fuentes", clave_min) + K0, supuesto("sal_solar_fuentes", clave_max) + K0)


def fuentes() -> dict[str, dict[str, Correlacion]]:
    """{nombre de la fuente: {propiedad: Correlacion}}. Solo aparecen las propiedades que da cada fuente."""
    fr = _rango("frantz_T_min_C", "frantz_T_max_C")
    fr_k = _rango("frantz_T_min_C", "frantz_k_T_max_C")
    ba = _rango("bauer2013_T_min_C", "bauer2013_T_max_C")
    ja = _rango("janz1988_T_min_C", "janz1988_T_max_C")
    R = _R()
    F, B, J = "Frantz et al. (2023)", "Bauer et al. (2013)", "Janz (1988)"
    return {
        F: {
            "rho": Correlacion(F, "rho", lambda T: 2118.0 - 0.7185 * (T - K0), *fr),
            "cp": Correlacion(F, "cp", lambda T: 1529.0, *fr),
            "mu": Correlacion(F, "mu", lambda T: 0.08703 * math.exp(16990.8686 / (R * T)) * _MPA_S, *fr),
            "k": Correlacion(F, "k", lambda T: 0.54692 - 2.2849e-4 * (T - K0), *fr_k),
        },
        B: {
            "rho": Correlacion(B, "rho", lambda T: 2106.0 - 0.66795 * (T - K0), *ba),
            "cp": Correlacion(B, "cp", lambda T: 1540.4 + 0.030924 * (T - K0), *ba),
            "k": Correlacion(B, "k", lambda T: 0.3804 + 3.452e-4 * (T - K0), *ba),
        },
        J: {
            "rho": Correlacion(J, "rho", lambda T: 1000.0 * (2.2905 - 6.7242e-4 * T), *ja),
            "mu": Correlacion(J, "mu", lambda T: 0.08720 * math.exp(16980.40 / (R * T)) * _MPA_S, *ja),
        },
    }


# Incertidumbre (o dispersión) que declara cada fuente, en %. Sirve para juzgar si una desviación
# respecto de Zavoico es "real" o cabe dentro de lo que la propia fuente reconoce no saber.
INCERTIDUMBRE_PCT = {
    ("Frantz et al. (2023)", "rho"): 0.4, ("Frantz et al. (2023)", "cp"): 3.3,
    ("Frantz et al. (2023)", "k"): 4.2,
    ("Bauer et al. (2013)", "rho"): 1.5, ("Bauer et al. (2013)", "cp"): 7.0,
    ("Bauer et al. (2013)", "k"): 15.0,
}


def interseccion(c: Correlacion, T_min: float, T_max: float) -> tuple[float, float] | None:
    """Tramo común [K] entre el rango de la correlación y [T_min, T_max]; None si no se tocan.

    La comparación con el modelo adoptado solo tiene sentido donde AMBOS están definidos y dentro
    del rango de uso del proyecto: ahí se calcula la desviación, sin extrapolar ninguno de los dos.
    """
    lo, hi = max(c.T_min, T_min), min(c.T_max, T_max)
    return (lo, hi) if lo < hi else None
