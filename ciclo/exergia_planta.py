"""Análisis exergético componente a componente de la batería de Carnot (tarea T2.4, Hito 2).

Qué responde (punto 2.4 del enunciado, ec. 5)
---------------------------------------------
Para cada equipo k:   Ex_D,k = Ex_F,k - Ex_P,k     ε_k = Ex_P,k / Ex_F,k     y_D,k = Ex_D,k / Ex_F,tot

con combustible (F) y producto (P) definidos explícitamente (criterio de Bejan, Tsatsaronis y Moran
1996, cap. 3; Lazzaretto y Tsatsaronis 2006, doi:10.1016/j.energy.2005.03.011):

- F es la exergía que el equipo CONSUME para cumplir su función (trabajo eléctrico, o la caída de
  exergía de la corriente caliente).
- P es la exergía que el equipo ENTREGA como resultado deseado (aumento de exergía de la corriente
  fría, o trabajo en el eje).
- El condensador es un equipo DISIPATIVO: su función es botar calor, no tiene producto exergético.
  Se reporta su destrucción interna y, aparte, la pérdida Ex_L que se lleva el mar.

Base de cálculo: UN CICLO de la batería (carga de E_carga MWh eléctricos y 8 h de descarga), con
Ex_F,tot = electricidad de carga. Es el único combustible de la batería: todo lo que se destruye en
carga, almacenamiento y descarga sale de esa electricidad, y lo que no se destruye ni se pierde vuelve
a la red. Por eso el balance del sistema completo debe cerrar:

    Ex_F,tot = Σ Ex_D,k + Σ Ex_L + E_descarga          (y E_descarga/Ex_F,tot = η_RT)

En una batería eléctrica a eléctrica la eficiencia exergética global coincide con η_RT, porque la
entrada y la salida son trabajo puro. Lo que el análisis exergético agrega es DÓNDE se pierde.

Estado muerto: el de supuestos.toml [estado_muerto] (mar medio 13,5 °C, 1 atm), propiedades/exergia.py.
Solo exergía física: ningún equipo de la planta repotenciada cambia composición química (no hay
combustión), así que la exergía química se cancela en todos los balances.

Física que conviene tener en la cabeza (antes que los números)
-------------------------------------------------------------
1. Resistencias: convierten trabajo puro en calor a la T de la sal. Con T̄ ≈ 430 °C solo el factor
   de Carnot 1 - T0/T̄ ≈ 0,59 sigue siendo exergía: la resistencia destruye ~40 % de lo que entra,
   aunque su rendimiento energético sea 99 %. Es el mayor destructor de la planta.
2. Generador de vapor sal-agua: la sal baja casi linealmente de 565 a ~307 °C, mientras el agua
   hierve a T constante (~350 °C). La diferencia de temperatura media entre ambas curvas genera
   entropía: Ex_D = T0·S_gen. Es el "precio de reutilizar la máquina" del enunciado: el ciclo
   existente (subcrítico, 538/538 °C) fija la forma de la curva del agua y la sal no la puede seguir.
3. Turbina, calentadores, bombas: irreversibilidades internas del ciclo de vapor ya existente.
4. Condensador: el calor sale casi a T0, con poca exergía; casi todo lo que llega se destruye en
   la transferencia al mar y una fracción pequeña se la lleva el mar (pérdida).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from almacenamiento import generador_vapor as GV
from ciclo import carga as CG
from ciclo import condensador_planta as CP
from ciclo import curvas_carga as CC
from ciclo import fuera_diseno as F
from parametros import dato, supuesto
from propiedades import agua, sal_solar
from propiedades import exergia as X
from propiedades.agua import PropiedadError

K0 = 273.15
J_POR_MWH = 3.6e9


@dataclass
class Componente:
    """Un equipo con su combustible, su producto y su destrucción (todo en J por ciclo)."""
    nombre: str
    grupo: str          # "carga", "almacenamiento", "generador de vapor", "turbina", "regeneración", ...
    def_F: str          # definición textual del combustible
    def_P: str          # definición textual del producto
    F: float            # J
    P: float            # J (0 en equipos disipativos)
    L: float = 0.0      # J, pérdida exergética al ambiente asignada al equipo (solo condensador)
    disipativo: bool = False

    @property
    def D(self) -> float:
        return self.F - self.P - self.L

    @property
    def eps(self) -> float | None:
        if self.disipativo or self.F <= 0:
            return None
        return self.P / self.F


@dataclass
class AnalisisExergetico:
    ciclo: CG.CicloRT
    componentes: list[Componente]
    E_desc: float              # J, electricidad neta devuelta a la red
    E_carga: float             # J, Ex_F,tot
    flujos: dict = field(default_factory=dict)   # exergías de corrientes clave (J), para el Grassmann

    @property
    def D_total(self) -> float:
        return sum(c.D for c in self.componentes)

    @property
    def L_total(self) -> float:
        return sum(c.L for c in self.componentes)

    @property
    def cierre(self) -> float:
        """(Ex_F,tot - ΣD - ΣL - E_desc)/Ex_F,tot: debe ser ~0 si todas las corrientes están."""
        return (self.E_carga - self.D_total - self.L_total - self.E_desc) / self.E_carga

    def y_D(self, c: Componente) -> float:
        return c.D / self.E_carga

    def por_grupo(self) -> dict[str, float]:
        g: dict[str, float] = {}
        for c in self.componentes:
            g[c.grupo] = g.get(c.grupo, 0.0) + c.D + c.L
        return g

    def dominantes(self, n: int = 3) -> list[Componente]:
        return sorted(self.componentes, key=lambda c: c.D, reverse=True)[:n]


def _ex(e, em) -> float:
    return X.fisica_agua(e, em)


def analizar(ref: F.Referencia, cond: CP.CondensadorMar, reparto: str = "precal_CAP3",
             m_frac: float | None = None, T_mar: float | None = None,
             em: X.EstadoMuerto | None = None, arreglo: str = "serie",
             T_fria: float | None = None) -> AnalisisExergetico:
    """Análisis exergético de un ciclo completo (carga + almacenamiento + descarga).

    arreglo, T_fria: generador de vapor y tanque frío (T3.2). Por omisión, los del Hito 2."""
    em = em or X.EstadoMuerto.desde_parametros()
    T0 = em.T0
    m_frac = supuesto("descarga", "caudal_admision_frac") if m_frac is None else m_frac
    T_mar = dato("unidad", "agua_mar", "T_media_C") + K0 if T_mar is None else T_mar
    rt = CG.evaluar(ref, cond, reparto, m_frac=m_frac, T_mar=T_mar, T_fria=T_fria, arreglo=arreglo)
    cfg = ref.cfg
    pp = CP.resolver_con_mar(ref, cond, m_frac, T_mar, op=CG.operacion_reparto(reparto))
    pt = pp.turbina
    gv = GV.perfil_de_punto(pt, cfg, T_fria=rt.T_fria, arreglo=arreglo)
    t = rt.t_desc
    m = pt.m_vivo * t            # kg de vapor vivo por ciclo: convierte kg/kg vv -> J por ciclo
    e, c, y = pt.estados, pt.corrientes, pt.y
    eta_res = dato("consorcio_a", "resistencia", "eficiencia")
    T_h, T_f = gv.T_caliente, gv.T_fria
    # Razón exergía/energía de la sal entre los tanques: el factor de Carnot a T̄ = Δh/Δs.
    r_sal = sal_solar.delta_ex(T_f, T_h, T0) / sal_solar.delta_h(T_f, T_h)
    comp: list[Componente] = []

    # ================================ CARGA Y ALMACENAMIENTO ===================================
    Q_res = rt.E_res * eta_res                    # calor que entra a la sal (incluye reponer pérdidas)
    comp.append(Componente(
        "Resistencias", "carga", "Electricidad a las resistencias",
        "Aumento de exergía de la sal (frío → caliente)", rt.E_res, Q_res * r_sal))
    comp.append(Componente(
        "Bombas de sal (carga y descarga)", "carga", "Electricidad de las bombas",
        "Ninguno útil (la presión se disipa en el circuito)",
        rt.E_bomba_sal_carga + rt.W_bomba_sal_desc * t, 0.0))
    comp.append(Componente(
        "Tanques de sal (pérdidas 24 h)", "almacenamiento", "Exergía del calor perdido por los tanques",
        "Ninguno (pérdida a través del aislamiento)", rt.E_perd_tanques * r_sal, 0.0))
    if rt.bc is not None:
        T_c, T_k = rt.T_bajo
        p_alm = agua.p_sat(T_k) * 1.05
        a_c, a_k = agua.desde_pT(p_alm, T_c), agua.desde_pT(p_alm, T_k)
        r_bajo = (_ex(a_k, em) - _ex(a_c, em)) / (a_k.h - a_c.h)
        Q_b = pt.Q_externo * t
        comp.append(Componente(
            "Bomba de calor (cascada NH3/agua)", "carga", "Electricidad del compresor y de la bomba de mar",
            "Aumento de exergía del agua del almacén bajo", rt.E_bc + rt.E_bomba_mar, Q_b * r_bajo))
        Ex_bajo = Q_b * r_bajo
    else:
        Ex_bajo = 0.0

    # ================================ GENERADOR DE VAPOR ========================================
    # Agua: economizador (alimentación -> líquido saturado en el domo), evaporador (-> vapor
    # saturado), sobrecalentador (-> salida a p_caldera y T_vivo), recalentador (frío -> caliente).
    f_l, g_v = agua.desde_px(gv.p_domo, 0.0), agua.desde_px(gv.p_domo, 1.0)
    e_sh = agua.desde_pT(pt.p_caldera, cfg.T_vivo)
    agua_sec = {"economizador": (pt.m_vivo, e["agua_alimentacion"], f_l),
                "evaporador": (pt.m_vivo, f_l, g_v),
                "sobrecalentador": (pt.m_vivo, g_v, e_sh),
                "recalentador": (pt.m_grupo["MP1"], e["crh"], e["rh"])}
    if arreglo == "dividido":
        # Los mismos cortes que el generador: el economizador en la T del vapor frío y el recalentador en T_sat.
        eco = agua.desde_pT(gv.p_domo, e["crh"].T)
        rec = agua.desde_pT(e["rh"].p, f_l.T)
        m_rh = pt.m_grupo["MP1"]
        agua_sec = {"economizador_frio": (pt.m_vivo, e["agua_alimentacion"], eco),
                    "economizador_caliente": (pt.m_vivo, eco, f_l), "recalentador_frio": (m_rh, e["crh"], rec),
                    "evaporador": agua_sec["evaporador"], "sobrecalentador": agua_sec["sobrecalentador"],
                    "recalentador_caliente": (m_rh, rec, e["rh"])}
    Ex_sal_GV = 0.0
    for nombre, sec in gv.secciones.items():
        m_s = sec.Q / sal_solar.delta_h(sec.T_sal_sal, sec.T_sal_ent)
        Fk = m_s * sal_solar.delta_ex(sec.T_sal_sal, sec.T_sal_ent, T0) * t
        mw, a, b = agua_sec[nombre]
        Pk = mw * (_ex(b, em) - _ex(a, em)) * t
        Ex_sal_GV += Fk
        comp.append(Componente(
            f"GV: {nombre}", "generador de vapor", "Caída de exergía de la sal",
            "Aumento de exergía del agua/vapor", Fk, Pk))
    # Válvulas y tubería de vapor vivo: de la salida del GV a la admisión de la turbina.
    comp.append(Componente(
        "Válvulas y tubería de vapor vivo", "turbina", "Exergía del vapor a la salida del GV",
        "Exergía del vapor en la admisión", m * _ex(e_sh, em), m * _ex(e["adm"], em)))

    # ================================ TURBINA ===================================================
    mg = {k: v * t for k, v in pt.m_grupo.items()}   # kg por ciclo
    tramos = {"AP": [("AP1", "adm", "E1"), ("AP2", "E1", "crh")],
              "MP": [("MP1", "rh", "E3"), ("MP2", "E3", "escape_MP")],
              "BP": [("BP1", "E4", "E5"), ("BP2", "E5", "E6"), ("BP3", "E6", "E7"), ("BP4", "E7", "escape_BP")]}
    W_turb = 0.0
    for cuerpo, lista in tramos.items():
        Fk = sum(mg[g] * (_ex(e[a], em) - _ex(e[b], em)) for g, a, b in lista)
        Pk = sum(mg[g] * (e[a].h - e[b].h) for g, a, b in lista)
        W_turb += Pk
        extra = " (incluye pérdida de escape y humedad)" if cuerpo == "BP" else ""
        comp.append(Componente(
            f"Turbina {cuerpo}", "turbina", "Caída de exergía del vapor que expande",
            f"Trabajo en el eje{extra}", Fk, Pk))
    # Fuga de sellos hacia E4: vapor de admisión estrangulado que se mezcla con el escape MP.
    f_cr = c["f_cruce"] * m
    m_esc = pt.m_grupo["MP2"] * t
    Fk = f_cr * (_ex(e["adm"], em) - _ex(e["E4"], em))
    Pk = m_esc * (_ex(e["E4"], em) - _ex(e["escape_MP"], em))
    comp.append(Componente(
        "Sellos AP → cruce MP/BP", "turbina", "Caída de exergía de la fuga de sellos",
        "Cambio de exergía del escape MP al mezclarse", Fk, Pk))
    W_gen = W_turb * cfg.eta_gen
    comp.append(Componente(
        "Generador eléctrico", "turbina", "Trabajo en el eje", "Electricidad bruta", W_turb, W_gen))
    # Turbobomba de alimentación (TBAA acciona la BAA).
    yT = pt.y_TBAA * m
    comp.append(Componente(
        "Turbobomba de alimentación (TBAA + BAA)", "regeneración",
        "Caída de exergía del vapor de la TBAA", "Aumento de exergía del agua en la BAA",
        yT * (_ex(e["E4"], em) - _ex(e["escape_TBAA"], em)),
        m * (_ex(e["salida_BAA"], em) - _ex(c["DA"], em))))
    # Bomba de condensado (eléctrica, dentro de los consumos propios).
    m_c = c["m_c"] * m
    W_BC = m_c * c["w_BC"]
    comp.append(Componente(
        "Bomba de condensado", "regeneración", "Trabajo al agua (electricidad)",
        "Aumento de exergía del condensado", W_BC, m_c * (_ex(c["salida_BC"], em) - _ex(e["pozo"], em))))

    # ================================ TREN DE REGENERACIÓN ======================================
    p_ext = {"E1": e["E1"], "E2": e["crh"], "E3": e["E3"], "E4": e["E4"], "E5": e["E5"],
             "E6": e["E6"], "E7": e["E7"]}
    nombres = {"E1": "CAP1", "E2": "CAP2", "E3": "CAP3", "E5": "CBP5", "E6": "CBP6", "E7": "CBP7"}
    # Tren AP: agua de alimentación completa (1 kg/kg vv); drenajes en cascada E1 -> E2 -> E3 -> DA.
    D_in, ex_Din = 0.0, 0.0
    for k in ("E1", "E2", "E3"):
        if k in pt.op.apagadas:
            continue
        d = c["dren_AP"][k]
        Fk = (y[k] * m * _ex(p_ext[k], em) + D_in * ex_Din - (D_in + y[k] * m) * _ex(d, em))
        Pk = m * (_ex(c["sal_AP"][k], em) - _ex(c["ent_AP"][k], em))
        comp.append(Componente(nombres[k], "regeneración", "Caída de exergía de extracción y drenajes",
                               "Aumento de exergía del agua de alimentación", Fk, Pk))
        D_in, ex_Din = D_in + y[k] * m, _ex(d, em)
    # Desaireador (mezcla): F = lo que pierden vapor de E4 y drenajes AP al llegar a líquido saturado;
    # P = lo que gana el condensado.
    ex_DA = _ex(c["DA"], em)
    Fk = y["E4"] * m * (_ex(e["E4"], em) - ex_DA) + D_in * (ex_Din - ex_DA)
    Pk = m_c * (ex_DA - _ex(c["c_sal_BP"], em))
    comp.append(Componente("Desaireador", "regeneración", "Caída de exergía del vapor de E4 y drenajes AP",
                           "Aumento de exergía del condensado", Fk, Pk))
    # Tren BP: condensado m_c; drenajes E5 -> E6 -> E7 -> condensador.
    D_in, ex_Din = 0.0, 0.0
    for k in ("E5", "E6", "E7"):
        if k in pt.op.apagadas:
            continue
        d = c["dren_BP"][k]
        Fk = (y[k] * m * _ex(p_ext[k], em) + D_in * ex_Din - (D_in + y[k] * m) * _ex(d, em))
        Pk = m_c * (_ex(c["sal_BP"][k], em) - _ex(c["ent_BP"][k], em))
        comp.append(Componente(nombres[k], "regeneración", "Caída de exergía de extracción y drenajes",
                               "Aumento de exergía del condensado", Fk, Pk))
        D_in, ex_Din = D_in + y[k] * m, _ex(d, em)
    D_BP, ex_DBP = D_in, ex_Din
    # Condensador del vapor de sellos (CVS).
    f_cvs = c["f_cvs"] * m
    comp.append(Componente(
        "Condensador de vapor de sellos", "regeneración", "Caída de exergía del vapor de sellos",
        "Aumento de exergía del condensado",
        f_cvs * (_ex(e["adm"], em) - _ex(c["dren_CVS"], em)),
        m_c * (_ex(c["salida_CVS"], em) - _ex(c["salida_BC"], em))))
    # Precalentador del almacén bajo (antes del CAP3).
    if pt.Q_externo > 0:
        if c["q_ext_DA"] > 0:
            raise PropiedadError("T2.4 solo implementa el precalentamiento antes del CAP3 (reparto D3)")
        comp.append(Componente(
            "Precalentador del almacén bajo", "regeneración", "Caída de exergía del agua del almacén bajo",
            "Aumento de exergía del agua de alimentación", Ex_bajo,
            m * (_ex(c["precal"], em) - _ex(e["salida_BAA"], em))))

    # ================================ CONDENSADOR (disipativo) =================================
    ex_pozo = _ex(e["pozo"], em)
    Ex_in = (mg["BP4"] * (_ex(e["escape_BP"], em) - ex_pozo) + D_BP * (ex_DBP - ex_pozo)
             + f_cvs * (_ex(c["dren_CVS"], em) - ex_pozo) + yT * (_ex(e["escape_TBAA"], em) - ex_pozo))
    d = pp.cond.diag
    L_mar = pp.cond.m_cw * t * (X.fisica_agua_mar(d.T_s, em=em) - X.fisica_agua_mar(d.T_e, em=em))
    comp.append(Componente(
        "Condensador", "condensador", "Caída de exergía del vapor y drenajes hasta el pozo",
        "Ninguno (disipativo); el mar se lleva Ex_L", Ex_in, 0.0, L=L_mar, disipativo=True))

    # ================================ SERVICIOS AUXILIARES =====================================
    W_aux = CC.consumos(cfg, m_frac) * t
    comp.append(Componente(
        "Consumos propios (sin bomba de condensado)", "auxiliares",
        "Electricidad de ventiladores, bombas de mar y otros", "Ninguno útil", W_aux - W_BC, 0.0))

    flujos = {"electricidad_carga": rt.E_carga, "sal_cargada": Q_res * r_sal,
              "sal_al_GV": Ex_sal_GV, "almacen_bajo": Ex_bajo,
              "vapor_al_ciclo": sum(c_.P for c_ in comp if c_.grupo == "generador de vapor"),
              "trabajo_eje": W_turb, "electricidad_bruta": W_gen, "r_sal": r_sal}
    return AnalisisExergetico(rt, comp, rt.E_desc, rt.E_carga, flujos)


def temperaturas_medias_GV(a: AnalisisExergetico, em: X.EstadoMuerto | None = None) -> dict[str, float]:
    """T̄ = Q/ΔS de la sal y del agua en el generador de vapor [K] y la destrucción que implican.

    Por Gouy-Stodola, Ex_D,GV = T0·S_gen = T0·Q·(1/T̄_agua - 1/T̄_sal): la destrucción la fija la
    distancia entre las temperaturas medias termodinámicas de los dos lados, no el pinch. El pinch
    solo mide el punto más estrecho; la forma de la curva del agua (hervir a T constante, fijada por
    la presión de la turbina existente) es la que separa las medias.
    """
    em = em or X.EstadoMuerto.desde_parametros()
    gv = [c for c in a.componentes if c.grupo == "generador de vapor"]
    F_ = sum(c.F for c in gv)
    P_ = sum(c.P for c in gv)
    r = a.flujos["r_sal"]
    Q = F_ / r                       # J de calor de la sal al agua en el ciclo
    T0 = em.T0
    # Ex = Q - T0·ΔS  ->  ΔS = (Q - Ex)/T0  ->  T̄ = Q/ΔS
    T_sal = Q * T0 / (Q - F_)
    T_agua = Q * T0 / (Q - P_)
    return {"Q": Q, "T_sal": T_sal, "T_agua": T_agua, "D": F_ - P_,
            "D_gouy": T0 * Q * (1.0 / T_agua - 1.0 / T_sal)}


def base(cfg=None):
    """Referencia de la turbina y condensador calibrados (como en T2.1/T2.2)."""
    cfg = cfg or F.config_diseno()[0]
    ref = F.calibrar_diseno(cfg)
    return ref, CP.calibrar_condensador(ref)


if __name__ == "__main__":
    ref, cond = base()
    a = analizar(ref, cond)
    print(f"cierre {a.cierre:.2e}  η_RT {a.E_desc / a.E_carga:.4f}")
    for c in sorted(a.componentes, key=lambda c: -c.D):
        eps = f"{c.eps:.3f}" if c.eps is not None else "  -  "
        print(f"{c.nombre:45s} F {c.F/J_POR_MWH:8.1f} P {c.P/J_POR_MWH:8.1f} D {c.D/J_POR_MWH:8.1f} "
              f"L {c.L/J_POR_MWH:6.1f} ε {eps} yD {a.y_D(c):.4f}")
    print({k: round(v / J_POR_MWH, 1) if k != "r_sal" else round(v, 4) for k, v in a.flujos.items()})
