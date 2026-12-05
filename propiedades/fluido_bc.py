"""Fluido de trabajo de la bomba de calor: ciclo de compresión simple y comparación (capacidad C6).

Para qué
--------
C6 pide elegir el fluido con criterios termodinámicos y de seguridad, consultando las propiedades
críticas en CoolProp, y verificar que el rango de validez del fluido cubre el ciclo. Este módulo
entrega las herramientas; la ELECCIÓN es del grupo (se registra en supuestos.toml [bomba_calor]).

Física del primer filtro: la temperatura crítica
------------------------------------------------
Para condensar (entregar calor latente a temperatura casi constante) el fluido debe estar bajo su
punto crítico. Cerca del crítico el calor latente tiende a cero y el COP se derrumba. Regla práctica:
T_crit ≥ T_cond + ~20 K. Con sumidero de 200 °C (Tabla 2) y condensación a ~205 °C, quedan fuera
todos los refrigerantes HFO/HFC de las bombas de calor industriales actuales (R1233zd(E) 166 °C,
R1336mzz(Z) 171 °C, R245fa 154 °C), que llegan a ~150-160 °C de sumidero. Quedan el agua y algunos
hidrocarburos o siloxanos de molécula grande (Arpagaus et al. 2018, Energy 152, 985-1010,
doi:10.1016/j.energy.2018.03.166).

Ciclo modelado (por kg de refrigerante)
---------------------------------------
1 salida del evaporador: vapor con recalentamiento SH sobre T_ev
2 descarga del compresor: compresión con η_s = 78 % (Tabla 2)
3 salida del condensador: líquido saturado a T_cond (sin subenfriamiento)
4 válvula de expansión: isentálpica
COP = (h2 - h3)/(h2 - h1). Capacidad volumétrica VHC = ρ1·(h2 - h3): calor entregado por m³
aspirado, que fija el tamaño del compresor.

Fluidos "secos" (molécula grande: hexano, tolueno, MM): su curva de vapor saturado se inclina hacia
la derecha, y una compresión desde vapor saturado puede terminar DENTRO de la campana (gotas en el
compresor). Por eso el recalentamiento de aspiración se sube automáticamente hasta que la descarga
quede sobrecalentada. Los primeros SH_MIN kelvin los da el evaporador; el resto NO puede venir de la
fuente (que está a T_ev) y lo da un intercambiador interno (IHX) que subenfría el líquido que sale
del condensador. El IHX es interno al ciclo: no cambia la fórmula del COP de calefacción, pero exige
que el vapor no salga más caliente que el líquido que lo calienta (T1 ≤ T_cond - DT_IHX).

Convenciones: SI estricto. Ninguna función devuelve NaN.
"""
from __future__ import annotations

from dataclasses import dataclass

import CoolProp.CoolProp as CP

from parametros import supuesto
from propiedades.agua import PropiedadError

# Criterios del ciclo, declarados en parametros/supuestos.toml [bomba_calor_C6] (ningún número mágico).
SH_MIN = supuesto("bomba_calor_C6", "SH_min_K")                    # recalentamiento mínimo de aspiración
MARGEN_DESCARGA = supuesto("bomba_calor_C6", "margen_descarga_K")  # sobrecalentamiento mínimo en la descarga
MARGEN_CRITICO = supuesto("bomba_calor_C6", "margen_critico_K")    # T_crit - T_cond mínimo
DT_IHX = supuesto("bomba_calor_C6", "dT_IHX_K")                    # acercamiento mínimo del IHX

# Clasificación de seguridad ASHRAE 34 cuando CoolProp no la trae (texto de la norma; VERIFICAR):
# los hidrocarburos son A3 (baja toxicidad, alta inflamabilidad). Tolueno, ciclohexano y MM no son
# refrigerantes numerados por ASHRAE 34: se informan como "inflamable, sin clase ASHRAE".
SEGURIDAD_DECLARADA = {"CycloPentane": "A3 (HC, inflamable)", "n-Hexane": "inflamable, sin clase ASHRAE",
                       "Toluene": "inflamable y tóxico (VLA bajo), sin clase ASHRAE",
                       "MM": "inflamable, sin clase ASHRAE", "Cyclohexane": "inflamable, sin clase ASHRAE"}


def disponible(fluido: str) -> bool:
    """True si la versión instalada de CoolProp trae la ecuación de estado del fluido.

    Por qué existe: la lista de fluidos cambia entre versiones. R1336mzz(Z) llegó recién en
    CoolProp 8.0, y en Windows con Python 3.13 o superior pip instala la 7.2 (la 8.x no publica
    instaladores para esas versiones). Sin esta verificación, CoolProp lanza un ValueError crudo.
    """
    try:
        _constante("Tcrit", fluido)
    except ValueError:
        return False
    return True


def _constante(nombre: str, fluido: str) -> float:
    """Constante del fluido (Tcrit, pcrit, Tmin, Tmax) con error explícito si no existe.

    Convención del repo: ningún error crudo de CoolProp sale de propiedades/; se lanza
    PropiedadError con contexto (fluido, versión de CoolProp) para que el mensaje se entienda.
    """
    try:
        return CP.PropsSI(nombre, fluido)
    except ValueError as err:
        import CoolProp
        raise PropiedadError(f"{fluido}: no disponible en CoolProp {CoolProp.__version__} "
                             f"(no se pudo leer {nombre}). Actualice CoolProp o use Python 3.12: {err}") from err


def _p(salida, a, va, b, vb, fluido):
    try:
        x = CP.PropsSI(salida, a, va, b, vb, fluido)
    except ValueError as err:
        raise PropiedadError(f"CoolProp ({fluido}) no resolvió {salida} con {a}={va}, {b}={vb}: {err}") from err
    if x != x:  # NaN
        raise PropiedadError(f"CoolProp ({fluido}) devolvió NaN para {salida}")
    return x


@dataclass(frozen=True)
class CicloBC:
    fluido: str
    T_ev: float          # K
    T_cond: float        # K
    SH: float            # K, recalentamiento total de aspiración
    SH_IHX: float        # K, parte que da el intercambiador interno
    p_ev: float          # Pa
    p_cond: float        # Pa
    razon_p: float
    T_desc: float        # K, descarga del compresor
    COP: float
    COP_carnot: float
    VHC: float           # J/m³ de aspiración
    q_cond: float        # J/kg
    w: float             # J/kg
    T_crit: float        # K
    p_crit: float        # Pa
    T_max_validez: float  # K, límite de la ecuación de estado en CoolProp
    seguridad: str


def ciclo_simple(fluido: str, T_ev: float, T_cond: float, eta_s: float) -> CicloBC:
    T_crit = _constante("Tcrit", fluido)
    if T_cond > T_crit - MARGEN_CRITICO:
        raise PropiedadError(f"{fluido}: T_crit = {T_crit - 273.15:.1f} °C no deja condensar a "
                             f"{T_cond - 273.15:.1f} °C con margen de {MARGEN_CRITICO} K")
    T_min = _constante("Tmin", fluido)
    if T_ev < T_min:
        raise PropiedadError(f"{fluido}: T_ev bajo el mínimo de la ecuación de estado")
    p_ev = _p("P", "T", T_ev, "Q", 1, fluido)
    p_c = _p("P", "T", T_cond, "Q", 1, fluido)
    h3 = _p("H", "T", T_cond, "Q", 0, fluido)
    SH = SH_MIN
    for _ in range(200):
        T1 = T_ev + SH
        h1 = _p("H", "T", T1, "P", p_ev, fluido)
        s1 = _p("S", "T", T1, "P", p_ev, fluido)
        h2 = h1 + (_p("H", "P", p_c, "S", s1, fluido) - h1) / eta_s
        T2 = _p("T", "P", p_c, "H", h2, fluido)
        if T2 >= T_cond + MARGEN_DESCARGA:
            break
        SH += 1.0
    else:
        raise PropiedadError(f"{fluido}: no se logra descarga sobrecalentada")
    if SH > SH_MIN and T1 > T_cond - DT_IHX:
        raise PropiedadError(f"{fluido}: el IHX tendría que calentar el vapor a {T1 - 273.15:.0f} °C, sobre el líquido")
    if SH > SH_MIN:
        dh_ihx = h1 - _p("H", "T", T_ev + SH_MIN, "P", p_ev, fluido)
        if h3 - dh_ihx < _p("H", "T", T_ev, "Q", 0, fluido):
            raise PropiedadError(f"{fluido}: el líquido no alcanza a entregar el recalentamiento del IHX")
    T_max = _constante("Tmax", fluido)
    if T2 > T_max:
        raise PropiedadError(f"{fluido}: la descarga ({T2 - 273.15:.0f} °C) supera el rango de validez de CoolProp ({T_max - 273.15:.0f} °C)")
    rho1 = _p("D", "T", T1, "P", p_ev, fluido)
    try:
        seg = CP.get_fluid_param_string(fluido, "ASHRAE34")
    except ValueError:
        seg = "UNKNOWN"
    if seg in ("UNKNOWN", "?"):
        seg = SEGURIDAD_DECLARADA.get(fluido, "sin dato")
    return CicloBC(fluido, T_ev, T_cond, SH, SH - SH_MIN, p_ev, p_c, p_c / p_ev, T2, (h2 - h3) / (h2 - h1),
                   T_cond / (T_cond - T_ev), rho1 * (h2 - h3), h2 - h3, h2 - h1, T_crit,
                   _constante("pcrit", fluido), T_max, seg)
