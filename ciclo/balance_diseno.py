"""Balance térmico de diseño de Bocamina II (tarea T1.2, Hito 1).

Qué resuelve
------------
Reconstruye el balance del ciclo original en su punto de diseño a partir de los datos de placa
(Tabla 1) y de los supuestos declarados en parametros/supuestos.toml:

    caldera (vapor vivo + recalentamiento)
      -> turbina AP  [E1 a mitad del cuerpo]  -> escape AP = recalentamiento frío [E2]
      -> recalentador
      -> turbina MP  [E3]                     -> escape MP = cruce [E4, desaireador]
      -> turbina BP  [E5, E6, E7]             -> condensador
    tren: condensador -> BC -> CVS -> CBP7 -> CBP6 -> CBP5 -> DA -> BAA -> CAP3 -> CAP2 -> CAP1 -> caldera
    drenajes en cascada: CAP1 -> CAP2 -> CAP3 -> DA ;  CBP5 -> CBP6 -> CBP7 -> condensador

    BC  = bomba de condensado        BAA = bomba de agua de alimentación
    CVS = condensador de vapor de sellos (recibe la fuga de sellos del cuerpo AP)
    CAPi / CBPi = calentadores cerrados de alta / baja presión;  DA = desaireador (abierto)

Por qué se resuelve así
-----------------------
1. Las presiones de extracción NO se eligen directamente: se eligen las temperaturas de salida del
   agua en cada calentador (el "reparto" del calentamiento) y de ellas sale la presión de carcasa
   con el TTD (T_sat(p_carcasa) = T_salida + TTD), y la de extracción en la turbina sumando la caída
   de presión de la tubería. Así cada calentador cumple su TTD por construcción.
2. Dos calentadores quedan fijados por los datos y no por el reparto:
   - CAP1 debe entregar el agua a 252 °C (Tabla 1): eso fija E1 dentro del cuerpo AP.
   - CAP2 se alimenta del recalentamiento frío (3,4 MPa): eso fija su temperatura de salida.
   El reparto libre es el de los otros seis calentadores (CBP7, CBP6, CBP5, DA, CAP3 y CAP2, este
   último solo en su temperatura de entrada).
3. Con los estados fijados, las fracciones de extracción salen de balances de energía calentador a
   calentador, desde CAP1 hacia abajo (los drenajes en cascada hacen el sistema triangular).
   Lo único circular es el CVS: calienta el condensado antes del CBP7 y su calentamiento depende del
   caudal de condensado, que depende de las extracciones. Se resuelve por punto fijo (converge en
   pocas iteraciones porque el CVS mueve el condensado menos de 1 K).
4. Todo se calcula por kg de vapor vivo; el caudal real sale al final de la potencia bruta (350 MW).

Convenciones: SI estricto (Pa, K, J/kg). Sin números mágicos: los datos vienen de los .toml.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from parametros import dato, supuesto
from propiedades import agua
from propiedades.agua import Estado, PropiedadError

SEGUNDOS_POR_HORA = 3600.0  # conversión de J/J a kJ/kWh: HR[kJ/kWh] = 3600 * Q/P

# Orden de los calentadores con reparto libre, de menor a mayor temperatura.
NOMBRES_REPARTO = ("CBP7", "CBP6", "CBP5", "DA", "CAP3", "CAP2")
REPARTO_EQUITATIVO = tuple(1.0 / len(NOMBRES_REPARTO) for _ in NOMBRES_REPARTO)


# ---------------------------------------------------------------------------
# Configuración: datos del enunciado + supuestos. Todo en SI.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Configuracion:
    P_bruta: float            # W, potencia bruta en bornes del generador
    p_vivo: float             # Pa
    T_vivo: float             # K
    p_rh_frio: float          # Pa, escape AP = entrada al recalentador
    T_rh: float               # K
    p_cond: float             # Pa
    T_agua_alim: float        # K, salida de CAP1
    consumos_frac: float      # consumos propios / potencia bruta
    eta_caldera: float
    dp_rh_frac: float
    eta_gen: float
    eta_AP: float
    eta_MP: float
    eta_BP: float
    f_sellos: float           # fuga de sellos AP / vapor vivo
    frac_sellos_CVS: float    # parte de esa fuga que va al CVS; el resto entra al cruce MP-BP
    TTD_AP: float             # K
    TTD_BP: float             # K
    DCA: float                # K
    dp_ext_frac: float
    p_BAA: float              # Pa
    p_BC: float               # Pa
    eta_BAA: float
    eta_BC: float
    BAA_por_turbina: bool     # True: la BAA la mueve una turbina propia (vapor de E4), fuera del 6 %
    eta_s_TBAA: float         # rendimiento isentrópico de la turbina de la BAA
    eta_mec_TBAA: float       # rendimiento mecánico eje turbina -> bomba

    @classmethod
    def desde_parametros(cls) -> "Configuracion":
        """Lee todos los valores de parametros/*.toml y los convierte a SI."""
        d = lambda clave: dato("unidad", "diseno", clave)  # noqa: E731
        return cls(
            P_bruta=d("potencia_bruta_MW") * 1e6,
            p_vivo=d("p_vapor_vivo_MPa") * 1e6,
            T_vivo=agua.unidades.K(d("T_vapor_vivo_C")),
            p_rh_frio=d("p_recalentamiento_frio_MPa") * 1e6,
            T_rh=agua.unidades.K(d("T_recalentado_C")),
            # 5 kPa de la Tabla 1, leído como supuesto: T1.3 lo confirmó con la hipótesis A (03/12/2026).
            p_cond=supuesto("condensador_provisional", "p_kPa") * 1e3,
            T_agua_alim=agua.unidades.K(d("T_agua_alimentacion_C")),
            consumos_frac=d("consumos_propios_frac"),
            eta_caldera=eta_caldera_PCS(),
            dp_rh_frac=supuesto("caldera", "dp_recalentador_frac"),
            eta_gen=supuesto("generador", "eta"),
            eta_AP=supuesto("turbina_diseno", "eta_s_AP"),
            eta_MP=supuesto("turbina_diseno", "eta_s_MP"),
            eta_BP=supuesto("turbina_diseno", "eta_s_BP"),
            f_sellos=supuesto("turbina_diseno", "f_fuga_sellos_AP"),
            frac_sellos_CVS=supuesto("turbina_diseno", "frac_fuga_sellos_a_CVS"),
            TTD_AP=supuesto("calentadores", "TTD_AP_K"),
            TTD_BP=supuesto("calentadores", "TTD_BP_K"),
            DCA=supuesto("calentadores", "DCA_K"),
            dp_ext_frac=supuesto("calentadores", "dp_extraccion_frac"),
            p_BAA=supuesto("bombas", "p_descarga_BAA_MPa") * 1e6,
            p_BC=supuesto("bombas", "p_descarga_BC_MPa") * 1e6,
            eta_BAA=supuesto("bombas", "eta_BAA"),
            eta_BC=supuesto("bombas", "eta_BC"),
            BAA_por_turbina=bool(supuesto("bombas", "BAA_por_turbina")),
            eta_s_TBAA=supuesto("bombas", "eta_s_TBAA"),
            eta_mec_TBAA=supuesto("bombas", "eta_mec_TBAA"),
        )

    def con(self, **cambios) -> "Configuracion":
        """Copia con algunos valores cambiados (para sensibilidades)."""
        return replace(self, **cambios)


def razon_PCI_PCS() -> float:
    """PCI/PCS del carbón declarado.

    Física: el PCS cuenta el calor de condensación del agua que hay en los gases; el PCI no. Esa agua
    viene de la humedad del carbón (M) y de quemar su hidrógeno (2 H2 + O2 -> 2 H2O: 1 kg de H forma
    18/2 = 9 kg de agua). Por kg de carbón:
        PCS - PCI = h_fg(25 °C) · (9·H + M)
    h_fg se toma de CoolProp a 25 °C (temperatura de referencia de los poderes caloríficos).
    """
    H = supuesto("caldera", "H_carbon_frac")
    M = supuesto("caldera", "M_carbon_frac")
    PCS = supuesto("caldera", "PCS_carbon_MJ_kg") * 1e6
    T_ref = agua.unidades.K(25.0)
    h_fg = agua.desde_Tx(T_ref, 1.0).h - agua.desde_Tx(T_ref, 0.0).h
    MASA_AGUA_POR_MASA_H = 9.0  # estequiometría: 18 g de H2O por 2 g de H
    return 1.0 - h_fg * (MASA_AGUA_POR_MASA_H * H + M) / PCS


def eta_caldera_PCS() -> float:
    """Rendimiento de caldera en base PCS, porque el heat rate garantizado está en base PCS.

    η_PCS · PCS = η_PCI · PCI  (el calor útil es el mismo; solo cambia contra qué se divide)
    """
    return supuesto("caldera", "eta_PCI") * razon_PCI_PCS()


# ---------------------------------------------------------------------------
# Resultado
# ---------------------------------------------------------------------------
@dataclass
class Calentador:
    nombre: str
    extraccion: str          # E1..E7
    p_ext: float             # Pa, en la turbina
    p_carcasa: float         # Pa
    T_ent: float             # K, agua
    T_sal: float             # K, agua
    T_dren: float | None     # K, salida de drenaje (None en el DA)
    y: float                 # kg extraídos / kg vapor vivo
    Q_por_kg: float          # J por kg de vapor vivo entregados al agua


@dataclass
class Resultado:
    cfg: Configuracion
    reparto: tuple[float, ...]
    calentadores: list[Calentador]
    estados: dict[str, Estado]
    w_turbina: float          # J/kg vv, trabajo en el eje
    w_bombas: float           # J/kg vv
    q_caldera: float          # J/kg vv
    q_condensador: float      # J/kg vv
    m_vivo: float             # kg/s
    m_cond_vapor: float       # kg/s de vapor de escape BP al condensador
    P_neta: float             # W
    Q_combustible: float      # W
    heat_rate: float          # J/J (adimensional). En kJ/kWh: * 3600
    eta_ciclo: float          # (W_turbina·eta_gen) / Q_caldera
    iteraciones_cvs: int
    error_balance: float      # residuo relativo del balance global de energía
    avisos: list[str] = field(default_factory=list)
    y_TBAA: float = 0.0       # vapor a la turbina de la BAA, kg/kg vv

    @property
    def heat_rate_kJ_kWh(self) -> float:
        return self.heat_rate * SEGUNDOS_POR_HORA

    @property
    def humedad_escape(self) -> float:
        return self.estados["escape_BP"].humedad

    @property
    def V_escape(self) -> float:
        """Flujo volumétrico de escape BP de diseño, m3/s (referencia de los límites 35-115 %)."""
        return self.m_cond_vapor * self.estados["escape_BP"].v


# ---------------------------------------------------------------------------
# Piezas físicas
# ---------------------------------------------------------------------------
def _liquido(p: float, T: float) -> Estado:
    """Líquido comprimido. Si T cae justo en saturación por redondeo, se toma líquido saturado."""
    if T >= agua.T_sat(p) - 1e-6:
        return agua.desde_px(p, 0.0)
    return agua.desde_pT(p, T)


def _p_carcasa_por_TTD(T_sal: float, TTD: float) -> float:
    """Presión de carcasa tal que T_sat(p) = T_sal + TTD (definición de TTD)."""
    return agua.p_sat(T_sal + TTD)


def _T_sal_por_carcasa(p_carcasa: float, TTD: float) -> float:
    return agua.T_sat(p_carcasa) - TTD


def resolver(cfg: Configuracion | None = None,
             reparto: tuple[float, ...] = REPARTO_EQUITATIVO,
             tol_cvs: float = 1e-6, max_iter: int = 50) -> Resultado:
    """Resuelve el balance de diseño para un reparto dado del calentamiento.

    reparto: 6 pesos positivos (se normalizan) para (CBP7, CBP6, CBP5, DA, CAP3, CAP2). Cada peso
    es la fracción del aumento de entalpía de líquido saturado h_f(T) entre la salida del CVS y la
    salida de CAP2 que hace ese calentador. Pesos iguales = criterio clásico de reparto equitativo.
    El aumento de la BAA no se cuenta en el reparto (es trabajo, no extracción).
    """
    cfg = cfg or Configuracion.desde_parametros()
    if len(reparto) != len(NOMBRES_REPARTO) or min(reparto) <= 0:
        raise ValueError(f"reparto debe tener {len(NOMBRES_REPARTO)} pesos positivos: {reparto}")
    suma = sum(reparto)
    w = [r / suma for r in reparto]
    avisos: list[str] = []
    k = 1.0 - cfg.dp_ext_frac  # p_carcasa = k * p_extraccion

    # --- Turbina: estados fijos por los datos ---------------------------------------------
    e_vivo = agua.desde_pT(cfg.p_vivo, cfg.T_vivo)
    p_rh_cal = cfg.p_rh_frio * (1.0 - cfg.dp_rh_frac)
    e_rh = agua.desde_pT(p_rh_cal, cfg.T_rh)

    # CAP1: su salida es el agua de alimentación de diseño -> fija la carcasa y E1.
    p_car1 = _p_carcasa_por_TTD(cfg.T_agua_alim, cfg.TTD_AP)
    p_E1 = p_car1 / k
    if not (cfg.p_rh_frio < p_E1 < cfg.p_vivo):
        raise PropiedadError(f"E1 = {p_E1/1e6:.3f} MPa no cae dentro del cuerpo AP")
    e_E1, _ = agua.expansion(e_vivo, p_E1, cfg.eta_AP)
    e_crh, _ = agua.expansion(e_E1, cfg.p_rh_frio, cfg.eta_AP)  # escape AP = E2

    # CAP2: alimentado desde el recalentamiento frío -> su salida queda fija.
    p_car2 = cfg.p_rh_frio * k
    T_sal2 = _T_sal_por_carcasa(p_car2, cfg.TTD_AP)

    # --- Condensado al pie del condensador y bomba de condensado ------------------------------
    e_pozo = agua.desde_px(cfg.p_cond, 0.0)      # líquido saturado, sin subenfriamiento (supuesto)
    e_BC, w_BC = agua.bombeo(e_pozo, cfg.p_BC, cfg.eta_BC)

    # --- Punto fijo sobre el CVS ---------------------------------------------------------------
    T_cvs = e_BC.T
    it = 0
    for it in range(1, max_iter + 1):
        # Reparto: salidas de los 6 calentadores libres, equiespaciadas en h_f(T).
        hf0 = agua.desde_Tx(T_cvs, 0.0).h
        hf6 = agua.desde_Tx(T_sal2, 0.0).h
        T_sal = []
        acum = 0.0
        for wi in w[:-1]:
            acum += wi
            T_sal.append(_T_de_hf(hf0 + acum * (hf6 - hf0)))
        T7, T6, T5, T_DA, T3 = T_sal

        # Presiones de carcasa y de extracción
        p_car7 = _p_carcasa_por_TTD(T7, cfg.TTD_BP)
        p_car6 = _p_carcasa_por_TTD(T6, cfg.TTD_BP)
        p_car5 = _p_carcasa_por_TTD(T5, cfg.TTD_BP)
        p_DA = agua.p_sat(T_DA)
        p_car3 = _p_carcasa_por_TTD(T3, cfg.TTD_AP)
        p_E = {"E1": p_E1, "E2": cfg.p_rh_frio, "E3": p_car3 / k, "E4": p_DA / k,
               "E5": p_car5 / k, "E6": p_car6 / k, "E7": p_car7 / k}
        orden = [p_rh_cal, p_E["E3"], p_E["E4"], p_E["E5"], p_E["E6"], p_E["E7"], cfg.p_cond]
        if any(a <= b for a, b in zip(orden, orden[1:])):
            raise PropiedadError("Presiones de extracción no decrecientes a lo largo de la turbina: "
                                 + ", ".join(f"{p/1e6:.4g}" for p in orden) + " MPa")
        if p_DA >= cfg.p_BC:
            raise PropiedadError("La bomba de condensado no alcanza la presión del desaireador")

        # Línea de agua: DA -> BAA -> CAP3 -> CAP2 -> CAP1
        e_DA = agua.desde_px(p_DA, 0.0)
        e_BAA, w_BAA = agua.bombeo(e_DA, cfg.p_BAA, cfg.eta_BAA)
        a3_in, a3_out = e_BAA, _liquido(cfg.p_BAA, T3)
        a2_out = _liquido(cfg.p_BAA, T_sal2)
        a1_out = _liquido(cfg.p_BAA, cfg.T_agua_alim)

        # Drenajes de CAP: T = T_entrada_agua + DCA, líquido a presión de carcasa.
        d1 = _liquido(p_car1, a2_out.T + cfg.DCA)
        d2 = _liquido(p_car2, a3_out.T + cfg.DCA)
        d3 = _liquido(p_car3, a3_in.T + cfg.DCA)

        # Expansión MP por secciones, con el rendimiento del cuerpo en cada sección.
        e_E3, _ = agua.expansion(e_rh, p_E["E3"], cfg.eta_MP)
        e_escMP, _ = agua.expansion(e_E3, p_E["E4"], cfg.eta_MP)

        # Balances CAP1, CAP2, CAP3 (por kg de vapor vivo; agua de alimentación = 1 kg)
        y1 = (a1_out.h - a2_out.h) / (e_E1.h - d1.h)
        y2 = ((a2_out.h - a3_out.h) - y1 * (d1.h - d2.h)) / (e_crh.h - d2.h)
        y3 = ((a3_out.h - a3_in.h) - (y1 + y2) * (d2.h - d3.h)) / (e_E3.h - d3.h)
        m_rh = 1.0 - cfg.f_sellos - y1 - y2

        # Cruce MP-BP: el escape MP se mezcla con la parte de la fuga de sellos que no va al CVS.
        # La fuga sale del vapor vivo por estrangulamiento (isentálpico), así que llega con h_vivo.
        # De este vapor mezclado se toma E4 (desaireador) y entra el cuerpo BP.
        f_cruce = cfg.f_sellos * (1.0 - cfg.frac_sellos_CVS)
        m_escMP = m_rh - y3
        _, e_E4 = agua.mezcla_adiabatica([(m_escMP, e_escMP), (f_cruce, e_vivo)], p_E["E4"]) \
            if f_cruce > 0 else (m_escMP, e_escMP)

        # Expansión BP por secciones
        e_E5, _ = agua.expansion(e_E4, p_E["E5"], cfg.eta_BP)
        e_E6, _ = agua.expansion(e_E5, p_E["E6"], cfg.eta_BP)
        e_E7, _ = agua.expansion(e_E6, p_E["E7"], cfg.eta_BP)
        e_esc, _ = agua.expansion(e_E7, cfg.p_cond, cfg.eta_BP)
        h_ext = {"E1": e_E1.h, "E2": e_crh.h, "E3": e_E3.h, "E4": e_E4.h,
                 "E5": e_E5.h, "E6": e_E6.h, "E7": e_E7.h}

        # Línea de condensado: CVS -> CBP7 -> CBP6 -> CBP5 -> DA
        c7_in = _liquido(cfg.p_BC, T_cvs)
        c7_out, c6_out, c5_out = (_liquido(cfg.p_BC, T) for T in (T7, T6, T5))
        # Desaireador (mezcla): y4*h_E4 + (y1+y2+y3)*h_d3 + m_c*h_c5 = 1*h_DA, con m_c = 1-y1-y2-y3-y4
        yAP = y1 + y2 + y3
        y4 = (e_DA.h - yAP * d3.h - (1.0 - yAP) * c5_out.h) / (h_ext["E4"] - c5_out.h)
        m_c = 1.0 - yAP - y4

        d5 = _liquido(p_car5, c6_out.T + cfg.DCA)
        d6 = _liquido(p_car6, c7_out.T + cfg.DCA)
        d7 = _liquido(p_car7, c7_in.T + cfg.DCA)
        y5 = m_c * (c5_out.h - c6_out.h) / (h_ext["E5"] - d5.h)
        y6 = (m_c * (c6_out.h - c7_out.h) - y5 * (d5.h - d6.h)) / (h_ext["E6"] - d6.h)
        y7 = (m_c * (c7_out.h - c7_in.h) - (y5 + y6) * (d6.h - d7.h)) / (h_ext["E7"] - d7.h)

        # CVS: la fuga de sellos (entalpía de vapor vivo, la válvula es isentálpica) condensa y su
        # drenaje sale a T_entrada_condensado + DCA hacia el condensador.
        d_cvs = _liquido(_p_cvs(e_BC.T, cfg), e_BC.T + cfg.DCA)
        f_cvs = cfg.f_sellos * cfg.frac_sellos_CVS
        h_cvs_sal = e_BC.h + f_cvs * (e_vivo.h - d_cvs.h) / m_c
        T_cvs_nuevo = agua.desde_ph(cfg.p_BC, h_cvs_sal).T
        if abs(T_cvs_nuevo - T_cvs) < tol_cvs:
            T_cvs = T_cvs_nuevo
            break
        T_cvs = T_cvs_nuevo
    else:
        raise PropiedadError(f"El punto fijo del CVS no convergió en {max_iter} iteraciones")

    y = {"E1": y1, "E2": y2, "E3": y3, "E4": y4, "E5": y5, "E6": y6, "E7": y7}
    if min(y.values()) <= 0:
        raise PropiedadError(f"Fracción de extracción no positiva: {y}")

    # --- Trabajo de turbina por kg de vapor vivo (caudal de cada sección × salto) ------------------
    w_t = (1.0 - cfg.f_sellos) * (e_vivo.h - e_E1.h)
    w_t += (1.0 - cfg.f_sellos - y1) * (e_E1.h - e_crh.h)
    w_t += m_rh * (e_rh.h - e_E3.h)
    w_t += m_escMP * (e_E3.h - e_escMP.h)
    # Turbina de la BAA (TBAA): si la bomba de alimentación se mueve con vapor, ese vapor se toma
    # del cruce MP-BP (E4, la misma presión del desaireador, disposición habitual) y se expande
    # hasta el condensador principal. Su trabajo NO sale del generador: la bomba deja de ser un
    # consumo eléctrico, pero ese vapor ya no pasa por el cuerpo BP. Por eso el 6 % de consumos
    # propios (dato) se interpreta SIN la BAA cuando BAA_por_turbina = True.
    if cfg.BAA_por_turbina:
        e_TBAA, dh_TBAA = agua.expansion(e_E4, cfg.p_cond, cfg.eta_s_TBAA)
        y_TBAA = w_BAA / (cfg.eta_mec_TBAA * dh_TBAA)
    else:
        e_TBAA, y_TBAA = e_esc, 0.0
    m = m_escMP + f_cruce - y4 - y_TBAA            # caudal que entra al cuerpo BP
    for a, b, ext in ((e_E4, e_E5, "E5"), (e_E5, e_E6, "E6"), (e_E6, e_E7, "E7")):
        w_t += m * (a.h - b.h)
        m -= y[ext]
    w_t += m * (e_E7.h - e_esc.h)
    m_esc = m  # vapor de escape BP por kg de vapor vivo

    w_b = m_c * w_BC + 1.0 * w_BAA
    q_cald = (e_vivo.h - a1_out.h) + m_rh * (e_rh.h - e_crh.h)

    # Condensador: escape BP + drenaje CBP7 + drenaje CVS -> líquido saturado en el pozo.
    q_cond = (m_esc * (e_esc.h - e_pozo.h) + (y5 + y6 + y7) * (d7.h - e_pozo.h)
              + f_cvs * (d_cvs.h - e_pozo.h) + y_TBAA * (e_TBAA.h - e_pozo.h))
    # Balance global del ciclo (volumen de control: todo menos caldera y condensador como fronteras)
    # Balance del fluido: entra calor de caldera + trabajo de bombas al agua; sale trabajo extraído
    # del vapor (turbina principal + TBAA) + calor al condensador. La pérdida mecánica de la TBAA
    # ocurre fuera del fluido (w_BAA = eta_mec · w_TBAA), así que no aparece aquí.
    w_TBAA = y_TBAA * (e_E4.h - e_TBAA.h)
    err = (q_cald + w_b - w_t - w_TBAA - q_cond) / q_cald

    # --- Escala a potencia y heat rate -----------------------------------------------------------
    m_vivo = cfg.P_bruta / (cfg.eta_gen * w_t)
    # Consumos propios: 6 % de la bruta (dato). Con BAA eléctrica la bomba está dentro de ese 6 %;
    # con BAA por turbina el 6 % es el resto de auxiliares (supuesto declarado).
    P_neta = cfg.P_bruta * (1.0 - cfg.consumos_frac)
    Q_comb = m_vivo * q_cald / cfg.eta_caldera
    hr = Q_comb / P_neta

    # --- Verificaciones físicas (avisos, no errores) -----------------------------------------------
    if e_esc.humedad > dato("unidad", "restricciones", "humedad_escape_max"):
        avisos.append(f"Humedad de escape {e_esc.humedad:.3f} supera el límite")
    for nombre, e, p_car, TTD in (("CAP1", e_E1, p_car1, cfg.TTD_AP), ("CAP2", e_crh, p_car2, cfg.TTD_AP),
                                  ("CAP3", e_E3, p_car3, cfg.TTD_AP)):
        if TTD < 0 and e.T <= agua.T_sat(p_car):
            avisos.append(f"{nombre}: TTD negativo sin vapor sobrecalentado para desobrecalentar")

    estados = {"vivo": e_vivo, "E1": e_E1, "rh_frio": e_crh, "rh_caliente": e_rh, "E3": e_E3, "escape_MP": e_escMP,
               "E4": e_E4, "E5": e_E5, "E6": e_E6, "E7": e_E7, "escape_BP": e_esc, "pozo": e_pozo,
               "salida_BC": e_BC, "salida_CVS": c7_in, "salida_DA": e_DA, "salida_BAA": e_BAA, "agua_alimentacion": a1_out,
               "escape_TBAA": e_TBAA}
    cal = [
        Calentador("CAP1", "E1", p_E["E1"], p_car1, a2_out.T, a1_out.T, d1.T, y1, a1_out.h - a2_out.h),
        Calentador("CAP2", "E2", p_E["E2"], p_car2, a3_out.T, a2_out.T, d2.T, y2, a2_out.h - a3_out.h),
        Calentador("CAP3", "E3", p_E["E3"], p_car3, a3_in.T, a3_out.T, d3.T, y3, a3_out.h - a3_in.h),
        Calentador("DA", "E4", p_E["E4"], p_DA, c5_out.T, e_DA.T, None, y4, e_DA.h - c5_out.h),
        Calentador("CBP5", "E5", p_E["E5"], p_car5, c6_out.T, c5_out.T, d5.T, y5, m_c * (c5_out.h - c6_out.h)),
        Calentador("CBP6", "E6", p_E["E6"], p_car6, c7_out.T, c6_out.T, d6.T, y6, m_c * (c6_out.h - c7_out.h)),
        Calentador("CBP7", "E7", p_E["E7"], p_car7, c7_in.T, c7_out.T, d7.T, y7, m_c * (c7_out.h - c7_in.h)),
    ]
    return Resultado(cfg=cfg, reparto=tuple(w), calentadores=cal, estados=estados, w_turbina=w_t,
                     w_bombas=w_b, q_caldera=q_cald, q_condensador=q_cond, m_vivo=m_vivo,
                     m_cond_vapor=m_vivo * m_esc, P_neta=P_neta, Q_combustible=Q_comb, heat_rate=hr,
                     eta_ciclo=cfg.eta_gen * w_t / q_cald, iteraciones_cvs=it, error_balance=err,
                     avisos=avisos, y_TBAA=y_TBAA)


def _T_de_hf(hf: float) -> float:
    """Temperatura de saturación cuyo líquido saturado tiene entalpía hf (inversa de h_f(T))."""
    lo, hi = 273.16 + 1e-6, 640.0
    for _ in range(80):  # bisección: h_f(T) es monótona creciente bajo el punto crítico
        mid = 0.5 * (lo + hi)
        if agua.desde_Tx(mid, 0.0).h < hf:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _p_cvs(T_cond: float, cfg: Configuracion) -> float:
    """Presión de la carcasa del CVS: la de saturación del drenaje (T_condensado + DCA)."""
    return agua.p_sat(T_cond + cfg.DCA)


# ---------------------------------------------------------------------------
# Cierre contra el heat rate garantizado
# ---------------------------------------------------------------------------
# Por qué hace falta elegir UN parámetro de calibración:
# El dato a reproducir es un solo número (9600 kJ/kWh) y las incógnitas son muchas (rendimiento de
# caldera, rendimientos de turbina, reparto de extracciones...). Es un problema inverso
# indeterminado: hay que fijar todo lo demás con literatura y declarar cuál parámetro se infiere.
# El reparto es un mando débil: cerca del reparto equitativo el heat rate tiene un mínimo plano
# (ver figura de sensibilidad), así que solo puede subir el heat rate, y poco.

def heat_rate_objetivo() -> float:
    """Heat rate neto garantizado, adimensional (J/J)."""
    return dato("unidad", "diseno", "heat_rate_neto_kJ_kWh") / SEGUNDOS_POR_HORA


def cumple_cierre(r: Resultado, tol: float = 0.01) -> bool:
    """Criterio de cierre del enunciado (T1.2): |HR/HR_garantizado - 1| <= 1 %."""
    return abs(r.heat_rate / heat_rate_objetivo() - 1.0) <= tol


def reparto_inclinado(t: float) -> tuple[float, ...]:
    """Familia de repartos de un parámetro: pesos w_i ∝ exp(t·i), i = 0 (CBP7) ... 5 (CAP2).

    t = 0 es el reparto equitativo; t > 0 carga más calentamiento en los calentadores calientes
    (extracciones de mayor presión); t < 0 en los fríos. Un parámetro basta para buscar el cierre y
    mantiene el reparto suave, que es lo físicamente razonable para una turbina diseñada como un todo.
    """
    import math
    return tuple(math.exp(t * i) for i in range(len(NOMBRES_REPARTO)))


def _biseccion(f, a: float, b: float, tol: float = 1e-7, max_iter: int = 100) -> float:
    fa, fb = f(a), f(b)
    if fa * fb > 0:
        raise PropiedadError(f"El cierre no tiene solución en [{a}, {b}]: residuo {fa:+.4g} y {fb:+.4g}")
    for _ in range(max_iter):
        c = 0.5 * (a + b)
        fc = f(c)
        if abs(b - a) < tol or fc == 0:
            return c
        if fa * fc < 0:
            b, fb = c, fc
        else:
            a, fa = c, fc
    return 0.5 * (a + b)


def calibrar(cfg: Configuracion | None = None, mando: str = "eta_caldera",
             reparto: tuple[float, ...] = REPARTO_EQUITATIVO) -> tuple[Resultado, float]:
    """Ajusta UN parámetro para reproducir exactamente el heat rate garantizado.

    mando:
      "eta_caldera"  -> infiere el rendimiento de caldera. Es exacto en una línea porque HR ∝ 1/η_cald.
      "reparto"      -> busca t en reparto_inclinado(t) con η_caldera fijo. Puede no tener solución.
      "eta_BP"       -> infiere el η_s efectivo del cuerpo BP (incluye pérdida de escape).
      "eta_turbina"  -> multiplica η_AP, η_MP y η_BP por un mismo factor.
    Devuelve (resultado calibrado, valor del parámetro ajustado).
    """
    cfg = cfg or Configuracion.desde_parametros()
    hr0 = heat_rate_objetivo()
    if mando == "eta_caldera":
        r = resolver(cfg, reparto)
        eta = cfg.eta_caldera * r.heat_rate / hr0
        return resolver(cfg.con(eta_caldera=eta), reparto), eta
    if mando == "reparto":
        f = lambda t: resolver(cfg, reparto_inclinado(t)).heat_rate / hr0 - 1.0  # noqa: E731
        t = _biseccion(f, 0.0, 0.6) if f(0.0) < 0 else _biseccion(f, -0.6, 0.0)
        return resolver(cfg, reparto_inclinado(t)), t
    if mando == "eta_BP":
        # η_s BP EFECTIVO: agrupa el rendimiento de las etapas BP, la humedad y la pérdida de escape
        # (energía cinética v²/2 del vapor que sale de la última rueda). Es el componente con mayor
        # incertidumbre de la turbina y el que el modelo representaba de forma más optimista.
        f = lambda e: resolver(cfg.con(eta_BP=e), reparto).heat_rate / hr0 - 1.0  # noqa: E731
        e = _biseccion(f, 0.70, 0.95)
        return resolver(cfg.con(eta_BP=e), reparto), e
    if mando == "eta_turbina":
        def con_factor(k):
            return cfg.con(eta_AP=cfg.eta_AP * k, eta_MP=cfg.eta_MP * k, eta_BP=cfg.eta_BP * k)
        f = lambda k: resolver(con_factor(k), reparto).heat_rate / hr0 - 1.0  # noqa: E731
        k = _biseccion(f, 0.85, min(1.0 / max(cfg.eta_AP, cfg.eta_MP, cfg.eta_BP), 1.10))
        return resolver(con_factor(k), reparto), k
    raise ValueError(f"mando desconocido: {mando}")
