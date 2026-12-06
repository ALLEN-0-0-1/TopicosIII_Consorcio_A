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
- Frantz et al. (2023), Int. J. Heat Mass Transf. 201, 123563, doi:10.1016/j.ijheatmasstransfer.2022.123563.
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
from propiedades import sal_solar_fuentes as SF
from salidas.tablas import Columna

K0 = 273.15
P0 = 101325.0
TOL = 0.005  # tolerancia declarada del proyecto (0,5 %)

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


def _cp_eos80(S_psu: float, t: float) -> float:
    """Calor específico a 1 atm [J/(kg·K)] del algoritmo CPSW de UNESCO (Fofonoff y Millard 1983),
    basado en las mediciones de Millero et al. (1973); t en °C (ITS-90, se pasa a IPTS-68).

    Por qué se valida el cp y no solo la densidad: el cp es la propiedad que fija el calentamiento
    del mar en el condensador (ΔT = Q / (ṁ·cp)) y con ello el límite ambiental de 8 K. Es una
    fuente independiente de MITSW (que ajusta las correlaciones de Sharqawy et al. 2010).
    Contraste adicional hecho a mano con TEOS-10 (paquete gsw 3.6, gsw.cp_t_exact): MITSW
    difiere a lo más 0,11 % entre 11 y 25 °C.
    """
    T = 1.00024 * t
    c0 = 4217.4 - 3.720283 * T + 0.1412855 * T**2 - 2.654387e-3 * T**3 + 2.093236e-5 * T**4
    a = -7.643575 + 0.1072763 * T - 1.38385e-3 * T**2
    b = 0.1770383 - 4.07718e-3 * T + 5.148e-5 * T**2
    return c0 + a * S_psu + b * S_psu**1.5


def _W_hyland_wexler(T: float, p: float = P0) -> float:
    ln_pws = (-5.8002206e3 / T + 1.3914993 - 4.8640239e-2 * T + 4.1764768e-5 * T**2
              - 1.4452093e-8 * T**3 + 6.5459673 * math.log(T))
    pws = math.exp(ln_pws)
    return 0.621945 * pws / (p - pws)


def _peor(modelo: np.ndarray, ref: np.ndarray) -> tuple[float, float]:
    """(modelo, referencia) en el punto de mayor desviación relativa dentro del rango."""
    i = int(np.argmax(np.abs(modelo / ref - 1.0)))
    return float(modelo[i]), float(ref[i])



# Explicación física de cada desviación de la sal solar sobre la tolerancia (0,5 %). El informe debe
# explicar toda desviación mayor: se escribe aquí, junto al número, para que no se pierda.
_EXPLICA_SAL = {
    ("Frantz et al. (2023)", "rho"): "Frantz usa Bauer et al. (2018, método VAR), con pendiente "
        "más fuerte que Zavoico (-0,7185 frente a -0,636 kg/m³K); la diferencia crece con T y llega "
        "a ~1 % a 550 °C, sobre la incertidumbre de Frantz (±0,4 %). Afecta el volumen de los tanques "
        "en ~1 %",
    ("Frantz et al. (2023)", "cp"): "Frantz toma cp constante (promedio de mediciones sin tendencia "
        "con T); Zavoico tiene pendiente positiva. Máximo 2,3 % a 300 °C, dentro de la incertidumbre "
        "de Frantz (±3,3 %); el inventario de sal del Hito 2 hereda esa incertidumbre",
    ("Frantz et al. (2023)", "mu"): "Frantz interpola la evaluación crítica de Janz (1988); el "
        "polinomio de Zavoico es un ajuste más antiguo. Solo afecta caídas de presión y coeficientes "
        "de película",
    ("Frantz et al. (2023)", "k"): "k es la propiedad peor conocida de la sal (Bauer et al. 2013: "
        "±15 % entre autores) y las fuentes discrepan hasta en el signo de dk/dT: Zavoico sube con T y "
        "Frantz (modelo teórico de Zhao et al. 2015, ±4,2 %) baja. Solo afecta la transferencia de "
        "calor del generador de vapor (h ~ k^0,6): exige sensibilidad en el Hito 2",
    ("Bauer et al. (2013)", "cp"): "dentro de la incertidumbre de la fuente (±7 %); el inventario de "
        "sal del Hito 2 hereda ~3 % de incertidumbre",
    ("Janz (1988)", "mu"): "ajuste polinomial de Zavoico frente a evaluación crítica; solo afecta "
        "caídas de presión y coeficientes de película",
    ("Bauer et al. (2013)", "k"): "dentro de la dispersión entre autores que informa la fuente (±15 %); "
        "solo afecta la transferencia de calor del generador de vapor",
}
_SIMBOLO = {"rho": ("ρ", "kg/m³", 1.0), "cp": ("cp", "J/(kg·K)", 1.0), "mu": ("μ", "mPa·s", 1e3),
            "k": ("k", "W/(m·K)", 1.0)}
_CORTA = {"Frantz et al. (2023)": "Frantz et al. 2023", "Bauer et al. (2013)": "Bauer et al. 2013",
          "Janz (1988)": "Janz 1988"}


def _filas_sal() -> list[dict]:
    """Peor punto de cada contraste de C5, en el tramo común de validez y dentro del rango de uso."""
    z = {"rho": S.densidad, "cp": S.cp, "mu": S.viscosidad, "k": S.conductividad}
    z_lo, z_hi = S.rango()
    uso_lo = dato("consorcio_a", "sal_solar", "T_min_uso_C") + K0
    uso_hi = dato("consorcio_a", "sal_solar", "T_max_uso_C") + K0
    filas = []
    for nombre, props in SF.fuentes().items():
        for prop in SF.PROPIEDADES:
            if prop not in props:
                continue
            c = props[prop]
            tramo = SF.interseccion(c, max(z_lo, uso_lo), min(z_hi, uso_hi))
            if tramo is None:
                continue
            T = np.linspace(*tramo, 56)
            sim, unidad, esc = _SIMBOLO[prop]
            mod = np.array([z[prop](x) for x in T]) * esc
            ref = np.array([c(x) for x in T]) * esc
            cond = f"{tramo[0] - K0:.0f}-{tramo[1] - K0:.0f} °C (peor punto)"
            filas.append(_fila("C5", sim, cond, unidad, *_peor(mod, ref), _CORTA[nombre],
                               explicacion=_EXPLICA_SAL.get((nombre, prop), "")))
    return filas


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
    # cp: la propiedad que decide el ΔT del mar (límite de 8 K). Se cubre el rango estacional.
    for t in (11.0, 13.5, 16.5):
        f.append(_fila("C3", "cp", f"{t:g} °C, S = 33,6 psu".replace(".", ","), "J/(kg·K)",
                       M.estado(t + K0, S=M.psu_a_fraccion_masica(S_psu)).cp, _cp_eos80(S_psu, t),
                       "EOS-80 (Millero et al. 1973)"))

    # --- C5 sal solar -----------------------------------------------------------------------
    # Cada fuente se compara con Zavoico SOLO donde las dos están definidas y dentro del rango de uso
    # (nada se extrapola; decisión de Alejandro 06/12/2026). Las fuentes y sus rangos están en
    # propiedades/sal_solar_fuentes.py y parametros/supuestos.toml [sal_solar_fuentes].
    f.extend(_filas_sal())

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
