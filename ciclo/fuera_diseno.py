"""Solver de la planta fuera de diseño (tarea T1.4, Hito 1).

Idea central
------------
En el diseño (T1.2) elegimos las temperaturas de los calentadores y de ahí salieron las presiones de
extracción. Fuera de diseño es al revés: la turbina YA EXISTE, sus toberas tienen áreas fijas, y lo
que manda es el caudal. Con menos vapor, cada grupo de etapas "traga" lo mismo solo si la presión
delante de él baja (Stodola). Al bajar las presiones de extracción bajan las temperaturas de
saturación en los calentadores, el agua de alimentación llega más fría y cambian las extracciones,
que a su vez cambian los caudales por grupo. Todo está acoplado, por eso se itera:

    presiones supuestas --> línea de expansión (η corregidos, Baumann, pérdida de escape)
                        --> tren de calentadores (TTD y DCA fijos) --> extracciones --> caudal por grupo
                        --> Stodola desde el condensador hacia atrás --> presiones nuevas  (repetir)

Grupos de etapas (entre puntos donde el caudal cambia):
    AP1 admisión->E1 | AP2 E1->recal. frío (E2) | MP1 recal. caliente->E3 | MP2 E3->E4 (cruce)
    BP1 E4->E5 | BP2 E5->E6 | BP3 E6->E7 | BP4 E7->condensador (última rueda, con pérdida de escape)

Hipótesis de modelación (declaradas; ver también parametros/supuestos.toml)
---------------------------------------------------------------------------
H1. T de vapor vivo y de recalentado constantes (538 °C): el generador de vapor las controla.
H2. Control de carga: "deslizante" (válvulas abiertas, la presión de caldera sigue a Stodola) o
    "estrangulamiento" (caldera a 16,7 MPa y la válvula lamina isentálpicamente hasta la presión
    que pide Stodola). Sobre el 100 % ambos coinciden: válvulas abiertas y la presión sube.
    Admisión de arco completo (sin rueda de control): el diseño de T1.2 no tiene rueda de control.
H3. Caídas de presión del recalentador y de las tuberías de extracción como FRACCIÓN constante de
    la presión: Δp ∝ ṁ²·v y v ∝ 1/p, y como p ∝ ṁ (Stodola), Δp/p ≈ constante.
H4. Calentadores con TTD y DCA constantes (aproximación usual de primer orden; Cotton 1998).
    T1.6 puede refinarla con UA constante.
H5. Fuga de sellos AP como fracción constante del vapor vivo (la fuga ∝ p/sqrt(p·v) ∝ ṁ).
H6. η_gen y η_s de la turbina de la BAA constantes; descarga de la BAA = p_caldera + Δp_diseño·(ṁ/ṁ0)².
H7. Presión de condensación como DATO de entrada: T1.5 la acopla con el modelo del condensador.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

from ciclo.balance_diseno import Configuracion, Resultado, heat_rate_objetivo, resolver, _liquido
from ciclo.turbina import EscapeBP, GrupoStodola, eta_por_velocidad, expansion_baumann
from parametros import dato, supuesto
from propiedades import agua
from propiedades.agua import Estado, PropiedadError

GRUPOS = ("AP1", "AP2", "MP1", "MP2", "BP1", "BP2", "BP3", "BP4")
GRUPOS_BP = ("BP1", "BP2", "BP3", "BP4")
CLAVES_P = ("adm", "E1", "crh", "E3", "E4", "E5", "E6", "E7")  # presiones incógnita fuera de diseño
MODOS = ("deslizante", "estrangulamiento")

# Columna de la Tabla 3 de SCC según el largo de álabe de referencia elegido en supuestos.toml
_COLUMNA_SCC = {30: "30in_3600rpm_abajo", 38: "38in_1800rpm_abajo"}

# Límites numéricos del solver (no físicos)
TOL_P = 1e-8           # cambio relativo máximo de presiones (el ruido de los flash de CoolProp es ~1e-10)
MAX_ITER = 200
TOL_INTERNA = 1e-9


# ---------------------------------------------------------------------------
# Parámetros propios de T1.4
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ParamTurbina:
    a_baumann: float
    k_velocidad: float
    escape: EscapeBP
    eta_seco_BP: float | None = None   # se calibra contra el heat rate (calibrar_diseno)
    modelo_BP: str = "descompuesto"    # "descompuesto" (T1.4) o "efectivo" (η_BP de T1.2, para contraste)

    @classmethod
    def desde_parametros(cls, configuracion: int | None = None) -> "ParamTurbina":
        conf = int(configuracion if configuracion is not None else supuesto("escape_BP", "configuracion"))
        if conf not in (1, 2):
            raise ValueError(f"configuración BP desconocida: {conf}")
        sec = f"escape_BP_opcion{conf}"
        col = int(supuesto("escape_BP", "columna_SCC_in"))
        esc = EscapeBP(n_flujos=int(supuesto(sec, "n_flujos")),
                       area_por_flujo=supuesto(sec, "area_por_flujo_m2"),
                       largo_alabe=supuesto(sec, "largo_alabe_m"),
                       rpm=supuesto("escape_BP", "rpm"),
                       columna=_COLUMNA_SCC[col])
        return cls(a_baumann=supuesto("turbina", "coef_baumann_a"),
                   k_velocidad=supuesto("turbina_fuera_diseno", "k_velocidad"),
                   escape=esc)

    def con(self, **cambios) -> "ParamTurbina":
        return replace(self, **cambios)


@dataclass(frozen=True)
class OperacionTren:
    """Cómo opera el tren de regeneración fuera de diseño (agregado en T2.1, Hito 2).

    apagadas: extracciones desconectadas (subconjunto de E1..E7). Las posiciones son fijas (Sección 3
        del enunciado): una extracción se puede cerrar, no mover. Un calentador cerrado (CAP o CBP)
        queda desviado por el lado agua: no calienta, y los drenajes que le llegan de arriba pasan a
        la carcasa siguiente. Si se cierra E4, el desaireador no recibe vapor y la fuente externa
        (almacén bajo) calienta el condensado lo justo para que el DA cierre su balance.
    T_precal_CAP3: si no es None, temperatura [K] hasta la que la fuente externa precalienta el
        agua de alimentación entre la BAA y el CAP3 (decisión C8: parte del CAP3).
    calor_externo: pares (extracción, J por kg de vapor vivo) que una fuente externa entrega al lado
        agua del calentador de esa extracción (T3.1, Hito 3). El calentador sigue conectado: solo
        condensa menos vapor. Sirve para medir cuánta potencia cuesta cada extracción y para ubicar
        la bomba de calor en cualquier punto del tren.
    Con los valores por omisión el tren es exactamente el de T1.4.
    """
    apagadas: frozenset = frozenset()
    T_precal_CAP3: float | None = None
    calor_externo: tuple[tuple[str, float], ...] = ()

    def __post_init__(self):
        validas = {"E1", "E2", "E3", "E4", "E5", "E6", "E7"}
        if not set(self.apagadas) <= validas:
            raise ValueError(f"Extracciones desconocidas: {set(self.apagadas) - validas}")
        claves = [k for k, _ in self.calor_externo]
        if not set(claves) <= validas - set(self.apagadas) or len(claves) != len(set(claves)):
            raise ValueError(f"Calor externo en extracciones no válidas, cerradas o repetidas: {claves}")
        if any(q < 0 for _, q in self.calor_externo):
            raise ValueError("El calor externo no puede ser negativo")


# ---------------------------------------------------------------------------
# Resultado de una pasada / de un punto de operación
# ---------------------------------------------------------------------------
@dataclass
class Punto:
    modo: str
    m_vivo: float                    # kg/s
    p: dict[str, float]              # Pa: adm, E1, crh, E3, E4, E5, E6, E7, cond
    p_caldera: float                 # Pa, salida del generador de vapor
    estados: dict[str, Estado]
    m_grupo: dict[str, float]        # kg/s por grupo
    eta_grupo: dict[str, float]      # η aplicado en cada grupo
    dhs_grupo: dict[str, float]      # J/kg, salto isentrópico (seco) de cada grupo
    y: dict[str, float]              # extracciones, kg/kg de vapor vivo
    y_TBAA: float
    W_turbina: float                 # W en el eje
    P_bruta: float                   # W
    Q_vapor: float                   # W, calor al vapor (caldera + recalentador)
    Q_cond: float                    # W
    W_bombas: float                  # W absorbido por el agua
    error_balance: float
    T_agua_alim: float               # K
    V_escape: float                  # m³/s (definición SCC: ṁ·v_g·(1-y))
    V_an: float                      # m/s
    EL: float                        # J/kg, pérdida de escape
    humedad_escape: float            # en el ELEP (salida de la última rueda)
    iteraciones: int = 0
    avisos: list[str] = field(default_factory=list)
    Q_externo: float = 0.0           # W, calor de la fuente externa al tren (almacén bajo, T2.1)
    op: "OperacionTren | None" = None
    # Corrientes internas del tren (estados y caudales en kg/kg de vapor vivo) para el análisis
    # exergético componente a componente (T2.4). No cambian ningún resultado.
    corrientes: dict = field(default_factory=dict)

    @property
    def eta_ciclo(self) -> float:
        return self.P_bruta / self.Q_vapor


@dataclass
class Referencia:
    """Punto de diseño de la turbina, del que salen las constantes de Stodola y los saltos de diseño."""
    cfg: Configuracion
    par: ParamTurbina
    diseno: Punto
    grupos: dict[str, GrupoStodola]
    dhs0: dict[str, float]
    eta0: dict[str, float]
    heat_rate: float                 # J/J, base PCS (debe ser el garantizado)


# ---------------------------------------------------------------------------
# Una pasada: presiones dadas -> todo lo demás
# ---------------------------------------------------------------------------
def _eta_base(cfg: Configuracion, par: ParamTurbina) -> dict[str, float]:
    eta_bp = cfg.eta_BP if par.modelo_BP == "efectivo" else par.eta_seco_BP
    if eta_bp is None:
        raise PropiedadError("Falta η_seco_BP: ejecuta calibrar_diseno() primero")
    return {"AP1": cfg.eta_AP, "AP2": cfg.eta_AP, "MP1": cfg.eta_MP, "MP2": cfg.eta_MP,
            "BP1": eta_bp, "BP2": eta_bp, "BP3": eta_bp, "BP4": eta_bp}


def _dhs(e_in: Estado, p_out: float) -> float:
    return e_in.h - agua.desde_ps(p_out, e_in.s).h


def _pasada(cfg: Configuracion, par: ParamTurbina, p: dict[str, float], m_vivo: float,
            e_adm: Estado, p_caldera: float, ref: Referencia | None, modo: str,
            op: OperacionTren | None = None) -> Punto:
    """Con las presiones dadas resuelve expansión, calentadores, caudales y potencias."""
    k_ext = 1.0 - cfg.dp_ext_frac
    eta_b = _eta_base(cfg, par)
    eta: dict[str, float] = {}
    dhs: dict[str, float] = {}

    def eta_corr(g: str, e_in: Estado, p_out: float) -> float:
        dhs[g] = _dhs(e_in, p_out)
        if ref is None:
            return eta_b[g]
        return eta_por_velocidad(ref.eta0[g], ref.dhs0[g], dhs[g], par.k_velocidad)

    # --- AP y MP: vapor sobrecalentado, solo corrección por u/c -------------------------------
    eta["AP1"] = eta_corr("AP1", e_adm, p["E1"])
    e_E1, _ = agua.expansion(e_adm, p["E1"], eta["AP1"])
    eta["AP2"] = eta_corr("AP2", e_E1, p["crh"])
    e_crh, _ = agua.expansion(e_E1, p["crh"], eta["AP2"])
    e_rh = agua.desde_pT(p["crh"] * (1.0 - cfg.dp_rh_frac), cfg.T_rh)
    eta["MP1"] = eta_corr("MP1", e_rh, p["E3"])
    e_E3, _ = agua.expansion(e_rh, p["E3"], eta["MP1"])
    eta["MP2"] = eta_corr("MP2", e_E3, p["E4"])
    e_escMP, _ = agua.expansion(e_E3, p["E4"], eta["MP2"])

    # --- Tren AP (igual que T1.2, pero las temperaturas salen de las presiones) -----------------
    # Generalizado en T2.1: cada calentador puede estar desconectado (op.apagadas) y el almacén bajo
    # puede precalentar el agua de alimentación antes del CAP3 (op.T_precal_CAP3). Con op vacío el
    # resultado es idéntico al de T1.4 (lo verifican las pruebas).
    op = op or OperacionTren()
    q_cal = dict(op.calor_externo)    # J/kg vv que la fuente externa entrega en cada calentador
    p_DA = k_ext * p["E4"]
    m_frac = m_vivo / ref.diseno.m_vivo if ref else 1.0
    p_BAA = (p_caldera + (cfg.p_BAA - cfg.p_vivo) * m_frac**2) if ref else cfg.p_BAA
    e_DA = agua.desde_px(p_DA, 0.0)
    e_BAA, w_BAA = agua.bombeo(e_DA, p_BAA, cfg.eta_BAA)
    q_ext = sum(q_cal.values())       # J/kg vv entregados por la fuente externa (almacén bajo)
    a_in = e_BAA
    if op.T_precal_CAP3 is not None:
        if op.T_precal_CAP3 <= e_BAA.T:
            raise PropiedadError(f"El precalentamiento externo ({op.T_precal_CAP3:.1f} K) no supera "
                                 f"la salida de la BAA ({e_BAA.T:.1f} K)")
        a_pre = _liquido(p_BAA, op.T_precal_CAP3)
        q_ext += a_pre.h - e_BAA.h    # todo el agua de alimentación (1 kg/kg vv) pasa por él
        a_in = a_pre
    tren_AP = (("E3", e_E3, k_ext * p["E3"]), ("E2", e_crh, k_ext * p["crh"]),
               ("E1", e_E1, k_ext * p["E1"]))                     # de abajo hacia arriba
    ent_AP, sal_AP = {}, {}
    agua_prev = a_in
    for clave, _, p_car in tren_AP:
        ent_AP[clave] = agua_prev
        if clave in op.apagadas:      # calentador desviado por el lado agua: no calienta
            sal_AP[clave] = agua_prev
        else:
            T_sal = agua.T_sat(p_car) - cfg.TTD_AP
            if not T_sal > agua_prev.T:
                raise PropiedadError(f"Temperaturas del tren AP no crecientes en {clave}: "
                                     f"{agua_prev.T:.1f} K -> {T_sal:.1f} K")
            sal_AP[clave] = _liquido(p_BAA, T_sal)
        agua_prev = sal_AP[clave]
    a1_out = agua_prev
    # Extracciones de arriba hacia abajo con drenajes en cascada. Un calentador desconectado no
    # recibe vapor; los drenajes que le llegan pasan (con su entalpía) a la carcasa siguiente.
    y_AP: dict[str, float] = {}
    dren_AP: dict[str, Estado] = {}   # drenaje que sale de cada carcasa
    D_AP, h_D_AP = 0.0, 0.0           # caudal de drenaje acumulado y su entalpía
    for clave, e_ext, p_car in reversed(tren_AP):
        if clave in op.apagadas:
            y_AP[clave] = 0.0
            continue
        d = _liquido(p_car, ent_AP[clave].T + cfg.DCA)
        dren_AP[clave] = d
        y_AP[clave] = ((sal_AP[clave].h - ent_AP[clave].h) - q_cal.get(clave, 0.0) - D_AP * (h_D_AP - d.h)) / (e_ext.h - d.h)
        D_AP += y_AP[clave]
        h_D_AP = d.h
    y1, y2, y3 = y_AP["E1"], y_AP["E2"], y_AP["E3"]
    m_rh = 1.0 - cfg.f_sellos - y1 - y2
    m_escMP = m_rh - y3
    f_cruce = cfg.f_sellos * (1.0 - cfg.frac_sellos_CVS)
    f_cvs = cfg.f_sellos * cfg.frac_sellos_CVS
    # La fuga de sellos sale de la admisión por estrangulamiento: lleva la entalpía de admisión.
    _, e_E4 = (agua.mezcla_adiabatica([(m_escMP, e_escMP), (f_cruce, e_adm)], p["E4"])
               if f_cruce > 0 else (m_escMP, e_escMP))

    # --- BP ----------------------------------------------------------------------------------
    estados_bp: dict[str, Estado] = {}
    e_in = e_E4
    for g, clave in zip(GRUPOS_BP[:3], ("E5", "E6", "E7")):
        eta_s = eta_corr(g, e_in, p[clave])
        if par.modelo_BP == "efectivo":
            e_out, _ = agua.expansion(e_in, p[clave], eta_s)
            eta[g] = eta_s
        else:
            e_out, eta[g], _ = expansion_baumann(e_in, p[clave], eta_s, par.a_baumann)
        estados_bp[clave] = e_out
        e_in = e_out
    e_E5, e_E6, e_E7 = estados_bp["E5"], estados_bp["E6"], estados_bp["E7"]

    # --- Tren BP + DA + CVS (punto fijo del CVS, como en T1.2) -----------------------------------
    p_car_BP = {c: k_ext * p[c] for c in ("E5", "E6", "E7")}
    est_BP = {"E5": e_E5, "E6": e_E6, "E7": e_E7}
    e_pozo = agua.desde_px(p["cond"], 0.0)
    e_BC, w_BC = agua.bombeo(e_pozo, cfg.p_BC, cfg.eta_BC)
    if p_DA >= cfg.p_BC:
        raise PropiedadError("La bomba de condensado no alcanza la presión del desaireador")
    yAP = D_AP
    d_cvs = _liquido(agua.p_sat(e_BC.T + cfg.DCA), e_BC.T + cfg.DCA)
    T_cvs = e_BC.T
    for _ in range(MAX_ITER):
        # Lado agua de abajo hacia arriba: CVS -> CBP7 -> CBP6 -> CBP5
        agua_prev = _liquido(cfg.p_BC, T_cvs)
        ent_BP, sal_BP = {}, {}
        for clave in ("E7", "E6", "E5"):
            ent_BP[clave] = agua_prev
            if clave in op.apagadas:
                sal_BP[clave] = agua_prev
            else:
                T_sal = agua.T_sat(p_car_BP[clave]) - cfg.TTD_BP
                if not T_sal > agua_prev.T:
                    raise PropiedadError(f"Temperaturas del tren BP no crecientes en {clave} "
                                         "(¿extracción BP bajo la salida del CVS?)")
                sal_BP[clave] = _liquido(cfg.p_BC, T_sal)
            agua_prev = sal_BP[clave]
        c_sal_BP = agua_prev          # condensado que sale del tren BP hacia el DA
        # Desaireador (abierto): recibe drenajes AP, condensado y, si está conectado, vapor de E4.
        if "E4" in op.apagadas:
            # Sin vapor: la fuente externa calienta el condensado justo lo necesario para que el DA
            # cierre su balance (la mezcla sale como líquido saturado a p_DA).
            y4 = 0.0
            m_c = 1.0 - yAP
            h_c_DA = (e_DA.h - yAP * h_D_AP) / m_c
            if h_c_DA < c_sal_BP.h:
                raise PropiedadError("Sin vapor de E4 el DA igual se sobrecalienta con los drenajes AP")
            q_ext_DA = m_c * (h_c_DA - c_sal_BP.h)
        else:
            if not c_sal_BP.T < e_DA.T:
                raise PropiedadError("El condensado llega al DA más caliente que su saturación")
            y4 = (e_DA.h - yAP * h_D_AP - (1.0 - yAP) * c_sal_BP.h - q_cal.get("E4", 0.0)) / (e_E4.h - c_sal_BP.h)
            m_c = 1.0 - yAP - y4
            q_ext_DA = 0.0
        # Extracciones BP de arriba hacia abajo con drenajes en cascada hacia el condensador
        y_BP: dict[str, float] = {}
        dren_BP: dict[str, Estado] = {}
        D_BP, h_D_BP = 0.0, 0.0
        for clave in ("E5", "E6", "E7"):
            if clave in op.apagadas:
                y_BP[clave] = 0.0
                continue
            d = _liquido(p_car_BP[clave], ent_BP[clave].T + cfg.DCA)
            dren_BP[clave] = d
            y_BP[clave] = ((m_c * (sal_BP[clave].h - ent_BP[clave].h) - q_cal.get(clave, 0.0) - D_BP * (h_D_BP - d.h))
                           / (est_BP[clave].h - d.h))
            D_BP += y_BP[clave]
            h_D_BP = d.h
        h_cvs = e_BC.h + f_cvs * (e_adm.h - d_cvs.h) / m_c
        T_nuevo = agua.desde_ph(cfg.p_BC, h_cvs).T
        if abs(T_nuevo - T_cvs) < 1e-7:
            T_cvs = T_nuevo
            break
        T_cvs = T_nuevo
    else:
        raise PropiedadError("El punto fijo del CVS no convergió")
    q_ext += q_ext_DA
    y5, y6, y7 = y_BP["E5"], y_BP["E6"], y_BP["E7"]
    y = {"E1": y1, "E2": y2, "E3": y3, "E4": y4, "E5": y5, "E6": y6, "E7": y7}
    activas = [v for k, v in y.items() if k not in op.apagadas]
    if activas and min(activas) <= 0:
        raise PropiedadError(f"Extracción no positiva fuera de diseño: {y}")

    # --- Turbina de la BAA -------------------------------------------------------------------
    if cfg.BAA_por_turbina:
        e_TBAA, dh_TBAA = agua.expansion(e_E4, p["cond"], cfg.eta_s_TBAA)
        y_TBAA = w_BAA / (cfg.eta_mec_TBAA * dh_TBAA)
    else:
        e_TBAA, y_TBAA = agua.desde_px(p["cond"], 0.0), 0.0

    # --- Caudales por grupo (kg/kg vivo) -------------------------------------------------------
    mg = {"AP1": 1.0 - cfg.f_sellos, "AP2": 1.0 - cfg.f_sellos - y1, "MP1": m_rh, "MP2": m_escMP}
    mg["BP1"] = m_escMP + f_cruce - y4 - y_TBAA
    mg["BP2"] = mg["BP1"] - y5
    mg["BP3"] = mg["BP2"] - y6
    mg["BP4"] = mg["BP3"] - y7

    # --- Última rueda: η seco (sin u/c: la curva SCC ya trae la caída a bajo caudal) + Baumann + EL
    dhs["BP4"] = _dhs(e_E7, p["cond"])
    eta_bp4 = eta_b["BP4"] if ref is None else ref.eta0["BP4"]
    if par.modelo_BP == "efectivo":
        e_ELEP, _ = agua.expansion(e_E7, p["cond"], eta_bp4)
        eta["BP4"] = eta_bp4
        EL, V_an = 0.0, par.escape.velocidad_anular(mg["BP4"] * m_vivo, p["cond"], e_ELEP.humedad)
        e_esc = e_ELEP
    else:
        e_ELEP, eta["BP4"], _ = expansion_baumann(e_E7, p["cond"], eta_bp4, par.a_baumann)
        V_an = par.escape.velocidad_anular(mg["BP4"] * m_vivo, p["cond"], e_ELEP.humedad)
        EL = par.escape.perdida(V_an)
        e_esc = agua.desde_ph(p["cond"], par.escape.h_UEEP(e_ELEP.h, EL, e_ELEP.humedad))

    # --- Trabajo, calor y balance ---------------------------------------------------------------
    w_t = (mg["AP1"] * (e_adm.h - e_E1.h) + mg["AP2"] * (e_E1.h - e_crh.h)
           + mg["MP1"] * (e_rh.h - e_E3.h) + mg["MP2"] * (e_E3.h - e_escMP.h)
           + mg["BP1"] * (e_E4.h - e_E5.h) + mg["BP2"] * (e_E5.h - e_E6.h)
           + mg["BP3"] * (e_E6.h - e_E7.h) + mg["BP4"] * (e_E7.h - e_esc.h))
    w_b = m_c * w_BC + w_BAA
    # Calor al vapor: desde el agua de alimentación hasta la salida de caldera, más el recalentador.
    # En estrangulamiento la caldera entrega a p_caldera con la misma h que llega a la admisión.
    q_vap = (e_adm.h - a1_out.h) + m_rh * (e_rh.h - e_crh.h)
    q_cond = (mg["BP4"] * (e_esc.h - e_pozo.h) + D_BP * (h_D_BP - e_pozo.h)
              + f_cvs * (d_cvs.h - e_pozo.h) + y_TBAA * (e_TBAA.h - e_pozo.h))
    w_TBAA = y_TBAA * (e_E4.h - e_TBAA.h)
    err = (q_vap + q_ext + w_b - w_t - w_TBAA - q_cond) / q_vap

    estados = {"adm": e_adm, "E1": e_E1, "crh": e_crh, "rh": e_rh, "E3": e_E3, "escape_MP": e_escMP,
               "E4": e_E4, "E5": e_E5, "E6": e_E6, "E7": e_E7, "ELEP": e_ELEP, "escape_BP": e_esc,
               "agua_alimentacion": a1_out, "pozo": e_pozo, "escape_TBAA": e_TBAA,
               "salida_BAA": e_BAA}
    corrientes = {
        "ent_AP": ent_AP, "sal_AP": sal_AP, "dren_AP": dren_AP, "precal": a_in,
        "ent_BP": ent_BP, "sal_BP": sal_BP, "dren_BP": dren_BP, "c_sal_BP": c_sal_BP, "DA": e_DA,
        "salida_BC": e_BC, "salida_CVS": agua.desde_ph(cfg.p_BC, h_cvs), "dren_CVS": d_cvs,
        "m_c": m_c, "f_cruce": f_cruce, "f_cvs": f_cvs, "D_AP": D_AP, "D_BP": D_BP,
        "q_ext_DA": q_ext_DA, "w_BC": w_BC, "w_BAA": w_BAA,
    }
    return Punto(modo=modo, m_vivo=m_vivo, p=dict(p), p_caldera=p_caldera, estados=estados,
                 m_grupo={g: v * m_vivo for g, v in mg.items()}, eta_grupo=eta, dhs_grupo=dhs, y=y,
                 y_TBAA=y_TBAA, W_turbina=w_t * m_vivo, P_bruta=cfg.eta_gen * w_t * m_vivo,
                 Q_vapor=q_vap * m_vivo, Q_cond=q_cond * m_vivo, W_bombas=w_b * m_vivo,
                 error_balance=err, T_agua_alim=a1_out.T, V_escape=V_an * par.escape.area_total,
                 V_an=V_an, EL=EL, humedad_escape=e_ELEP.humedad, Q_externo=q_ext * m_vivo, op=op,
                 corrientes=corrientes)


# ---------------------------------------------------------------------------
# Punto de diseño (presiones de T1.2) y calibración de η_seco BP
# ---------------------------------------------------------------------------
def presiones_diseno(r: Resultado) -> dict[str, float]:
    p = {c.extraccion: c.p_ext for c in r.calentadores}
    return {"adm": r.cfg.p_vivo, "E1": p["E1"], "crh": r.cfg.p_rh_frio, "E3": p["E3"], "E4": p["E4"],
            "E5": p["E5"], "E6": p["E6"], "E7": p["E7"], "cond": r.cfg.p_cond}


def punto_diseno(cfg: Configuracion, par: ParamTurbina, r12: Resultado | None = None) -> Punto:
    """Balance en las presiones de diseño con el caudal que da exactamente la potencia bruta de placa.

    El caudal y la pérdida de escape se acoplan (EL depende de V_an, que depende de ṁ): punto fijo
    en ṁ_vivo, que converge rápido porque EL cambia poco con ṁ cerca del diseño.
    """
    r12 = r12 or resolver(cfg)
    p = presiones_diseno(r12)
    e_vivo = agua.desde_pT(cfg.p_vivo, cfg.T_vivo)
    m = r12.m_vivo
    for it in range(1, MAX_ITER + 1):
        pt = _pasada(cfg, par, p, m, e_vivo, cfg.p_vivo, None, "diseño")
        m_nuevo = m * cfg.P_bruta / pt.P_bruta
        if abs(m_nuevo / m - 1.0) < TOL_INTERNA:
            pt = _pasada(cfg, par, p, m_nuevo, e_vivo, cfg.p_vivo, None, "diseño")
            pt.iteraciones = it
            return pt
        m = m_nuevo
    raise PropiedadError("El caudal de diseño no convergió")


def config_diseno(cfg: Configuracion | None = None) -> tuple[Configuracion, Resultado]:
    """Configuración y balance de T1.2 CERRADOS (η_BP efectivo calibrado contra 9600).

    Las presiones de diseño no dependen de η_BP (las fija el reparto), pero usamos el balance
    calibrado para que el contraste con T1.2 sea contra el resultado entregado.
    """
    from ciclo.balance_diseno import calibrar
    cfg = cfg or Configuracion.desde_parametros()
    r12, eta_bp = calibrar(cfg, "eta_BP")
    return cfg.con(eta_BP=eta_bp), r12


def heat_rate(cfg: Configuracion, pt: Punto) -> float:
    """Heat rate neto (J/J, base PCS) con la misma convención de T1.2 (consumos = fracción de la bruta)."""
    return pt.Q_vapor / cfg.eta_caldera / (pt.P_bruta * (1.0 - cfg.consumos_frac))


def calibrar_diseno(cfg: Configuracion | None = None, par: ParamTurbina | None = None,
                    lo: float = 0.75, hi: float = 0.99) -> Referencia:
    """Calibra η_seco BP para que el diseño descompuesto reproduzca el heat rate garantizado.

    Es el MISMO criterio de T1.2 (un solo parámetro calibrado, el más incierto), pero ahora la
    pérdida por humedad (Baumann) y la de escape (SCC) salen explícitas y η_seco queda "limpio".
    """
    cfg, r12 = config_diseno(cfg)
    par = par or ParamTurbina.desde_parametros()
    hr0 = heat_rate_objetivo()

    def f(e: float) -> float:
        return heat_rate(cfg, punto_diseno(cfg, par.con(eta_seco_BP=e), r12)) / hr0 - 1.0

    flo, fhi = f(lo), f(hi)
    if flo * fhi > 0:
        raise PropiedadError(f"η_seco BP no cierra el heat rate en [{lo}, {hi}]")
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if flo * fm <= 0:
            hi = mid
        else:
            lo, flo = mid, fm
        if hi - lo < 1e-10:
            break
    par = par.con(eta_seco_BP=0.5 * (lo + hi))
    return referencia(cfg, par, r12)


def referencia(cfg: Configuracion, par: ParamTurbina, r12: Resultado | None = None) -> Referencia:
    """Constantes de Stodola y saltos de diseño de cada grupo, a partir del punto de diseño."""
    d = punto_diseno(cfg, par, r12)
    e = d.estados
    entrada = {"AP1": e["adm"], "AP2": e["E1"], "MP1": e["rh"], "MP2": e["E3"],
               "BP1": e["E4"], "BP2": e["E5"], "BP3": e["E6"], "BP4": e["E7"]}
    salida = {"AP1": d.p["E1"], "AP2": d.p["crh"], "MP1": d.p["E3"], "MP2": d.p["E4"],
              "BP1": d.p["E5"], "BP2": d.p["E6"], "BP3": d.p["E7"], "BP4": d.p["cond"]}
    grupos = {g: GrupoStodola.desde_diseno(g, d.m_grupo[g], entrada[g], salida[g]) for g in GRUPOS}
    eta0 = _eta_base(cfg, par)
    return Referencia(cfg=cfg, par=par, diseno=d, grupos=grupos, dhs0=dict(d.dhs_grupo),
                      eta0=eta0, heat_rate=heat_rate(cfg, d))


# ---------------------------------------------------------------------------
# Fuera de diseño
# ---------------------------------------------------------------------------
def _estado_admision(cfg: Configuracion, p_adm: float, modo: str) -> tuple[Estado, float]:
    """(estado en la admisión, presión de caldera) según el modo de control (H2)."""
    if modo == "deslizante" or p_adm >= cfg.p_vivo:
        return agua.desde_pT(p_adm, cfg.T_vivo), p_adm
    if modo == "estrangulamiento":
        h_vivo = agua.desde_pT(cfg.p_vivo, cfg.T_vivo).h
        return agua.desde_ph(p_adm, h_vivo), cfg.p_vivo
    raise ValueError(f"modo desconocido: {modo} (usa {MODOS})")


def _p_in_stodola(G: GrupoStodola, m: float, p_out: float, estado_de_p, p_ini: float) -> float:
    """Resuelve p_in con v_in evaluado en la propia p_in (v depende de p a h o T dadas)."""
    p_in = p_ini
    for _ in range(MAX_ITER):
        e = estado_de_p(p_in)
        p_nuevo = G.p_entrada(m, e.p * e.v, p_out)
        if abs(p_nuevo / p_in - 1.0) < TOL_INTERNA:
            return p_nuevo
        p_in = p_nuevo
    raise PropiedadError(f"Stodola del grupo {G.nombre} no convergió")


def resolver_fuera_diseno(ref: Referencia, m_frac: float, modo: str = "deslizante",
                          p_cond: float | None = None, perturbar_arranque: float = 0.0,
                          op: OperacionTren | None = None) -> Punto:
    """Punto de operación con caudal de admisión m_frac·ṁ0 y presión de condensación p_cond.

    Devuelve el punto con avisos si se violan restricciones de la máquina (no lanza error: T1.6
    necesita explorar los bordes). Lanza PropiedadError si la física no tiene solución.
    perturbar_arranque: multiplica las presiones iniciales por (1 + este valor) para probar que el
    solver converge al mismo punto aunque parta lejos (lo usan las pruebas).
    op: operación del tren (extracciones cerradas, fuente externa); None = tren de T1.4.
    Las temperaturas de vapor vivo y recalentado son las de ref.cfg: para otra admisión se usa
    con_temperaturas(ref, ...), que no cambia las constantes de Stodola (la máquina es la misma).
    """
    if modo not in MODOS:
        raise ValueError(f"modo desconocido: {modo} (usa {MODOS})")
    cfg, par, d = ref.cfg, ref.par, ref.diseno
    p_cond = d.p["cond"] if p_cond is None else p_cond
    m = m_frac * d.m_vivo
    # Arranque: presiones de diseño escaladas con el caudal (Stodola con p_out << p_in da p ∝ ṁ).
    p = {c: max(d.p[c] * m_frac * (1.0 + perturbar_arranque), p_cond * 1.05) for c in CLAVES_P}
    p["cond"] = p_cond
    G = ref.grupos
    for it in range(1, MAX_ITER + 1):
        e_adm, p_cald = _estado_admision(cfg, p["adm"], modo)
        pt = _pasada(cfg, par, p, m, e_adm, p_cald, ref, modo, op)
        e, mg = pt.estados, pt.m_grupo
        h = {k: e[k].h for k in ("E1", "E3", "E4", "E5", "E6", "E7")}
        n = {"cond": p_cond}
        n["E7"] = _p_in_stodola(G["BP4"], mg["BP4"], n["cond"], lambda x: agua.desde_ph(x, h["E7"]), p["E7"])
        n["E6"] = _p_in_stodola(G["BP3"], mg["BP3"], n["E7"], lambda x: agua.desde_ph(x, h["E6"]), p["E6"])
        n["E5"] = _p_in_stodola(G["BP2"], mg["BP2"], n["E6"], lambda x: agua.desde_ph(x, h["E5"]), p["E5"])
        n["E4"] = _p_in_stodola(G["BP1"], mg["BP1"], n["E5"], lambda x: agua.desde_ph(x, h["E4"]), p["E4"])
        n["E3"] = _p_in_stodola(G["MP2"], mg["MP2"], n["E4"], lambda x: agua.desde_ph(x, h["E3"]), p["E3"])
        k_rh = 1.0 - cfg.dp_rh_frac
        p_rh = _p_in_stodola(G["MP1"], mg["MP1"], n["E3"], lambda x: agua.desde_pT(x, cfg.T_rh), p["crh"] * k_rh)
        n["crh"] = p_rh / k_rh
        n["E1"] = _p_in_stodola(G["AP2"], mg["AP2"], n["crh"], lambda x: agua.desde_ph(x, h["E1"]), p["E1"])
        n["adm"] = _p_in_stodola(G["AP1"], mg["AP1"], n["E1"],
                                 lambda x: _estado_admision(cfg, x, modo)[0], p["adm"])
        cambio = max(abs(n[c] / p[c] - 1.0) for c in CLAVES_P)
        p.update({c: n[c] for c in CLAVES_P})
        if cambio < TOL_P:
            e_adm, p_cald = _estado_admision(cfg, p["adm"], modo)
            pt = _pasada(cfg, par, p, m, e_adm, p_cald, ref, modo, op)
            pt.iteraciones = it
            pt.avisos = _avisos(ref, pt)
            return pt
    raise PropiedadError(f"El solver fuera de diseño no convergió en {MAX_ITER} iteraciones (m_frac={m_frac})")


def con_temperaturas(ref: Referencia, T_vivo: float | None = None, T_rh: float | None = None) -> Referencia:
    """La misma turbina (constantes de Stodola, saltos y η de diseño) con otra T de admisión o de
    recalentado. Solo cambian las temperaturas que controla el generador de vapor (H1)."""
    cambios = {}
    if T_vivo is not None:
        cambios["T_vivo"] = T_vivo
    if T_rh is not None:
        cambios["T_rh"] = T_rh
    return replace(ref, cfg=ref.cfg.con(**cambios)) if cambios else ref


def _avisos(ref: Referencia, pt: Punto) -> list[str]:
    """Restricciones no negociables de la máquina (Sección 3 del enunciado)."""
    r = lambda k: dato("unidad", "restricciones", k)  # noqa: E731
    av = []
    f_m = pt.m_vivo / ref.diseno.m_vivo
    if not r("flujo_admision_min_frac") <= f_m <= r("flujo_admision_max_frac"):
        av.append(f"Flujo de admisión {f_m:.1%} fuera de [40 %, 105 %]")
    if pt.humedad_escape > r("humedad_escape_max"):
        av.append(f"Humedad de escape {pt.humedad_escape:.1%} > 12 %")
    f_v = pt.V_escape / ref.diseno.V_escape
    if not r("flujo_vol_escape_min_frac") <= f_v <= r("flujo_vol_escape_max_frac"):
        av.append(f"Flujo volumétrico de escape {f_v:.1%} fuera de [35 %, 115 %]")
    return av
