"""Destrucción de exergía evitable e inevitable de los tres equipos dominantes (tarea T2.5, Hito 2).

Método (Tsatsaronis y Park 2002, doi:10.1016/S0196-8904(01)00166-1)
------------------------------------------------------------------
La destrucción inevitable Ex_D^UN es la que quedaría aunque el equipo fuera el mejor que la técnica
permite (sin mirar el costo). Se calcula con el equipo AISLADO en sus condiciones inevitables:

    Ex_D,k^UN = Ex_P,k · (Ex_D/Ex_P)_k^UN          Ex_D,k^AV = Ex_D,k - Ex_D,k^UN

Usar la razón Ex_D/Ex_P (y no Ex_D directo) separa la calidad del equipo de su tamaño: el producto
real se mantiene y solo cambia cuánto se destruye por unidad de producto.

Equipos (elegidos en T2.4, el GV como un solo equipo) y condiciones inevitables
------------------------------------------------------------------------------
1. Resistencias: rendimiento 100 % (sin pérdida de calor) calentando la sal entre los MISMOS
   tanques. Lo que queda es convertir trabajo en calor a la T de la sal: inevitable por la física,
   la única manera de evitarlo es no usar resistencias (bomba de calor hasta 565 °C), que la
   Tabla 2 del enunciado excluye (sumidero de la BC ≤ 200 °C).
2. Generador de vapor: ΔT_mín 3 K (óptimo termoeconómico de González-Gómez et al. 2017) con el
   tanque frío bajando, si hace falta, hasta 300 °C (mínimo del Hito 1). El lado agua no cambia:
   lo fija la turbina existente (no negociable), así que la forma de su curva es inevitable.
3. Turbina BP: η isentrópico seco de cada grupo escalado a 0,92 (valor inevitable de Wang et al.
   2012, doi:10.3390/en5061850, para turbinas de vapor). Se conservan la corrección de Baumann por
   humedad y la pérdida de escape de la última rueda: son física de la máquina existente.
Valores en supuestos.toml [exergia_evitable].
"""
from __future__ import annotations

from dataclasses import dataclass

from almacenamiento import generador_vapor as GV
from ciclo import carga as CG
from ciclo import condensador_planta as CP
from ciclo import exergia_planta as EP
from ciclo.turbina import eta_por_velocidad, expansion_baumann
from parametros import dato, supuesto
from propiedades import agua, sal_solar
from propiedades import exergia as X
from propiedades.agua import PropiedadError

K0 = 273.15


@dataclass
class Division:
    nombre: str
    condicion: str           # condición inevitable en palabras
    D: float                 # J por ciclo (real)
    P: float                 # J por ciclo (producto real)
    razon_UN: float          # (Ex_D/Ex_P) en condiciones inevitables

    @property
    def D_UN(self) -> float:
        return self.P * self.razon_UN

    @property
    def D_AV(self) -> float:
        return self.D - self.D_UN

    @property
    def frac_AV(self) -> float:
        return self.D_AV / self.D


def _resistencias(a: EP.AnalisisExergetico) -> Division:
    c = next(k for k in a.componentes if k.nombre == "Resistencias")
    eta_UN = supuesto("exergia_evitable", "eta_resistencia_UN")
    r = a.flujos["r_sal"]
    # Con η_UN: por cada J de calor a la sal entra 1/η_UN de electricidad y se gana r de exergía.
    razon = (1.0 / eta_UN - r) / r
    return Division("Resistencias", f"η = {eta_UN:.0%}, sal entre los mismos tanques", c.D, c.P, razon)


def T_fria_UN(pt, cfg, dT: float) -> float:
    """Tanque frío que da pinch dT, sin bajar de 300 °C (tanque frío mínimo adoptado en el Hito 1: las
    correlaciones de la sal solar no cubren 290-300 °C)."""
    lo = GV.T_sal_fria()
    hi = GV.T_sal_caliente() - 1.0
    if GV.perfil_de_punto(pt, cfg, T_fria=lo).dT_minimo >= dT:
        return lo
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if GV.perfil_de_punto(pt, cfg, T_fria=mid).dT_minimo >= dT:
            hi = mid
        else:
            lo = mid
    return hi


def _GV(a: EP.AnalisisExergetico, pt, cfg, em) -> Division:
    D = sum(c.D for c in a.componentes if c.grupo == "generador de vapor")
    P = sum(c.P for c in a.componentes if c.grupo == "generador de vapor")
    dT = supuesto("exergia_evitable", "dT_min_GV_UN_K")
    T_f = T_fria_UN(pt, cfg, dT)
    gv = GV.perfil_de_punto(pt, cfg, T_fria=T_f)
    T0 = em.T0
    F_UN = gv.m_sal * sal_solar.delta_ex(gv.T_fria, gv.T_caliente, T0)
    # Producto del agua por segundo (el lado agua no cambia con la sal).
    P_seg = P / a.ciclo.t_desc
    razon = (F_UN - P_seg) / P_seg
    return Division("Generador de vapor", f"ΔT_mín {dT:.0f} K, tanque frío {T_f - K0:.1f} °C".replace(".", ","), D, P, razon)


def _turbina_BP(a: EP.AnalisisExergetico, ref, pt, em) -> Division:
    c = next(k for k in a.componentes if k.nombre == "Turbina BP")
    eta_UN = supuesto("exergia_evitable", "eta_seco_turbina_UN")
    par = ref.par
    if par.modelo_BP == "efectivo":
        raise PropiedadError("T2.5 supone el modelo de Baumann en la BP (T1.4)")
    eta_dis = par.eta_seco_BP
    e, mg, p = pt.estados, pt.m_grupo, pt.p
    F_ = P_ = 0.0
    e_in = e["E4"]
    for g, clave in (("BP1", "E5"), ("BP2", "E6"), ("BP3", "E7")):
        eta_real = eta_por_velocidad(ref.eta0[g], ref.dhs0[g], pt.dhs_grupo[g], par.k_velocidad)
        e_out, _, _ = expansion_baumann(e_in, p[clave], eta_real * eta_UN / eta_dis, par.a_baumann)
        F_ += mg[g] * (X.fisica_agua(e_in, em) - X.fisica_agua(e_out, em))
        P_ += mg[g] * (e_in.h - e_out.h)
        e_in = e_out
    e_ELEP, _, _ = expansion_baumann(e_in, p["cond"], ref.eta0["BP4"] * eta_UN / eta_dis, par.a_baumann)
    V_an = par.escape.velocidad_anular(mg["BP4"], p["cond"], e_ELEP.humedad)
    EL = par.escape.perdida(V_an)
    e_esc = agua.desde_ph(p["cond"], par.escape.h_UEEP(e_ELEP.h, EL, e_ELEP.humedad))
    F_ += mg["BP4"] * (X.fisica_agua(e_in, em) - X.fisica_agua(e_esc, em))
    P_ += mg["BP4"] * (e_in.h - e_esc.h)
    return Division("Turbina BP", f"η seco {eta_UN:.2f} por grupo (Baumann y pérdida de escape se mantienen)".replace(".", ","),
                    c.D, c.P, (F_ - P_) / P_)


def dividir(ref, cond, a: EP.AnalisisExergetico | None = None,
            em: X.EstadoMuerto | None = None) -> list[Division]:
    em = em or X.EstadoMuerto.desde_parametros()
    a = a or EP.analizar(ref, cond, em=em)
    T_mar = dato("unidad", "agua_mar", "T_media_C") + K0
    pt = CP.resolver_con_mar(ref, cond, a.ciclo.m_frac, T_mar,
                             op=CG.operacion_reparto(a.ciclo.reparto)).turbina
    return [_resistencias(a), _GV(a, pt, ref.cfg, em), _turbina_BP(a, ref, pt, em)]


if __name__ == "__main__":
    ref, cond = EP.base()
    a = EP.analizar(ref, cond)
    for d in dividir(ref, cond, a):
        M = EP.J_POR_MWH
        print(f"{d.nombre:20s} D {d.D/M:8.1f} UN {d.D_UN/M:8.1f} AV {d.D_AV/M:7.1f} ({d.frac_AV:.1%})  "
              f"yD_AV {d.D_AV/a.E_carga:.4f}  {d.condicion}")
