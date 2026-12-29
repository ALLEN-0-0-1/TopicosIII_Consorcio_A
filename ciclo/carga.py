"""Sistema de carga, almacenamiento y eficiencia de ida y vuelta (tarea T2.2, Hito 2).

Qué responde (punto 2.2 del enunciado)
--------------------------------------
- Reparto entre bomba de calor y calentamiento resistivo, con el COP real de la bomba contrastado
  con Carnot y Lorenz (almacenamiento/bomba_calor.py).
- Almacenamiento: inventario de sal en dos tanques, número de tanques, pérdidas; almacén bajo de
  agua presurizada.
- η_RT = W_descarga / W_carga (ec. 4) y qué término la limita.

Física (antes que números)
--------------------------
Cada MWh eléctrico que entra por la resistencia se convierte en calor con 99 %: la energía casi no
se pierde, pero la EXERGÍA sí, porque la electricidad es trabajo puro y el calor a la temperatura
media de la sal (T̄ ≈ 430 °C) solo vale su factor de Carnot, 1 - T0/T̄ ≈ 0,59. Después el ciclo de
Rankine recupera de ese calor lo que puede (η ≈ 44 % neto). Por eso:

    η_RT ≈ η_resistencia · η_ciclo_neto ≈ 0,99 · 0,44 ≈ 0,41-0,43

y el término que limita es el ciclo de vapor, que a su vez está acotado por el factor de Carnot del
calor de la sal. La bomba de calor solo puede mejorar la parte del calor que el tren de regeneración
pide bajo 200 °C (3-10 % del total): por eso mueve η_RT en décimas de punto, no en puntos.

Repartos evaluados (el almacén de sal siempre lo cargan las resistencias, C2)
------------------------------------------------------------------------------
"ninguno"      sin bomba de calor ni almacén bajo: todo resistivo.
"precal_CAP3"  ADOPTADO: la bomba carga un almacén bajo estrecho (salida BAA + 5 K -> 200 °C) que
               precalienta el agua de alimentación antes del CAP3 hasta 195 °C. E4 y E5 siguen conectadas.
"C8"           configuración C8 (descartada en T2.2): además cierra E4 y E5 (el almacén cubre CBP5 y el
               DA), ~112 -> 200 °C. Rinde menos que la resistencia por MW eléctrico de carga.

Contabilidad por ciclo (supuestos en [almacen_sal], [bombas_sal], [bomba_mar_BC])
---------------------------------------------------------------------------------
W_carga = (Q_sal + pérdidas de tanques en 24 h)/η_res + W_bombas_sal_carga
          + Q_bajo/COP + W_bomba_mar
W_descarga = (P_neta - W_bombas_sal_descarga) · t_descarga
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from almacenamiento import bomba_calor as BC
from almacenamiento import generador_vapor as GV
from ciclo import condensador_planta as CP
from ciclo import curvas_carga as CC
from ciclo import fuera_diseno as F
from parametros import dato, supuesto
from propiedades import agua, sal_solar
from propiedades.agua import PropiedadError

K0 = 273.15
G = 9.80665  # m/s², gravedad estándar
REPARTOS = ("ninguno", "precal_CAP3", "C8")


def _T_precal() -> float:
    return supuesto("almacen_bajo", "T_precal_CAP3_C") + K0


def operacion_reparto(reparto: str) -> F.OperacionTren | None:
    if reparto == "ninguno":
        return None
    if reparto == "precal_CAP3":
        return F.OperacionTren(frozenset(), _T_precal())
    if reparto == "C8":
        return F.OperacionTren(frozenset({"E4", "E5"}), _T_precal())
    raise ValueError(f"reparto desconocido: {reparto} (usa {REPARTOS})")


# ---------------------------------------------------------------------------
# Tanques
# ---------------------------------------------------------------------------
@dataclass
class Tanques:
    masa: float          # kg de sal (inventario activo)
    volumen_cal: float   # m³ en el tanque caliente lleno
    volumen_fri: float   # m³ en el tanque frío lleno
    n_tanques: int       # por temperatura (caliente y frío iguales)
    D: float             # m
    area_cal: float      # m², superficie total de los tanques calientes (manto + techo + fondo)
    area_fri: float
    P_perdida: float     # W, pérdida térmica continua de todos los tanques


def _q_perdida(T: float) -> float:
    """W/m² de pérdida a la temperatura T, escalada linealmente desde la medición de Solar Two."""
    T_ref = supuesto("generador_vapor_sal", "T_tanque_caliente_C") + K0
    T_amb = supuesto("almacen_sal", "T_amb_referencia_C") + K0
    return supuesto("almacen_sal", "q_perdida_565_W_m2") * (T - T_amb) / (T_ref - T_amb)


def dimensionar_tanques(masa: float, T_cal: float, T_fri: float) -> Tanques:
    D_max, H = supuesto("almacen_sal", "D_max_tanque_m"), supuesto("almacen_sal", "H_sal_m")
    V_cal = masa / sal_solar.densidad(T_cal)
    V_fri = masa / sal_solar.densidad(T_fri)
    V_max = math.pi * D_max**2 / 4 * H
    n = max(1, math.ceil(max(V_cal, V_fri) / V_max))
    D = math.sqrt(4 * max(V_cal, V_fri) / n / (math.pi * H))
    area1 = math.pi * D * H + 2 * math.pi * D**2 / 4
    P = n * area1 * (_q_perdida(T_cal) + _q_perdida(T_fri))
    return Tanques(masa, V_cal, V_fri, n, D, n * area1, n * area1, P)


def potencia_bomba_sal(m_sal: float, T: float) -> float:
    """W eléctricos para elevar la sal y vencer la caída de presión del equipo."""
    rho = sal_solar.densidad(T)
    dp = rho * G * supuesto("bombas_sal", "altura_m") + supuesto("bombas_sal", "dp_equipo_kPa") * 1e3
    return m_sal * dp / rho / supuesto("bombas_sal", "eta")


# ---------------------------------------------------------------------------
# Balance del ciclo completo
# ---------------------------------------------------------------------------
@dataclass
class CicloRT:
    reparto: str
    m_frac: float
    t_desc: float            # s
    P_neta: float            # W, del ciclo (T1.6) antes de bombas de sal
    W_bomba_sal_desc: float  # W
    Q_sal: float             # W al vapor
    Q_bajo: float            # W del almacén bajo al tren
    T_fria: float            # K, tanque frío (alternativa S de T2.1)
    m_sal: float             # kg/s en descarga
    tanques: Tanques
    bc: BC.Cascada | None
    T_bajo: tuple[float, float] | None   # K, (fría, caliente) del almacén bajo
    masa_bajo: float         # kg de agua del almacén bajo
    E_desc: float            # J eléctricos netos por ciclo
    E_res: float             # J eléctricos a las resistencias
    E_perd_tanques: float    # J térmicos perdidos (repuestos por resistencias)
    E_bomba_sal_carga: float # J
    E_bc: float              # J eléctricos al compresor
    E_bomba_mar: float       # J
    dT_mar: float            # K, salto del mar en el condensador en descarga
    avisos: list[str]

    @property
    def E_carga(self) -> float:
        return self.E_res + self.E_bomba_sal_carga + self.E_bc + self.E_bomba_mar

    @property
    def eta_RT(self) -> float:
        return self.E_desc / self.E_carga

    def horas_carga(self, P_carga: float | None = None) -> float:
        P = dato("consorcio_a", "almacenamiento", "potencia_carga_max_MW") * 1e6 if P_carga is None else P_carga
        return self.E_carga / P / 3600.0

    @property
    def T_media_sal(self) -> float:
        """T̄ = Δh/Δs de la sal entre los tanques [K]."""
        return sal_solar.delta_h(self.T_fria, GV.T_sal_caliente()) / sal_solar.delta_s(self.T_fria, GV.T_sal_caliente())


def evaluar(ref: F.Referencia, cond: CP.CondensadorMar, reparto: str, m_frac: float | None = None,
            T_mar: float | None = None, T_fria: float | None = None, arreglo: str = "serie",
            op: F.OperacionTren | None = None, T_bajo: tuple[float, float] | None = None,
            etapas: int = 1) -> CicloRT:
    """Ciclo completo de carga y descarga para un reparto. T_fria None = la que cierra el pinch (S).

    arreglo: el del generador de vapor ("serie" o "dividido", T3.2).
    op, T_bajo: colocación libre de la bomba de calor (T3.4). op reemplaza a la operación del reparto, que
        queda solo como nombre; T_bajo = (fría, caliente) [K] del almacén bajo que entrega ese calor.
    etapas: compresión del vapor de agua en la bomba de calor (1 = Hito 2)."""
    if (op is None) != (T_bajo is None):
        raise ValueError("Una colocación libre necesita la operación del tren y las temperaturas del almacén")
    m_frac = supuesto("descarga", "caudal_admision_frac") if m_frac is None else m_frac
    T_mar = dato("unidad", "agua_mar", "T_media_C") + K0 if T_mar is None else T_mar
    t = dato("consorcio_a", "almacenamiento", "horas_descarga_nominal_h") * 3600.0
    eta_res = dato("consorcio_a", "resistencia", "eficiencia")
    pp = CP.resolver_con_mar(ref, cond, m_frac, T_mar, op=operacion_reparto(reparto) if op is None else op)
    pt = pp.turbina
    T_f = GV.T_fria_requerida(pt, ref.cfg, arreglo=arreglo) if T_fria is None else T_fria
    gv = GV.perfil_de_punto(pt, ref.cfg, T_fria=T_f, arreglo=arreglo)
    T_h = gv.T_caliente
    masa = gv.inventario_sal()
    tq = dimensionar_tanques(masa, T_h, T_f)
    W_bs_desc = potencia_bomba_sal(gv.m_sal, T_f)
    P_neta = pt.P_bruta - CC.consumos(ref.cfg, m_frac)
    E_desc = (P_neta - W_bs_desc) * t
    Q_sal = pt.Q_vapor * t
    E_perd = tq.P_perdida * supuesto("almacen_sal", "horas_por_ciclo_h") * 3600.0
    E_res = (Q_sal + E_perd) / eta_res
    # Bombas de sal en carga: la misma masa pasa por el banco de resistencias (el tiempo de carga no
    # cambia la energía de bombeo por kg: g·H + Δp/ρ).
    E_bs_carga = potencia_bomba_sal(1.0, T_f) * masa
    bc, Tb, masa_b, E_bc, E_bm = None, None, 0.0, 0.0, 0.0
    if T_bajo is not None or (op is None and reparto != "ninguno"):
        T_hot = dato("consorcio_a", "bomba_calor", "T_sumidero_max_C") + K0
        aprox = supuesto("bomba_calor", "aprox_subenfriamiento_K")
        if T_bajo is not None:
            T_cold, T_hot = T_bajo
        elif reparto == "precal_CAP3":
            T_cold = pt.estados["salida_BAA"].T + aprox
        else:  # C8: el almacén también calienta el condensado desde la salida del CBP6
            T_cold = _T_retorno_C8(pt) + aprox
        Tb = (T_cold, T_hot)
        bc = BC.cascada(T_cold, T_hot, T_mar, etapas)
        Q_b = pt.Q_externo * t
        p_alm = agua.p_sat(T_hot) * 1.05   # 5 % sobre la saturación: el agua sigue líquida
        dh = agua.desde_pT(p_alm, T_hot).h - agua.desde_pT(p_alm, T_cold).h
        masa_b = Q_b / dh
        E_bc = Q_b / bc.COP
        from propiedades import agua_mar as M
        Q_fuente = bc.calor_fuente(Q_b)
        dT_m = supuesto("bomba_calor", "dT_mar_K")
        m_mar_kg = Q_fuente / (M.cp_medio(T_mar - dT_m, T_mar) * dT_m)
        E_bm = m_mar_kg * G * supuesto("bomba_mar_BC", "altura_m") / supuesto("bomba_mar_BC", "eta")
    return CicloRT(reparto, m_frac, t, P_neta, W_bs_desc, pt.Q_vapor, pt.Q_externo, T_f, gv.m_sal, tq, bc, Tb,
                   masa_b, E_desc, E_res, E_perd, E_bs_carga, E_bc, E_bm, pp.dT_mar, list(pp.avisos))


def _T_retorno_C8(pt: F.Punto) -> float:
    """En C8 el agua del almacén vuelve tras calentar el condensado que sale del CBP6 (T más baja)."""
    # Salida del CBP6 = entrada del CBP5 desconectado: T_sat de la carcasa del CBP6 menos TTD BP.
    cfg_TTD = supuesto("calentadores", "TTD_BP_K")
    p_car6 = pt.p["E6"] * (1.0 - supuesto("calentadores", "dp_extraccion_frac"))
    return agua.T_sat(p_car6) - cfg_TTD


def factor_carnot(T: float, T0: float | None = None) -> float:
    T0 = dato("unidad", "agua_mar", "T_media_C") + K0 if T0 is None else T0
    if T <= 0:
        raise PropiedadError("Temperatura no positiva")
    return 1.0 - T0 / T
