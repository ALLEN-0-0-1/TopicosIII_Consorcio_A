"""¿Paga la bomba de calor su inversión? (tarea T3.4, Hito 3)

La eficiencia dice dónde conviene poner la bomba de calor, no si conviene comprarla. En una batería el calor
no se usa cuando se produce: la máquina necesita su propio almacén, y ese almacén es agua a presión que se
enfría pocos grados. Guarda poco por m³ y cada m³ exige acero en proporción a la presión.

Se compara cada colocación con la planta que carga solo con resistencias:
    valor    = lo que cambia al año en ventas, compras y sal
    equipos  = recipientes + máquina + intercambiador del almacén contra el agua del ciclo
Los equipos son una COTA INFERIOR: recipientes y máquina a precio de compra, sin instalación, y sin tuberías,
bombas de agua, evaporador de mar ni mantenimiento. Si con ella no paga, con el costo real tampoco.

Supone los mismos ciclos al año en todos los casos. Eso favorece a la bomba de calor: con ella cada ciclo
necesita más energía de carga y la potencia de carga está limitada a 150 MW.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

from ciclo import carga as CG
from economia import costos as K
from integracion import optimo_dT as O
from integracion.colocacion import ResultadoColocacion
from parametros import dato, supuesto
from propiedades import agua

K0 = 273.15
HORAS_ANO = 8760.0


@dataclass(frozen=True)
class Valor:
    nombre: str
    valor: float            # USD/año frente a cargar solo con resistencias, antes de pagar los equipos
    volumen: float          # m³ de agua
    recipientes: K.Recipientes | None    # None: tanque sin presión, no se cobra
    Q_maquina: float        # W térmicos en carga
    maquina: float          # USD
    area: float             # m² del intercambiador del almacén
    intercambiador: float   # USD
    CRF: float

    @property
    def inversion(self) -> float:
        return self.maquina + self.intercambiador + (self.recipientes.costo if self.recipientes else 0.0)

    @property
    def inversion_maxima(self) -> float:
        """La inversión que el valor anual alcanza a pagar."""
        return self.valor / self.CRF

    @property
    def neto(self) -> float:
        return self.valor - self.CRF * self.inversion


def ciclos_maximos(rt: CG.CicloRT) -> float:
    """Ciclos completos que caben en un año: cargar a la potencia máxima y después descargar, sin parar nunca."""
    return HORAS_ANO / (rt.horas_carga() + rt.t_desc / 3600.0)


def ciclos_equilibrio(c: ResultadoColocacion, base: ResultadoColocacion, eco: O.Economia | None = None,
                      eur_kW: float | None = None) -> float | None:
    """Ciclos al año desde los que la bomba de calor paga su inversión; None si no la paga nunca.

    Con precios fijos el valor es una recta en los ciclos: crece con lo que gana cada ciclo y parte de lo que
    cambia la inversión en sal. Es None si la bomba de calor hace perder dinero en cada ciclo."""
    eco = O.Economia.base() if eco is None else eco
    t = c.rt_adm.t_desc / 3600.0
    n1, n2 = 50.0, 100.0
    y1, y2 = (evaluar(c, base, replace(eco, horas=n * t), eur_kW).neto for n in (n1, n2))
    m = (y2 - y1) / (n2 - n1)
    return n1 - y1 / m if m > 0 else None


def _margen(rt: CG.CicloRT, eco: O.Economia) -> float:
    """Ventas menos compras menos la anualidad de la sal y sus tanques [USD/año]."""
    ciclos = eco.horas * 3600.0 / rt.t_desc
    sal = rt.tanques.masa * sum(O.costo_almacen_por_kg().values()) * eco.f_almacen
    return ciclos * (rt.E_desc * eco.p_venta - rt.E_carga * eco.p_compra) - eco.CRF * sal


def area_intercambiador(tramos: list[tuple[float, float, float]], T_bajo: tuple[float, float]) -> float:
    """m² del almacén contra el agua del ciclo. El almacén se enfría en línea recta a lo largo de los tramos."""
    Q = sum(t[2] for t in tramos)
    q, A = 0.0, 0.0
    for T1, T2, Qi in tramos:
        d1 = T_bajo[1] - (T_bajo[1] - T_bajo[0]) * q / Q - T2
        d2 = T_bajo[1] - (T_bajo[1] - T_bajo[0]) * (q + Qi) / Q - T1
        ln = d1 if abs(d1 - d2) < 1e-6 * d1 else (d1 - d2) / math.log(d1 / d2)
        A += Qi / (supuesto("rediseno", "U_liquido_liquido_W_m2K") * ln)
        q += Qi
    return A


def evaluar(c: ResultadoColocacion, base: ResultadoColocacion, eco: O.Economia | None = None,
            eur_kW: float | None = None) -> Valor:
    """`c` contra `base` (sin bomba de calor), las dos a la admisión que cumple los 8 K del mar."""
    eco = O.Economia.base() if eco is None else eco
    if base.rt_adm.bc is not None or c.rt_adm.bc is None:
        raise ValueError("Se compara una planta con bomba de calor contra una sin ella")
    r = lambda k: supuesto("costo_bomba_calor", k)  # noqa: E731
    rt = c.rt_adm
    Th = rt.T_bajo[1]
    p = max(agua.p_sat(Th) * 1.05, K.P_ATM)      # el mismo margen con que se calculó la masa de agua
    V = rt.masa_bajo * agua.desde_pT(p, Th).v
    rec = None if Th < r("T_atmosferico_C") + K0 else K.recipientes_presion(V, p)
    horas = rt.E_carga / (dato("consorcio_a", "almacenamiento", "potencia_carga_max_MW") * 1e6)
    Q = rt.Q_bajo * rt.t_desc / horas            # la bomba de calor trabaja durante toda la carga
    maq = Q / 1e3 * (r("maquina_eur_kW") if eur_kW is None else eur_kW) * r("usd_por_eur")
    A = area_intercambiador(c.tramos_adm, rt.T_bajo)
    hx = K.costo_intercambiador(A, supuesto("bombas", "p_descarga_BAA_MPa") * 1e6 if "CAP3" in c.nombre else
                                supuesto("bombas", "p_descarga_BC_MPa") * 1e6, "carbono")
    return Valor(c.nombre, _margen(rt, eco) - _margen(base.rt_adm, eco), V, rec, Q, maq, A,
                 hx * eco.f_intercambiador, eco.CRF)
