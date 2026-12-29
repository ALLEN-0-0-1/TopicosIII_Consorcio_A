"""La planta antes y después de la integración energética (tarea T3.7, Hito 3).

Antes: configuración del Hito 2 (recalentador en serie, tanque frío que da 10 K) con la reposición y la purga
que ese balance no incluía, sin recuperar nada. Después: recalentador dividido, tanque frío de [rediseno] y
la red de recuperación de T3.3, sin la bomba de calor si T3.4 la descarta. La turbina, el tren existente y la
admisión son los mismos en los dos casos. En ambos se descuentan las bombas de circulación del domo, que
trabaja a la misma presión.

Cómo entra el tratamiento de agua en la planta
----------------------------------------------
La reposición se calienta con vapor de extracción hasta la alimentación (cuesta potencia: β de T3.1) y con
sal en el economizador. Lo que recupera la red le devuelve ese vapor a la turbina. El servicio caliente de
la tabla de comparación se cuenta como en el pinch, con las extracciones a caudal fijo, para poder
compararlo con el objetivo de T3.1; la eficiencia usa la potencia, que es lo que la planta hace de verdad.
"""
from __future__ import annotations

from dataclasses import dataclass

from almacenamiento import generador_vapor as GV
from ciclo import carga as CG
from ciclo import condensador_planta as CP
from ciclo import exergia_planta as EP
from integracion import corrientes as C
from integracion import modificaciones as M
from integracion import optimo_dT as O
from integracion import pinch_exergetico as X
from parametros import dato, supuesto

K0 = 273.15


@dataclass
class Planta:
    nombre: str
    gv: GV.PerfilGV
    an: EP.AnalisisExergetico
    objetivo: X.Objetivo
    diseno: X.Diseno
    QH: float                # W, servicio caliente (sal)
    QC: float                # W, servicio frío (mar)
    P: float                 # W a la red
    E_desc: float            # J por ciclo
    E_carga: float           # J por ciclo
    masa_sal: float          # kg
    area_gv: float           # m²
    area_recuperacion: float
    dT_mar: float            # K, mar medio
    costo: float             # USD/año: sal, tanques, generador de vapor y recuperadores
    W_circulacion: float     # W, bombas de circulación del domo

    @property
    def eta(self) -> float:
        """Eficiencia exergética global: en esta batería es igual a la de ida y vuelta (T2.4)."""
        return self.E_desc / self.E_carga

    @property
    def irreversibilidad(self) -> float:
        """Destrucción más pérdidas de exergía por ciclo [J]."""
        return self.E_carga - self.E_desc

    @property
    def exceso(self) -> float:
        """Cuánto supera la red diseñada a su objetivo de destrucción (fracción)."""
        return self.diseno.termica / self.objetivo.D - 1.0


def evaluar(ref, cond, nombre: str, arreglo: str, T_fria: float | None, betas: dict[str, float],
            recuperar: bool, m_frac: float | None = None, T_mar: float | None = None,
            reparto: str = "precal_CAP3") -> Planta:
    """T_fria None = la que cierra el ΔT mínimo del Hito 2. reparto: "ninguno" retira la bomba de calor."""
    m_frac = supuesto("descarga", "caudal_admision_frac") if m_frac is None else m_frac
    T_mar = dato("unidad", "agua_mar", "T_media_C") + K0 if T_mar is None else T_mar
    T0 = supuesto("estado_muerto", "T_C") + K0
    pp = CP.resolver_con_mar(ref, cond, m_frac, T_mar, op=CG.operacion_reparto(reparto))
    pt = pp.turbina
    T_f = GV.T_fria_requerida(pt, ref.cfg, arreglo=arreglo) if T_fria is None else T_fria
    an = EP.analizar(ref, cond, reparto, m_frac=m_frac, T_mar=T_mar, arreglo=arreglo, T_fria=T_f)
    gv = GV.perfil_de_punto(pt, ref.cfg, T_fria=T_f, arreglo=arreglo)
    cs = C.descarga(pt, ref.cfg, gv, T_bajo=an.ciclo.T_bajo)
    mar = (pp.cond.diag.T_e, pp.cond.diag.T_s)
    obj = X.objetivo(cs, gv, mar, T0)
    rec = M.recuperar_purga(pt, ref.cfg, gv, betas, con_alimentacion=False) if recuperar else None
    Q_rec = rec.Q if rec else 0.0
    dis = X.disenada(an, pt, gv, T0, X.destruccion_auxiliares(cs, Q_rec, gv, mar, T0))
    q = {c.nombre: c.Q for c in cs}
    # Balance de la red: el calor de más que no se recupera entra por la sal y sale por el mar.
    extra = sum(c.Q for c in cs if c.grupo == "tratamiento de agua" and not c.caliente)
    sobra = sum(c.Q for c in cs if c.grupo in ("tratamiento de agua", "auxiliares") and c.caliente)
    # Potencia: vapor que se extrae de más para la reposición, menos el que devuelve la red.
    c, m_pur = pt.corrientes, supuesto("tratamiento_agua", "purga_frac") * pt.m_vivo
    dP = betas["E4"] * q["Reposición hasta el desaireador"] - (rec.dP if rec else 0.0)
    dP += sum(betas[k] * m_pur * (c["sal_AP"][k].h - c["ent_AP"][k].h) for k in ("E1", "E2", "E3"))
    t = an.ciclo.t_desc
    Q_eco = q["Reposición en el economizador"]
    E_desc = an.E_desc - (dP + GV.potencia_circulacion(gv)) * t
    E_carga = an.E_carga + Q_eco * t / dato("consorcio_a", "resistencia", "eficiencia")
    f = 1.0 + Q_eco / gv.Q_total          # la sal y el área crecen con el calor de la purga
    r = O.evaluar(pt, ref.cfg, T_f, arreglo)
    return Planta(nombre, gv, an, obj, dis, gv.Q_total + extra - Q_rec, pt.Q_cond + sobra - Q_rec, E_desc / t,
                  E_desc, E_carga, gv.inventario_sal() * f, r.area * f, sum(e.A for e in rec.equipos) if rec else 0.0,
                  pp.dT_mar, r.total * f + (rec.anualidad if rec else 0.0),
                  GV.potencia_circulacion(gv))
