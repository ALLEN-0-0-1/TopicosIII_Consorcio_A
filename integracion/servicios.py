"""Las extracciones como servicios calientes con costo en potencia (T3.1, segunda pasada; insumo de 3.4 y 3.6).

Por qué una segunda pasada
--------------------------
Con las extracciones como corrientes de caudal fijo, el pinch las trata como calor gratis y solo
revisa si se aprovechan. Pero el vapor extraído deja de expandirse: cada MW de calor cuesta potencia.
Ese costo es el "precio" del servicio, y depende de la presión: el vapor más caliente todavía podía
producir más trabajo.

Cómo se mide
------------
Se entrega el MISMO calor externo Q en el lado agua de un calentador a la vez, con el tren completo
conectado, y se resuelve la planta entera (Stodola, condensador con el mar, turbina de la BAA). La
extracción de ese calentador baja y su vapor sigue expandiéndose:

    β_k = ΔP / Q        potencia que se recupera por MW de calor reemplazado

En los calentadores AP, el vapor que deja de salir por E1 y E2 pasa además por el recalentador, así
que la sal entrega más calor (ΔQ_sal > 0). Ese calor también se paga en la carga. Por eso la
comparación justa es la energía de carga marginal. Entregar Q con una bomba de calor conviene si

    ΔP / (Q/COP + ΔQ_sal/η_res)  >  η_RT      <=>      COP > COP_eq = Q / (ΔP/η_RT - ΔQ_sal/η_res)

con η_RT la de la batería solo con resistencias. COP_eq es el COP de equilibrio de cada ubicación.
Si el denominador no es positivo, no hay COP que haga rentable esa ubicación.
"""
from __future__ import annotations

from dataclasses import dataclass

from almacenamiento import bomba_calor as BC
from ciclo import carga as CG
from ciclo import condensador_planta as CP
from ciclo import curvas_carga as CC
from ciclo import fuera_diseno as F
from parametros import dato, supuesto
from propiedades import agua
from propiedades.agua import PropiedadError

K0 = 273.15
EXTRACCIONES = ("E1", "E2", "E3", "E4", "E5", "E6", "E7")
EQUIPO = {"E1": "CAP1", "E2": "CAP2", "E3": "CAP3", "E4": "Desaireador", "E5": "CBP5", "E6": "CBP6", "E7": "CBP7"}


@dataclass
class ValorExtraccion:
    clave: str
    equipo: str
    T_sat: float           # K, condensación del vapor en la carcasa
    T_agua_ent: float      # K, agua que entra al calentador
    T_agua_ext: float      # K, hasta dónde calienta la fuente externa
    Q_extraccion: float    # W que entrega la extracción sin fuente externa (vapor hasta su drenaje)
    Q: float               # W externos
    dP: float              # W
    dQ_sal: float          # W
    dT_mar: float          # K con la fuente externa operando
    V_escape_frac: float
    COP: float | None      # de la cascada hacia ese nivel; None si exige un sumidero sobre 200 °C
    COP_eq: float | None   # de equilibrio; None si ninguna bomba de calor conviene
    T_sumidero: float      # K, agua caliente que tendría que entregar la bomba de calor

    @property
    def beta(self) -> float:
        return self.dP / self.Q

    @property
    def conviene(self) -> bool:
        return self.COP is not None and self.COP_eq is not None and self.COP > self.COP_eq


def _lado_agua(pt: F.Punto, k: str):
    """(caudal, estado de entrada) del agua en el calentador k."""
    c = pt.corrientes
    if k in ("E1", "E2", "E3"):
        return pt.m_vivo, c["ent_AP"][k]
    return c["m_c"] * pt.m_vivo, (c["c_sal_BP"] if k == "E4" else c["ent_BP"][k])


def _calor_extraccion(pt: F.Punto, k: str) -> tuple[float, float]:
    """(calor que cede el vapor hasta su drenaje [W], T de saturación en la carcasa [K])."""
    e, c = pt.estados, pt.corrientes
    vapor = e["crh"] if k == "E2" else e[k]
    dren = c["DA"] if k == "E4" else (c["dren_AP"] if k in ("E1", "E2", "E3") else c["dren_BP"])[k]
    return pt.y[k] * pt.m_vivo * (vapor.h - dren.h), agua.T_sat(dren.p)


def valor_extracciones(ref: F.Referencia, cond: CP.CondensadorMar, m_frac: float | None = None,
                       T_mar: float | None = None, Q: float | None = None) -> list[ValorExtraccion]:
    """Costo en potencia de cada extracción y COP de equilibrio, con el modelo completo de la planta."""
    m_frac = supuesto("descarga", "caudal_admision_frac") if m_frac is None else m_frac
    T_mar = dato("unidad", "agua_mar", "T_media_C") + K0 if T_mar is None else T_mar
    Q = supuesto("integracion", "calor_prueba_MW") * 1e6 if Q is None else Q
    eta_res = dato("consorcio_a", "resistencia", "eficiencia")
    T_max = dato("consorcio_a", "bomba_calor", "T_sumidero_max_C") + K0
    aprox = supuesto("bomba_calor", "aprox_subenfriamiento_K")
    base = CP.resolver_con_mar(ref, cond, m_frac, T_mar).turbina
    eta_RT = CG.evaluar(ref, cond, "ninguno", m_frac=m_frac, T_mar=T_mar).eta_RT
    aux = CC.consumos(ref.cfg, m_frac)
    res = []
    for k in EXTRACCIONES:
        Q_ext, T_sat = _calor_extraccion(base, k)
        if Q >= Q_ext:
            raise PropiedadError(f"El calor de prueba ({Q / 1e6:.1f} MW) no cabe en {k} ({Q_ext / 1e6:.1f} MW)")
        pp = CP.resolver_con_mar(ref, cond, m_frac, T_mar, op=F.OperacionTren(calor_externo=((k, Q / base.m_vivo),)))
        pt = pp.turbina
        dP = (pt.P_bruta - aux) - (base.P_bruta - aux)
        dQs = pt.Q_vapor - base.Q_vapor
        m_w, ent = _lado_agua(base, k)
        T_ext = agua.desde_ph(ent.p, ent.h + Q / m_w).T
        T_sum = T_ext + aprox
        den = dP / eta_RT - dQs / eta_res
        cop = BC.cascada(ent.T + aprox, T_sum, T_mar,
                         int(supuesto("rediseno", "etapas_compresor_agua"))).COP if T_sum <= T_max + 1e-9 else None
        res.append(ValorExtraccion(k, EQUIPO[k], T_sat, ent.T, T_ext, Q_ext, Q, dP, dQs, pp.dT_mar,
                                   pt.V_escape / ref.diseno.V_escape, cop, Q / den if den > 0 else None, T_sum))
    return res
