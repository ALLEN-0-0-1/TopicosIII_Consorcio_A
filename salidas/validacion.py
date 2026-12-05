"""Tabla de validación del módulo de propiedades (Hito 1, tarea 1.1 y "Validación obligatoria").

Por qué existe: las pruebas de tests/ dicen si cada contraste pasa o no, pero el informe necesita
los NÚMEROS: valor del modelo, valor de la referencia, desviación, tolerancia y fuente. Este módulo
calcula cada punto de contraste una vez y lo devuelve como fila de tabla. Las mismas filas se
verifican en tests/test_tabla_validacion.py: o cumplen la tolerancia declarada (0,5 %) o traen una
explicación escrita. Así ninguna desviación queda escondida (exigencia del enunciado).

Fuentes (independientes del código que se valida):
- IF97: Wagner et al. (2000), J. Eng. Gas Turbines Power 122(1) 150-182, doi:10.1115/1.483186.
  Valores de verificación impresos en la propia formulación (Tablas 5, 15 y 35).
- IAPWS-95: Wagner y Pruß (2002), J. Phys. Chem. Ref. Data 31(2) 387-535, doi:10.1063/1.1461829.
- EOS-80: Millero y Poisson (1981), Deep-Sea Res. 28A 625-629, doi:10.1016/0198-0149(81)90122-9.
- ASHRAE Handbook - Fundamentals (2017), cap. 1, Tabla 2 y ecs. 22 y 32.
- Hyland y Wexler (1983), ASHRAE Trans. 89(2A) 500-519.
- Bauer et al. (2013), Applied Energy 111, 1114-1119, doi:10.1016/j.apenergy.2013.04.072.
- Janz (1988), J. Phys. Chem. Ref. Data 17, Suppl. 2.
- Gedanitz, Dávila y Lemmon (2015), J. Chem. Eng. Data 60(5) 1331-1337, doi:10.1021/je5010164.
- Lemmon y Span (2006), J. Chem. Eng. Data 51(3) 785-850, doi:10.1021/je050186n.
- Zhou et al. (2014), J. Phys. Chem. Ref. Data 43, 043105, doi:10.1063/1.4900538.
- Kotas (1995), The Exergy Method of Thermal Plant Analysis, ec. 2.27.
- Enunciado del proyecto, Sección 5: valores de orden de magnitud h(16,7 MPa, 538 °C) ≈ 3398 kJ/kg
  y T_sat(4 kPa) ≈ 29,0 °C.

VERIFICAR A MANO: los valores impresos de IF97, IAPWS-95, EOS-80 y ASHRAE contra los documentos.
"""
from __future__ import annotations

import math

import numpy as np

from parametros import dato
from propiedades import agua
from propiedades import agua_mar as M
from propiedades import aire_humedo as A
from propiedades import exergia as X
from propiedades import fluido_bc as B
from propiedades import sal_solar as S
from salidas.tablas import Columna

K0 = 273.15
P0 = 101325.0
TOL = 0.005  # tolerancia declarada del proyecto (0,5 %)
R_GAS = 8.314

COLUMNAS = [
    Columna("cap", "Capacidad"),
    Columna("prop", "Propiedad"),
    Columna("cond", "Condición"),
    Columna("unidad", "Unidad"),
    Columna("modelo", "Modelo", 4),
    Columna("ref", "Referencia", 4),
    Columna("desv", "Desviación [%]", 3),
    Columna("tol", "Tolerancia [%]", 1),
    Columna("fuente", "Fuente"),
    Columna("estado", "Estado"),
]

COLUMNAS_RESUMEN = [
    Columna("cap", "Capacidad"),
    Columna("n", "Puntos", 0),
    Columna("desv_max", "Desviación máxima [%]", 2),
    Columna("fuentes", "Fuentes"),
    Columna("estado", "Estado"),
]

NOMBRE_CAP = {"C1": "C1 Agua y vapor", "C2": "C2 Aire húmedo", "C3": "C3 Agua de mar",
              "C5": "C5 Sal solar", "C6": "C6 Fluido BC", "C7": "C7 Exergía"}


def _fila(cap, prop, cond, unidad, modelo, ref, fuente, tol=TOL, explicacion=""):
    """Una fila. La desviación es relativa a la referencia, en %. Estado: cumple o explicada."""
    desv = abs(modelo / ref - 1.0) * 100
    if desv <= tol * 100 + 1e-12:
        estado = "cumple"
    elif explicacion:
        estado = f"explicada: {explicacion}"
    else:
        estado = "NO CUMPLE"
    return dict(cap=cap, prop=prop, cond=cond, unidad=unidad, modelo=modelo, ref=ref, desv=desv,
                tol=tol * 100, fuente=fuente, estado=estado)


def _if97(func):
    """Evalúa func() con el backend IF97 y vuelve a IAPWS-95 (HEOS) pase lo que pase."""
    try:
        agua.usar_backend("IF97")
        return func()
    finally:
        agua.usar_backend("HEOS")


def _rho_eos80(S_psu: float, t: float) -> float:
    """Densidad a 1 atm de UNESCO EOS-80 (Millero y Poisson 1981), t en °C."""
    rw = (999.842594 + 6.793952e-2 * t - 9.095290e-3 * t**2 + 1.001685e-4 * t**3
          - 1.120083e-6 * t**4 + 6.536332e-9 * t**5)
    a = 8.24493e-1 - 4.0899e-3 * t + 7.6438e-5 * t**2 - 8.2467e-7 * t**3 + 5.3875e-9 * t**4
    b = -5.72466e-3 + 1.0227e-4 * t - 1.6546e-6 * t**2
    return rw + a * S_psu + b * S_psu**1.5 + 4.8314e-4 * S_psu**2


def _W_hyland_wexler(T: float, p: float = P0) -> float:
    ln_pws = (-5.8002206e3 / T + 1.3914993 - 4.8640239e-2 * T + 4.1764768e-5 * T**2
              - 1.4452093e-8 * T**3 + 6.5459673 * math.log(T))
    pws = math.exp(ln_pws)
    return 0.621945 * pws / (p - pws)


def _peor(modelo: np.ndarray, ref: np.ndarray) -> tuple[float, float]:
    """(modelo, referencia) en el punto de mayor desviación relativa dentro del rango."""
    i = int(np.argmax(np.abs(modelo / ref - 1.0)))
    return float(modelo[i]), float(ref[i])


def puntos() -> list[dict]:
    """Todas las filas de la tabla de validación, en SI salvo donde la columna Unidad diga otra cosa."""
    f = []
    # --- C1 agua y vapor ----------------------------------------------------------------------
    for T, p_MPa in ((300.0, 0.353658941e-2), (500.0, 0.263889776e1), (600.0, 0.123443146e2)):
        f.append(_fila("C1", "p_sat", f"T = {T:.0f} K", "MPa", agua.p_sat(T) / 1e6, p_MPa,
                       "IF97, Tabla 35"))
    f.append(_fila("C1", "p_sat (punto triple)", "T = 273,16 K", "Pa", agua.p_sat(273.16), 611.657,
                   "IAPWS-95"))
    f.append(_fila("C1", "T_sat (ebullición normal)", "p = 101,325 kPa", "K", agua.T_sat(P0), 373.124,
                   "IAPWS-95"))
    f.append(_fila("C1", "T_sat (rango condensador)", "p = 4 kPa", "°C", agua.T_sat(4e3) - K0, 29.0,
                   "Enunciado, Sec. 5", tol=0.005))
    for T, p_MPa, h_kJ, s_kJ, tabla in ((500.0, 3.0, 975.542239, 2.58041912, "IF97, Tabla 5"),
                                         (700.0, 30.0, 2631.49474, 5.17540298, "IF97, Tabla 15"),
                                         (700.0, 0.0035, 3335.68375, 10.1749996, "IF97, Tabla 15")):
        e = agua.desde_pT(p_MPa * 1e6, T)
        cond = f"{T:.0f} K, {p_MPa:g} MPa".replace(".", ",")
        f.append(_fila("C1", "h", cond, "kJ/kg", e.h / 1e3, h_kJ, tabla))
        f.append(_fila("C1", "s", cond, "kJ/(kg·K)", e.s / 1e3, s_kJ, tabla))
    p_v = dato("unidad", "diseno", "p_vapor_vivo_MPa") * 1e6
    T_v = dato("unidad", "diseno", "T_vapor_vivo_C") + K0
    vivo = agua.desde_pT(p_v, T_v)
    f.append(_fila("C1", "h vapor vivo", "16,7 MPa, 538 °C", "kJ/kg", vivo.h / 1e3, 3398.0,
                   "Enunciado, Sec. 5"))
    vivo97 = _if97(lambda: agua.desde_pT(p_v, T_v))
    f.append(_fila("C1", "v vapor vivo", "16,7 MPa, 538 °C", "m³/kg", vivo.v, vivo97.v,
                   "IF97 (segundo motor)"))

    # --- C2 aire húmedo -----------------------------------------------------------------------
    e = A.estado_pTR(P0, 293.15, 1.0)
    for prop, mod, ref, un in (("W saturado", e.W, 0.014758, "kg/kg as"), ("v saturado", e.v, 0.8497, "m³/kg as"),
                               ("h saturado", e.h / 1e3, 57.555, "kJ/kg as")):
        f.append(_fila("C2", prop, "20 °C, 101,325 kPa", un, mod, ref, "ASHRAE 2017, Tabla 2"))
    for t in (5.0, 13.5, 30.0):
        f.append(_fila("C2", "W saturado", f"{t:g} °C".replace(".", ","), "kg/kg as",
                       A.estado_pTR(P0, t + K0, 1.0).W, _W_hyland_wexler(t + K0), "Hyland y Wexler 1983"))
    t, R = 13.5, 0.80
    e = A.estado_pTR(P0, t + K0, R)
    pw = R * agua.p_sat(t + K0)
    W = 0.621945 * pw / (P0 - pw)
    f.append(_fila("C2", "W", "13,5 °C, HR 80 % (Coronel)", "kg/kg as", e.W, W, "ASHRAE 2017, ec. 22"))
    f.append(_fila("C2", "h", "13,5 °C, HR 80 % (Coronel)", "kJ/kg as", e.h / 1e3,
                   1.006 * t + W * (2501 + 1.86 * t), "ASHRAE 2017, ec. 32"))

    # --- C3 agua de mar -----------------------------------------------------------------------
    S_psu = 33.6  # salinidad práctica de Coronel (= 33,8 g/kg declarados)
    for t in (11.0, 13.5, 16.5, 25.0):
        f.append(_fila("C3", "ρ", f"{t:g} °C, S = 33,6 psu".replace(".", ","), "kg/m³",
                       M.estado(t + K0, S=M.psu_a_fraccion_masica(S_psu)).rho, _rho_eos80(S_psu, t),
                       "EOS-80"))
    f.append(_fila("C3", "ρ (límite S = 0)", "20 °C", "kg/m³", M.estado(20 + K0, S=0.0).rho,
                   1.0 / agua.desde_pT(P0, 20 + K0).v, "IAPWS-95"))

    # --- C5 sal solar (máxima desviación en el rango de uso 290-565 °C) ---------------------------
    T = np.linspace(290.0, 565.0, 56) + K0
    t = T - K0
    rho = np.array([S.densidad(x) for x in T])
    cp = np.array([S.cp(x) for x in T])
    mu = np.array([S.viscosidad(x) for x in T])
    k = np.array([S.conductividad(x) for x in T])
    rango = "290-565 °C (peor punto)"
    f.append(_fila("C5", "ρ", rango, "kg/m³", *_peor(rho, 1000 * (2.2905 - 6.7242e-4 * T)), "Janz 1988"))
    f.append(_fila("C5", "ρ", rango, "kg/m³", *_peor(rho, 2106 - 0.66795 * t), "Bauer et al. 2013"))
    f.append(_fila("C5", "cp", rango, "J/(kg·K)", *_peor(cp, 1540.4 + 0.030924 * t), "Bauer et al. 2013",
                   explicacion="dentro de la incertidumbre de la fuente (±7 %); el inventario de sal "
                               "del Hito 2 hereda ~3 % de incertidumbre"))
    f.append(_fila("C5", "μ", rango, "mPa·s", *_peor(mu * 1e3, 0.08720 * np.exp(16980.40 / (R_GAS * T))),
                   "Janz 1988", explicacion="ajuste polinomial de Zavoico frente a evaluación crítica; "
                                            "solo afecta caídas de presión y coeficientes de película"))
    f.append(_fila("C5", "k", rango, "W/(m·K)", *_peor(k, 0.3804 + 3.452e-4 * t), "Bauer et al. 2013",
                   explicacion="supera la incertidumbre de la fuente (±1,5 %); solo afecta la "
                               "transferencia de calor del generador de vapor"))

    # --- C6 fluido de la bomba de calor -------------------------------------------------------
    # Constantes críticas impresas en las publicaciones de cada ecuación de estado. Son el dato que
    # usa el primer filtro de C6 (T_crit >= T_cond + 15 K), por eso se contrastan.
    for fluido, nombre, Tc, fuente in (("Water", "agua", 647.096, "IAPWS-95"),
                                      ("CycloPentane", "ciclopentano", 511.72, "Gedanitz et al. 2015"),
                                      ("Toluene", "tolueno", 591.75, "Lemmon y Span 2006"),
                                      ("Cyclohexane", "ciclohexano", 553.6, "Zhou et al. 2014")):
        if B.disponible(fluido):
            f.append(_fila("C6", f"T_crit {nombre}", "punto crítico", "K", B._constante("Tcrit", fluido), Tc,
                           fuente))

    # --- C7 exergía ---------------------------------------------------------------------------
    em = X.EstadoMuerto.desde_parametros()
    ex95 = X.fisica_agua(vivo, em)
    ex97 = _if97(lambda: X.fisica_agua(agua.desde_pT(p_v, T_v), em))
    f.append(_fila("C7", "ex física vapor vivo", "16,7 MPa, 538 °C", "kJ/kg", ex95 / 1e3, ex97 / 1e3,
                   "IF97 (segundo motor)"))
    T_a = 80 + K0
    ea = A.estado_pTW(em.p0, T_a, 0.0)
    cp_a = 0.5 * (ea.cp + A.estado_pTW(em.p0, em.T0, 0.0).cp)
    ideal = cp_a * ((T_a - em.T0) - em.T0 * math.log(T_a / em.T0))
    f.append(_fila("C7", "ex física aire seco", "80 °C, 101,325 kPa", "kJ/kg", X.fisica_aire_humedo(ea, em) / 1e3,
                   ideal / 1e3, "Kotas 1995, ec. 2.27"))
    return f


def resumen(filas: list[dict]) -> list[dict]:
    """Una fila por capacidad: número de puntos, peor desviación, fuentes y estado global."""
    out = []
    for cap, nombre in NOMBRE_CAP.items():
        sub = [r for r in filas if r["cap"] == cap]
        if not sub:
            continue
        fuentes = sorted({r["fuente"].split(",")[0] for r in sub})
        expl = [r for r in sub if r["estado"].startswith("explicada")]
        mal = [r for r in sub if r["estado"] == "NO CUMPLE"]
        estado = ("NO CUMPLE" if mal else
                  f"{len(expl)} de {len(sub)} fuera de tolerancia, explicadas" if expl else "cumple")
        out.append(dict(cap=nombre, n=len(sub), desv_max=max(r["desv"] for r in sub),
                        fuentes="; ".join(fuentes), estado=estado))
    return out
