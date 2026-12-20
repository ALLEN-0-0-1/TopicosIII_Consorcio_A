"""Operación anual de la batería: mar estacional y despacho horario por precio (tarea T2.6, Hito 2).

Qué responde (punto 2.6 del enunciado)
--------------------------------------
"Simulen el año con la variación estacional del agua de mar y, para el Consorcio A, con el perfil
horario de precios. Reporten las horas en que alguna restricción de la máquina se vuelve activa y
cuál es."

Física y modelo (antes que números)
-----------------------------------
1. Mar hora a hora. La Tabla 1 da mínimo 11 °C, media 13,5 °C y máximo 16,5 °C. Un coseno simple
   entre 11 y 16,5 tendría media 13,75 °C; para respetar los tres datos se usa un coseno anual más
   un segundo armónico (que no cambia la media):
       T(d) = T_med + a·cos(ω(d - d_max)) + b·cos(2ω(d - d_max)),  a = (T_max - T_min)/2,
       b = (T_max + T_min)/2 - T_med,  ω = 2π/365
   con el máximo a mediados de febrero (supuesto [mar_estacional]).
2. Descarga siempre en el punto de diseño D4 (100 % de admisión): el tanque frío (S de T2.1) se
   fijó para que el pinch del GV sea 10 K justo ahí, así que sobre 100 % el GV ya no cumple y bajo
   100 % se pierde rendimiento. La potencia neta y el calor de la sal se calculan para cada
   temperatura del mar (malla cada 0,5 K e interpolación lineal).
3. Despacho: programación lineal (scipy.optimize.milp sin variables enteras, HiGHS) que maximiza el
   margen de arbitraje Σ precio·(P_descarga - P_carga) con:
       estado de carga s (MWh térmicos de sal), 0 ≤ s ≤ 8 h de descarga de diseño,
       s[t+1] = s[t] + k_c·c[t] - u[t]·Q_sal(T_mar[t]) - P_pérdidas,
       0 ≤ c ≤ 150 MWe, 0 ≤ u ≤ 1 (fracción de la hora descargando a 100 %), c ≤ 150·(1 - u),
       s al final del año = s al inicio.
   u es la fracción de la hora en que la turbina opera a 100 %: la máquina nunca va a carga parcial
   (se prefiere a una variable binaria por hora porque el MILP de 8760 binarias no converge en
   10 min y el LP da el mismo resultado salvo en las horas de borde).
   k_c (MWh_th de sal por MWh_e de carga) sale del ciclo de T2.2, así que el η_RT de cada ciclo
   completo coincide con el de T2.2.
4. Restricciones de la máquina en cada hora de descarga: admisión, humedad, V de escape y ΔT del
   mar con su margen; además, el caudal máximo que permitiría cada restricción (cuál "manda").

Limitaciones declaradas: no se modelan arranques (costo ni rampas), el almacén bajo se carga en
proporción fija a la sal, y el precio de compra es el mismo costo marginal de la barra.
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ciclo import carga as CG
from ciclo import condensador_planta as CP
from ciclo import curvas_carga as CC
from ciclo import fuera_diseno as F
from parametros import dato, supuesto, supuesto_texto
from propiedades.agua import PropiedadError

K0 = 273.15
HORAS_ANO = 8760


# ------------------------------------------------------------------------------------------------
# Mar estacional
# ------------------------------------------------------------------------------------------------
def T_mar_horaria(n: int = HORAS_ANO) -> np.ndarray:
    """Temperatura del mar [K] para cada hora del año (coseno + segundo armónico)."""
    Tmin = dato("unidad", "agua_mar", "T_min_C")
    Tmed = dato("unidad", "agua_mar", "T_media_C")
    Tmax = dato("unidad", "agua_mar", "T_max_C")
    d_max = supuesto("mar_estacional", "dia_maximo")
    a = 0.5 * (Tmax - Tmin)
    b = 0.5 * (Tmax + Tmin) - Tmed
    if abs(b) > a / 4:
        raise PropiedadError("Segundo armónico demasiado grande: la curva tendría extremos espurios")
    d = np.arange(n) / 24.0
    w = 2.0 * math.pi / 365.0
    return Tmed + a * np.cos(w * (d - d_max)) + b * np.cos(2 * w * (d - d_max)) + K0


# ------------------------------------------------------------------------------------------------
# Precios
# ------------------------------------------------------------------------------------------------
def leer_precios(ruta: Path, barra: str | None = None) -> tuple[np.ndarray, list[str]]:
    """Costo marginal horario [USD/MWh] de una barra desde el CSV de scripts/descargar_cmg.py.

    Las horas faltantes se rellenan con la misma hora del día anterior (o siguiente) y se avisa.
    """
    barra = barra or supuesto_texto("operacion_anual", "barra_precios")
    datos: dict[tuple[str, int], float] = {}
    with open(ruta, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if r["barra"] == barra:
                datos[(r["fecha"], int(r["hora"]))] = float(r["cmg_usd_mwh"])
    if not datos:
        raise PropiedadError(f"El archivo {ruta} no trae la barra {barra}")
    fechas = sorted({k[0] for k in datos})
    import datetime as dt
    d0 = dt.date.fromisoformat(fechas[0])
    anio = d0.year
    dias = [dt.date(anio, 1, 1) + dt.timedelta(days=i) for i in range(365)]
    p = np.full(365 * 24, np.nan)
    for i, d in enumerate(dias):
        for h in range(24):
            v = datos.get((d.isoformat(), h))
            if v is not None:
                p[24 * i + h] = v
    faltan = int(np.isnan(p).sum())
    avisos = []
    if faltan:
        avisos.append(f"{faltan} horas sin dato ({faltan / 24:.1f} días): se rellenan con la misma hora de días vecinos")
        for k in range(1, 366):
            m = np.isnan(p)
            if not m.any():
                break
            idx = np.where(m)[0]
            for j in idx:
                for jj in (j - 24 * k, j + 24 * k):
                    if 0 <= jj < p.size and not np.isnan(p[jj]):
                        p[j] = p[jj]
                        break
    return p, avisos


# ------------------------------------------------------------------------------------------------
# Descarga según la temperatura del mar
# ------------------------------------------------------------------------------------------------
@dataclass
class TablaDescarga:
    T: np.ndarray            # K
    P_neta: np.ndarray       # W, antes de bombas de sal
    Q_sal: np.ndarray        # W, calor de la sal al vapor
    dT_mar: np.ndarray       # K
    V_frac: np.ndarray       # V escape / V diseño
    humedad: np.ndarray
    m_max: dict              # restricción -> caudal máximo que permitiría [frac], por T

    def en(self, T: np.ndarray, campo: str) -> np.ndarray:
        return np.interp(T, self.T, getattr(self, campo))


def _r(clave):
    return dato("unidad", "restricciones", clave)


def tabla_descarga(ref, cond, paso_K: float = 0.5) -> TablaDescarga:
    T = np.arange(dato("unidad", "agua_mar", "T_min_C"), dato("unidad", "agua_mar", "T_max_C") + 1e-9, paso_K) + K0
    op = CG.operacion_reparto("precal_CAP3")
    m0 = supuesto("descarga", "caudal_admision_frac")
    m_hi = _r("flujo_admision_max_frac")
    P, Q, dT, V, y = [], [], [], [], []
    mmax = {"ΔT del mar": [], "V escape máx": [], "humedad": []}
    V0 = ref.diseno.V_escape
    for Tk in T:
        pp0 = CP.resolver_con_mar(ref, cond, m0, Tk, op=op)
        pp1 = CP.resolver_con_mar(ref, cond, m_hi, Tk, op=op)
        t0, t1 = pp0.turbina, pp1.turbina
        P.append(t0.P_bruta - CC.consumos(ref.cfg, m0))
        Q.append(t0.Q_vapor)
        dT.append(pp0.dT_mar)
        V.append(t0.V_escape / V0)
        y.append(t0.humedad_escape)
        # Caudal al que cada restricción llegaría a su límite (lineal entre 100 % y 105 %; ∞ si no llega)
        for nombre, g0, g1, lim in (("ΔT del mar", pp0.dT_mar, pp1.dT_mar, _r("dT_agua_mar_max_K")),
                                    ("V escape máx", t0.V_escape / V0, t1.V_escape / V0, _r("flujo_vol_escape_max_frac")),
                                    ("humedad", t0.humedad_escape, t1.humedad_escape, _r("humedad_escape_max"))):
            pend = (g1 - g0) / (m_hi - m0)
            mmax[nombre].append(m0 + (lim - g0) / pend if pend > 0 else math.inf)
    return TablaDescarga(T, np.array(P), np.array(Q), np.array(dT), np.array(V), np.array(y),
                         {k: np.array(v) for k, v in mmax.items()})


# ------------------------------------------------------------------------------------------------
# Despacho
# ------------------------------------------------------------------------------------------------
@dataclass
class Operacion:
    precio: np.ndarray       # USD/MWh
    T_mar: np.ndarray        # K
    carga: np.ndarray        # MW eléctricos
    descarga: np.ndarray     # fracción de la hora descargando a 100 %
    P_desc: np.ndarray       # MW netos entregados cuando descarga
    soc: np.ndarray          # MWh térmicos al inicio de cada hora (n+1)
    soc_max: float
    k_c: float
    E_desc_ciclo: float      # MWh por ciclo completo (8 h de diseño)
    tabla: TablaDescarga
    avisos: list = field(default_factory=list)

    @property
    def horas_descarga(self) -> int:
        """Horas en que la turbina opera (aunque sea parte de la hora)."""
        return int((self.descarga > 1e-6).sum())

    @property
    def horas_equivalentes(self) -> float:
        return float(self.descarga.sum())

    @property
    def horas_carga(self) -> int:
        return int((self.carga > 1e-6).sum())

    @property
    def E_descargada(self) -> float:
        return float((self.descarga * self.P_desc).sum())

    @property
    def E_cargada(self) -> float:
        return float(self.carga.sum())

    @property
    def ciclos_equivalentes(self) -> float:
        return self.E_descargada / self.E_desc_ciclo

    @property
    def ingreso_neto(self) -> float:
        return float((self.precio * (self.descarga * self.P_desc - self.carga)).sum())

    @property
    def eta_RT_anual(self) -> float:
        return self.E_descargada / self.E_cargada


def despachar(ref, cond, precio: np.ndarray, T_mar: np.ndarray | None = None,
              tabla: TablaDescarga | None = None) -> Operacion:
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import lil_matrix

    n = precio.size
    T_mar = T_mar_horaria(n) if T_mar is None else T_mar
    tabla = tabla or tabla_descarga(ref, cond)
    rt = CG.evaluar(ref, cond, "precal_CAP3")
    t_d = rt.t_desc / 3600.0
    # Energías por ciclo de diseño en MWh
    E_carga = rt.E_carga / 3.6e9
    E_perd_e = rt.E_perd_tanques / dato("consorcio_a", "resistencia", "eficiencia") / 3.6e9
    Q_ciclo = rt.Q_sal * t_d / 1e6                 # MWh térmicos que la descarga saca de la sal
    k_c = Q_ciclo / (E_carga - E_perd_e)            # MWh_th por MWh_e (sin las pérdidas de tanques)
    P_perd = rt.tanques.P_perdida / 1e6             # MW térmicos, continuos
    W_bs = rt.W_bomba_sal_desc / 1e6
    P_desc = tabla.en(T_mar, "P_neta") / 1e6 - W_bs  # MW netos a la red
    Q_desc = tabla.en(T_mar, "Q_sal") / 1e6          # MW térmicos sacados de la sal
    S = Q_ciclo
    Pc = dato("consorcio_a", "almacenamiento", "potencia_carga_max_MW")
    eps = supuesto("operacion_anual", "penalizacion_carga_usd_mwh")
    # Variables: c[0..n-1], u[0..n-1], s[0..n]
    nc, nu, ns = n, n, n + 1
    N = nc + nu + ns
    cobj = np.zeros(N)
    cobj[:nc] = precio + eps
    cobj[nc:nc + nu] = -precio * P_desc
    integr = np.zeros(N)
    lb = np.zeros(N)
    ub = np.concatenate([np.full(nc, Pc), np.ones(nu), np.full(ns, S)])
    A = lil_matrix((2 * n + 1, N))
    lo, hi = [], []
    for t in range(n):
        # s[t+1] - s[t] - k_c c[t] + Q u[t] = -P_perd
        A[t, nc + nu + t + 1] = 1.0
        A[t, nc + nu + t] = -1.0
        A[t, t] = -k_c
        A[t, nc + t] = Q_desc[t]
        lo.append(-P_perd)
        hi.append(-P_perd)
    for t in range(n):
        # c[t] + Pc u[t] ≤ Pc  (no cargar y descargar a la vez)
        A[n + t, t] = 1.0
        A[n + t, nc + t] = Pc
        lo.append(-np.inf)
        hi.append(Pc)
    A[2 * n, nc + nu] = 1.0
    A[2 * n, nc + nu + n] = -1.0                    # s final = s inicial
    lo.append(0.0)
    hi.append(0.0)
    res = milp(cobj, integrality=integr, bounds=Bounds(lb, ub),
               constraints=LinearConstraint(A.tocsr(), lo, hi),
               options={"time_limit": supuesto("operacion_anual", "limite_tiempo_s"), "mip_rel_gap": 1e-4})
    if res.x is None:
        raise PropiedadError(f"El despacho no tiene solución: {res.message}")
    x = res.x
    u = np.clip(x[nc:nc + nu], 0.0, 1.0)
    avisos = [] if res.status == 0 else [f"MILP: {res.message}"]
    return Operacion(precio, T_mar, x[:nc], u, P_desc, x[nc + nu:], S, k_c,
                     rt.E_desc / 3.6e9, tabla, avisos)


# ------------------------------------------------------------------------------------------------
# Restricciones hora a hora
# ------------------------------------------------------------------------------------------------
def restricciones(op: Operacion) -> dict:
    """Márgenes en las horas de descarga y qué restricción limitaría la admisión en cada una."""
    on = op.descarga > 1e-6
    T = op.T_mar[on]
    tb = op.tabla
    dT = tb.en(T, "dT_mar")
    V = tb.en(T, "V_frac")
    y = tb.en(T, "humedad")
    m0 = supuesto("descarga", "caudal_admision_frac")
    marg = {"admisión (máx 105 %)": np.full(T.size, _r("flujo_admision_max_frac") - m0),
            "admisión (mín 40 %)": np.full(T.size, m0 - _r("flujo_admision_min_frac")),
            "ΔT del mar (K)": _r("dT_agua_mar_max_K") - dT,
            "V escape máx": _r("flujo_vol_escape_max_frac") - V,
            "V escape mín": V - _r("flujo_vol_escape_min_frac"),
            "humedad": _r("humedad_escape_max") - y}
    violadas = {k: int((v < 0).sum()) for k, v in marg.items()}
    mm = {k: np.interp(T, tb.T, v) for k, v in tb.m_max.items()}
    mm["admisión 105 %"] = np.full(T.size, _r("flujo_admision_max_frac"))
    nombres = list(mm)
    mat = np.vstack([mm[k] for k in nombres])
    manda = [nombres[i] for i in mat.argmin(axis=0)]
    cuenta = {k: manda.count(k) for k in nombres}
    return {"horas_descarga": int(on.sum()), "violadas": violadas,
            "margen_min": {k: float(v.min()) if v.size else math.nan for k, v in marg.items()},
            "manda_sobre_100": cuenta, "m_max_min": float(mat.min()) if mat.size else math.nan}
