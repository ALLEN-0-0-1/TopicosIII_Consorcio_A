"""Resolución de la tensión central (tarea T2.1, Hito 2, punto 2.1 del enunciado).

La pregunta
-----------
"Su fuente de calor no entrega cómodamente 538 °C. Evalúen cuantitativamente al menos tres
respuestas posibles y elijan una con argumentos." Para cada alternativa se reporta potencia neta,
rendimiento del ciclo, humedad de escape y margen frente a cada restricción de la máquina.

Qué significa "no entrega cómodamente" para el Consorcio A (física antes que números)
-------------------------------------------------------------------------------------
La sal se carga con resistencias y llega a 565 °C: la temperatura máxima alcanza. Lo que no
alcanza cómodamente es la FORMA de la curva: la sal cede calor con temperatura casi lineal y el
agua hierve a temperatura constante (352 °C a 16,7 MPa). Con el tanque frío a 300 °C, la sal llega
al punto donde el agua empieza a hervir apenas unos grados sobre la saturación: el pinch del
generador de vapor (almacenamiento/generador_vapor.py). Por eso la tensión se mide aquí como
"pinch del generador de vapor ≥ ΔT_mín" además de las restricciones de la turbina.

Punto de partida: la configuración de descarga adoptada
--------------------------------------------------------
- Admisión al 100 % del caudal de diseño, presión deslizante ([descarga] en supuestos.toml).
- Almacén bajo cargado por la bomba de calor (reparto de T2.2): precalienta el agua de alimentación
  hasta 195 °C antes del CAP3; las extracciones quedan conectadas ([almacen_bajo]).
- Tanque caliente 565 °C, tanque frío 300 °C, ΔT_mín sal-agua 10 K ([generador_vapor_sal]).

Alternativas evaluadas (cada una ajusta UNA palanca hasta cerrar el pinch con ΔT_mín)
--------------------------------------------------------------------------------------
R   Referencia: 538/538 °C en el punto de descarga de diseño (muestra el problema).
P   Bajar la presión de admisión. En una turbina existente la presión NO es libre: la fija
    Stodola con el caudal (p_adm ≈ ṁ·sqrt(T)). Bajar la presión = bajar el caudal.
TV  Bajar solo la temperatura de vapor vivo (recalentado a 538 °C).
TT  Bajar ambas temperaturas por igual (vapor vivo = recalentado).
X1  Desconectar la extracción E1 (CAP1 fuera de servicio): el agua de alimentación llega más fría
    al economizador, que se lleva más calor, y el pinch se abre. Si con eso no basta, o si se pasa
    el límite del mar (el vapor que no se extrae sigue hasta el condensador), se baja el caudal.
S   Pagar con inventario: subir la temperatura del tanque frío lo necesario (más sal por MWh).

La restricción "extracciones en posiciones fijas" la cumplen todas: ninguna mueve una extracción,
solo se cierran (X1).

Convenciones: SI estricto. Los valores se presentan en °C, MW y % solo en las tablas.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

from almacenamiento import generador_vapor as GV
from ciclo import condensador_planta as CP
from ciclo import curvas_carga as CC
from ciclo import fuera_diseno as F
from parametros import dato, supuesto, supuesto_texto
from propiedades.agua import PropiedadError
from salidas.tablas import Columna

K0 = 273.15
TOL_BISECCION_FRAC = 1e-4   # en fracción de caudal
TOL_BISECCION_K = 0.05      # en K


def _r(clave: str) -> float:
    return dato("unidad", "restricciones", clave)


def mares() -> dict[str, float]:
    """Temperaturas de mar de la Tabla 1 [K]: mínimo, media y máximo estacional."""
    return {k: dato("unidad", "agua_mar", k) + K0 for k in ("T_min_C", "T_media_C", "T_max_C")}


def apagadas_almacen() -> frozenset:
    texto = supuesto_texto("almacen_bajo", "extracciones_desplazadas")
    return frozenset(s.strip() for s in texto.split(",") if s.strip())


def operacion(extra: frozenset = frozenset()) -> F.OperacionTren:
    """Tren de descarga con el almacén bajo ([almacen_bajo]) más las extracciones extra que se cierren."""
    return F.OperacionTren(apagadas_almacen() | frozenset(extra),
                           supuesto("almacen_bajo", "T_precal_CAP3_C") + K0)


# ---------------------------------------------------------------------------
# Definición y evaluación de una alternativa
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Alternativa:
    clave: str
    nombre: str
    palanca: str              # qué respuesta del enunciado representa
    m_frac: float             # caudal de admisión / diseño
    T_vivo: float             # K
    T_rh: float               # K
    extra_apagadas: frozenset = frozenset()
    T_fria: float | None = None   # K; None = tanque frío declarado (300 °C)


@dataclass
class Evaluacion:
    alt: Alternativa
    planta: CP.PuntoPlanta            # punto con el mar medio (diseño)
    gv: GV.PerfilGV
    ref_cfg: object = None            # Configuracion con las T de esta alternativa (para consumos)
    V0: float = 1.0                   # m³/s, flujo volumétrico de escape de diseño
    por_mar: dict[str, CP.PuntoPlanta] = field(default_factory=dict)

    # --- resultados con el mar medio ---
    @property
    def t(self) -> F.Punto:
        return self.planta.turbina

    @property
    def P_neta(self) -> float:
        return self.t.P_bruta - CC.consumos(self.ref_cfg, self.alt.m_frac)

    @property
    def eta_ciclo(self) -> float:
        """Potencia neta / calor entregado al vapor por la sal (sin contar el almacén bajo)."""
        return self.P_neta / self.t.Q_vapor

    @property
    def eta_con_almacen_bajo(self) -> float:
        """Potencia neta / (calor de la sal + calor del almacén bajo al tren)."""
        return self.P_neta / (self.t.Q_vapor + self.t.Q_externo)

    # --- márgenes (positivo = cumple), peor caso entre los tres mares ---
    def margenes(self) -> dict[str, float]:
        V0 = self.V0
        pts = list(self.por_mar.values()) or [self.planta]
        m = self.alt.m_frac
        return {
            "admision": min(m - _r("flujo_admision_min_frac"), _r("flujo_admision_max_frac") - m),
            "humedad": min(_r("humedad_escape_max") - p.turbina.humedad_escape for p in pts),
            "V_max": min(_r("flujo_vol_escape_max_frac") - p.turbina.V_escape / V0 for p in pts),
            "V_min": min(p.turbina.V_escape / V0 - _r("flujo_vol_escape_min_frac") for p in pts),
            "dT_mar": min(_r("dT_agua_mar_max_K") - p.dT_mar for p in pts),
            "pinch": self.gv.dT_minimo - GV.dT_min(),
        }


def evaluar(ref: F.Referencia, cond: CP.CondensadorMar, alt: Alternativa,
            todos_los_mares: bool = True) -> Evaluacion:
    """Resuelve la planta (turbina + tren + condensador) y el generador de vapor para la alternativa."""
    r = F.con_temperaturas(ref, alt.T_vivo, alt.T_rh)
    op = operacion(alt.extra_apagadas)
    M = mares()
    planta = CP.resolver_con_mar(r, cond, alt.m_frac, M["T_media_C"], op=op)
    gv = GV.perfil_de_punto(planta.turbina, r.cfg, T_fria=alt.T_fria)
    ev = Evaluacion(alt, planta, gv, ref_cfg=r.cfg, V0=ref.diseno.V_escape)
    if todos_los_mares:
        ev.por_mar = {k: (planta if k == "T_media_C" else CP.resolver_con_mar(r, cond, alt.m_frac, T, op=op))
                      for k, T in M.items()}
    return ev


def _pinch(ref, cond, m_frac, T_vivo, T_rh, extra=frozenset(), T_fria=None) -> float:
    alt = Alternativa("", "", "", m_frac, T_vivo, T_rh, extra, T_fria)
    return evaluar(ref, cond, alt, todos_los_mares=False).gv.dT_minimo


def _biseccion(f, lo: float, hi: float, tol: float) -> float:
    """Raíz de f (creciente o decreciente) en [lo, hi]; lanza error si no cambia de signo."""
    flo, fhi = f(lo), f(hi)
    if flo * fhi > 0:
        raise PropiedadError(f"La palanca no cierra la restricción en [{lo:.4g}, {hi:.4g}]")
    while hi - lo > tol:
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if fm * flo > 0:
            lo, flo = mid, fm
        else:
            hi = mid
    return 0.5 * (lo + hi)


def caudal_max_mar(ref, cond, T_vivo, T_rh, extra=frozenset(), lo=0.80, hi=None) -> float:
    """Mayor caudal con ΔT del mar ≤ 8 K en el peor mar (el salto crece con la carga).
    Si en el máximo de la turbina (105 %) el mar todavía cumple, devuelve ese máximo."""
    hi = _r("flujo_admision_max_frac") if hi is None else hi
    r = F.con_temperaturas(ref, T_vivo, T_rh)
    op = operacion(extra)

    def f(m):
        return _r("dT_agua_mar_max_K") - max(CP.resolver_con_mar(r, cond, m, T, op=op).dT_mar
                                             for T in mares().values())
    if f(hi) >= 0:
        return hi
    return _biseccion(f, lo, hi, TOL_BISECCION_FRAC)


def alternativas(ref: F.Referencia, cond: CP.CondensadorMar, dT_min: float | None = None) -> list[Alternativa]:
    """Construye las seis alternativas resolviendo la palanca de cada una (bisección)."""
    dT = GV.dT_min() if dT_min is None else dT_min
    T0, Trh0 = ref.cfg.T_vivo, ref.cfg.T_rh
    m0 = supuesto("descarga", "caudal_admision_frac")
    out = [Alternativa("R", "Referencia 538/538 °C", "ninguna (muestra el problema)", m0, T0, Trh0)]

    m_P = _biseccion(lambda m: _pinch(ref, cond, m, T0, Trh0) - dT, 0.80, m0, TOL_BISECCION_FRAC)
    out.append(Alternativa("P", "Bajar presión (bajar caudal)", "reducir la presión de admisión", m_P, T0, Trh0))

    T_TV = _biseccion(lambda T: _pinch(ref, cond, m0, T, Trh0) - dT, T0 - 120.0, T0, TOL_BISECCION_K)
    out.append(Alternativa("TV", "Bajar T de vapor vivo", "menor temperatura de admisión", m0, T_TV, Trh0))

    T_TT = _biseccion(lambda T: _pinch(ref, cond, m0, T, T) - dT, T0 - 120.0, T0, TOL_BISECCION_K)
    out.append(Alternativa("TT", "Bajar T de vivo y recalentado", "menor admisión + modificar recalentamiento",
                           m0, T_TT, T_TT))

    E1 = frozenset({"E1"})
    m_X1 = min(m0, caudal_max_mar(ref, cond, T0, Trh0, E1))
    if _pinch(ref, cond, m_X1, T0, Trh0, E1) < dT:
        # Cerrar E1 no alcanza solo: además se baja el caudal hasta que el pinch cierre
        m_X1 = _biseccion(lambda m: _pinch(ref, cond, m, T0, Trh0, E1) - dT, 0.80, m_X1, TOL_BISECCION_FRAC)
    out.append(Alternativa("X1", "Desconectar E1 (CAP1 fuera)", "desconectar extracciones",
                           m_X1, T0, Trh0, E1))

    pt = evaluar(ref, cond, out[0], todos_los_mares=False).t
    T_S = GV.T_fria_requerida(pt, ref.cfg, dT)
    out.append(Alternativa("S", "Subir T del tanque frío", "pagar (más inventario de sal)", m0, T0, Trh0, T_fria=T_S))
    return out


# ---------------------------------------------------------------------------
# Tabla para el informe
# ---------------------------------------------------------------------------
def fila(ev: Evaluacion) -> dict:
    a, t, g, mg = ev.alt, ev.t, ev.gv, ev.margenes()
    return dict(
        clave=a.clave, nombre=a.nombre, palanca=a.palanca,
        m_frac=a.m_frac, T_vivo_C=a.T_vivo - K0, T_rh_C=a.T_rh - K0, p_adm_MPa=t.p["adm"] / 1e6,
        T_alim_C=t.T_agua_alim - K0, T_fria_C=g.T_fria - K0,
        P_bruta_MW=t.P_bruta / 1e6, P_neta_MW=ev.P_neta / 1e6, Q_vapor_MW=t.Q_vapor / 1e6,
        Q_alm_bajo_MW=t.Q_externo / 1e6, eta_ciclo=ev.eta_ciclo, eta_total=ev.eta_con_almacen_bajo,
        humedad=t.humedad_escape, m_sal=g.m_sal, inventario_kt=g.inventario_sal() / 1e6,
        pinch_K=g.dT_minimo,
        mg_adm=mg["admision"], mg_hum=mg["humedad"], mg_Vmax=mg["V_max"], mg_Vmin=mg["V_min"],
        mg_dT=mg["dT_mar"], mg_pinch=mg["pinch"],
    )


COLUMNAS = [
    Columna("clave", "Alt."), Columna("nombre", "Alternativa"),
    Columna("m_frac", "Admisión [% diseño]", 1, 100),
    Columna("T_vivo_C", "T vivo [°C]", 1), Columna("T_rh_C", "T recalentado [°C]", 1),
    Columna("p_adm_MPa", "p admisión [MPa]", 2), Columna("T_alim_C", "T agua alim. [°C]", 1),
    Columna("T_fria_C", "T tanque frío [°C]", 1),
    Columna("P_neta_MW", "Potencia neta del ciclo, sin bombas de sal [MW]", 1), Columna("eta_ciclo", "η neto ciclo [%]", 2, 100),
    Columna("humedad", "Humedad escape (mar medio) [%]", 2, 100),
    Columna("inventario_kt", "Sal para 8 h [kt]", 1),
    Columna("Q_alm_bajo_MW", "Calor almacén bajo [MW]", 1),
    Columna("mg_adm", "Margen admisión [p.p.]", 1, 100),
    Columna("mg_hum", "Margen humedad [p.p.]", 2, 100),
    Columna("mg_Vmax", "Margen V escape máx [p.p.]", 2, 100),
    Columna("mg_Vmin", "Margen V escape mín [p.p.]", 1, 100),
    Columna("mg_dT", "Margen ΔT mar [K]", 2),
    Columna("mg_pinch", "Margen pinch GV [K]", 2),
]


def guardar_tabla(evals: list[Evaluacion], carpeta: Path) -> list[Path]:
    from salidas.tablas import escribir_ambas
    nota = ("Márgenes: positivo = cumple; peor caso entre mar a 11, 13,5 y 16,5 °C con el mismo caudal. "
            "Potencia, η y humedad con mar a 13,5 °C. η neto ciclo = potencia neta / calor de la sal al vapor. "
            "Pinch exigido: ΔT_mín sal-agua = 10 K. Almacén bajo (precalentamiento antes del CAP3) operando en todas. "
            "Potencia neta del ciclo = potencia bruta menos los consumos propios de la central; no descuenta las "
            "bombas de sal de la descarga (≈1 MW), que sí descuenta la potencia neta a la red de la tabla de T2.2.")
    return escribir_ambas(carpeta, "h2_T2_1_alternativas", [fila(e) for e in evals], COLUMNAS,
                          "Alternativas frente a la tensión central (T2.1)", nota, ancho=True)


def evaluar_todas(ref=None, cond=None, dT_min=None) -> list[Evaluacion]:
    if ref is None:
        cfg, _ = F.config_diseno()
        ref = F.calibrar_diseno(cfg)
    cond = cond or CP.calibrar_condensador(ref)
    return [evaluar(ref, cond, a) for a in alternativas(ref, cond, dT_min)]


if __name__ == "__main__":  # resumen rápido en consola
    for e in evaluar_todas():
        f = fila(e)
        print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in f.items()})
