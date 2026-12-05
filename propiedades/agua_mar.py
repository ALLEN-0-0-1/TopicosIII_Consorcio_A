"""Propiedades del agua de mar (capacidad C3 del enunciado) sobre CoolProp INCOMP::MITSW.

Qué hace este módulo
--------------------
Entrega las propiedades termofísicas del agua de mar que usan el condensador (T1.3, T1.5),
la verificación del límite ambiental de ΔT ≤ 8 K (T2.6, T4.4b) y el análisis exergético,
cuyo estado muerto es el propio mar (T1.1f, T2.4).

Por qué agua de mar y no agua dulce
-----------------------------------
El enunciado (Sección 5, C3) no acepta agua dulce como aproximación. A 13,5 °C el cp del
agua de mar (~3997 J/kg·K a 34,5 g/kg) es ~4,6 % menor que el del agua dulce (~4190 J/kg·K).
Con el mismo caudal y el mismo calor rechazado, usar agua dulce subestima el ΔT de la
descarga en ~4,6 %: el modelo diría 8,0 K cuando el real es ~8,4 K, y el límite ambiental
se violaría sin que el modelo lo detecte.

Modelo usado: MITSW
-------------------
"MIT Seawater": ajuste polinómico que CoolProp hace de las correlaciones recomendadas por
Sharqawy, Lienhard y Zubair (2010), "Thermophysical properties of seawater: a review of
existing correlations and data", Desalination and Water Treatment 16, 354-380.
- Rango: 0-120 °C y salinidad 0-0,12 kg/kg (fracción másica de sal).
- Es un fluido "incompresible": las propiedades dependen de T y S, casi nada de p.
- Referencia ARBITRARIA de h y s: h = 0 y s = 0 a 20 °C y 1 atm. Por eso h es negativa bajo
  20 °C. Solo las DIFERENCIAS de h y s tienen significado físico.

Convenciones (las mismas de agua.py)
------------------------------------
- Dentro del módulo todo está en SI: Pa, K, J/kg, J/(kg·K), kg/m³, Pa·s, W/(m·K).
- La salinidad S se maneja como FRACCIÓN MÁSICA (kg de sal / kg de solución): 34,5 g/kg -> 0.0345.
- Ninguna función devuelve NaN: los errores se lanzan como PropiedadError con contexto.
"""
from __future__ import annotations

from dataclasses import dataclass

import CoolProp.CoolProp as CP

from parametros import supuesto
from propiedades.agua import PropiedadError

# ---------------------------------------------------------------------------
# Constantes del modelo
# ---------------------------------------------------------------------------
P_ATM = 101_325.0                  # Pa. Presión de referencia del modelo incompresible.
T_MIN, T_MAX = 273.15, 393.15      # K. Rango de validez de MITSW (0-120 °C).
S_MIN, S_MAX = 0.0, 0.12           # kg/kg. Rango de salinidad de MITSW.

# Factor de conversión de salinidad práctica (PSU, la que reportan los estudios
# oceanográficos) a salinidad absoluta de referencia (g/kg), según TEOS-10:
#   S_A ≈ (35,16504 / 35) · S_P
FACTOR_PSU_A_ABSOLUTA = 35.16504 / 35.0

# Se guarda un objeto AbstractState de CoolProp por cada salinidad usada.
# Reutilizarlo es varias veces más rápido que llamar a PropsSI cada vez (requisito C8).
_ESTADOS_COOLPROP: dict[float, CP.AbstractState] = {}


# ---------------------------------------------------------------------------
# Salinidad
# ---------------------------------------------------------------------------
def psu_a_fraccion_masica(S_psu: float) -> float:
    """Convierte salinidad práctica (PSU) a fracción másica (kg/kg) para MITSW.

    Ejemplo: 34 PSU -> 34,16 g/kg -> 0.03416 kg/kg.
    La diferencia es de ~0,5 % en salinidad: pequeña en cp, pero se declara para que
    el supuesto sea trazable en la auditoría.
    """
    return S_psu * FACTOR_PSU_A_ABSOLUTA / 1000.0


def salinidad_declarada() -> float:
    """Salinidad del proyecto en kg/kg, leída de parametros/supuestos.toml.

    El valor se declara en g/kg en [agua_mar] salinidad_g_kg. Mientras siga como "nan",
    esta función lanza SupuestoPendiente: así nadie usa una salinidad no documentada.
    """
    return supuesto("agua_mar", "salinidad_g_kg") / 1000.0


def _validar_salinidad(S: float) -> None:
    if not S_MIN <= S <= S_MAX:
        raise PropiedadError(
            f"Salinidad S={S:.4g} kg/kg fuera del rango de MITSW [{S_MIN}, {S_MAX}]. "
            "¿Se pasó en g/kg en vez de kg/kg? (34,5 g/kg -> 0.0345)"
        )


def _coolprop(S: float) -> CP.AbstractState:
    """Devuelve (y guarda) el objeto de CoolProp para una salinidad dada."""
    _validar_salinidad(S)
    if S not in _ESTADOS_COOLPROP:
        estado_cp = CP.AbstractState("INCOMP", "MITSW")
        estado_cp.set_mass_fractions([S])
        _ESTADOS_COOLPROP[S] = estado_cp
    return _ESTADOS_COOLPROP[S]


# ---------------------------------------------------------------------------
# Estado termodinámico
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class EstadoMar:
    """Estado del agua de mar. Inmutable: un estado calculado no se modifica por error."""
    T: float     # K      temperatura
    p: float     # Pa     presión
    S: float     # kg/kg  salinidad (fracción másica)
    h: float     # J/kg   entalpía (referencia arbitraria: 0 a 20 °C)
    s: float     # J/(kg·K) entropía (referencia arbitraria: 0 a 20 °C)
    cp: float    # J/(kg·K) calor específico
    rho: float   # kg/m³  densidad
    mu: float    # Pa·s   viscosidad dinámica  -> número de Reynolds en los tubos
    k: float     # W/(m·K) conductividad térmica -> Nusselt y coeficiente convectivo

    @property
    def Pr(self) -> float:
        """Número de Prandtl, para correlaciones de convección (p. ej. Dittus-Boelter)."""
        return self.cp * self.mu / self.k


def _leer(estado_cp: CP.AbstractState, S: float) -> EstadoMar:
    """Empaqueta en un EstadoMar las propiedades del estado actual de CoolProp."""
    return EstadoMar(
        T=estado_cp.T(), p=estado_cp.p(), S=S,
        h=estado_cp.hmass(), s=estado_cp.smass(),
        cp=estado_cp.cpmass(), rho=estado_cp.rhomass(),
        mu=estado_cp.viscosity(), k=estado_cp.conductivity(),
    )


def estado(T: float, p: float = P_ATM, S: float | None = None) -> EstadoMar:
    """Estado del agua de mar a temperatura T [K] y presión p [Pa].

    Si no se entrega S, se usa la salinidad declarada en supuestos.toml.
    """
    S = salinidad_declarada() if S is None else S
    if not T_MIN <= T <= T_MAX:
        raise PropiedadError(f"T={T:.2f} K fuera del rango de MITSW [{T_MIN}, {T_MAX}] K")
    estado_cp = _coolprop(S)
    try:
        estado_cp.update(CP.PT_INPUTS, p, T)
    except ValueError as err:
        raise PropiedadError(f"MITSW no resolvió T={T:.2f} K, p={p:.0f} Pa, S={S}: {err}") from err
    return _leer(estado_cp, S)


def estado_desde_h(h: float, p: float = P_ATM, S: float | None = None) -> EstadoMar:
    """Estado a partir de la entalpía. Se usa para saber a qué temperatura sale el agua
    después de recibir un calor conocido (balance del condensador)."""
    S = salinidad_declarada() if S is None else S
    estado_cp = _coolprop(S)
    try:
        estado_cp.update(CP.HmassP_INPUTS, h, p)
    except ValueError as err:
        raise PropiedadError(f"MITSW no resolvió h={h:.1f} J/kg, p={p:.0f} Pa, S={S}: {err}") from err
    e = _leer(estado_cp, S)
    if not T_MIN <= e.T <= T_MAX:
        raise PropiedadError(f"La entalpía h={h:.1f} J/kg lleva a T={e.T:.2f} K, fuera del rango de MITSW")
    return e


# ---------------------------------------------------------------------------
# Balances de energía del lado agua de mar
# ---------------------------------------------------------------------------
# Las tres funciones siguientes son las preguntas que el condensador le hace al agua de mar.
# Todas trabajan con DIFERENCIAS de entalpía (no con cp·ΔT), porque así no dependen de la
# referencia arbitraria de h y no suponen cp constante.

def cp_medio(T1: float, T2: float, S: float | None = None, p: float = P_ATM) -> float:
    """cp medio entre T1 y T2: (h2 - h1) / (T2 - T1)  [J/(kg·K)]."""
    if T1 == T2:
        return estado(T1, p, S).cp
    return (estado(T2, p, S).h - estado(T1, p, S).h) / (T2 - T1)


def caudal_para_dT(Q: float, T_entrada: float, dT: float,
                   S: float | None = None, p: float = P_ATM) -> float:
    """Caudal másico [kg/s] necesario para absorber Q [W] con un salto de temperatura dT [K].

    Uso típico: ¿cuánta agua de mar necesito para rechazar el calor del condensador
    sin superar el límite ambiental de 8 K?
    """
    if Q <= 0 or dT <= 0:
        raise PropiedadError("Q y dT deben ser positivos")
    dh = estado(T_entrada + dT, p, S).h - estado(T_entrada, p, S).h
    return Q / dh


def T_salida(Q: float, m: float, T_entrada: float,
             S: float | None = None, p: float = P_ATM) -> float:
    """Temperatura de descarga [K] cuando un caudal m [kg/s] absorbe un calor Q [W].

    Uso típico: verificar el ΔT de la descarga al mar en cada hora del año simulado.
    """
    if m <= 0:
        raise PropiedadError("El caudal debe ser positivo")
    e_entrada = estado(T_entrada, p, S)
    return estado_desde_h(e_entrada.h + Q / m, p, e_entrada.S).T
