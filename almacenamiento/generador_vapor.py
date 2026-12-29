"""Generador de vapor de descarga sal solar -> agua (tarea T2.1, Hito 2): perfil T-Q y pinch.

Por qué este módulo existe (la tensión central del Consorcio A)
---------------------------------------------------------------
Con resistencias la sal llega a 565 °C, así que la temperatura MÁXIMA no es el problema: hay 27 K
entre 565 °C y 538 °C. El problema está en la FORMA de las curvas. La sal entrega su calor con
temperatura casi lineal (cp casi constante) entre 565 °C y el tanque frío; el agua, en cambio,
absorbe una gran parte de su calor a temperatura constante al hervir (T_sat = 352 °C a 16,7 MPa).
Si toda la sal enfría de 565 a 300 °C, la temperatura de la sal en el punto donde el agua empieza
a hervir queda fijada por la fracción de calor que se lleva el economizador:

    T_sal(pinch) ≈ T_fría + (T_caliente - T_fría) · Q_eco / Q_total

y tiene que superar T_sat + ΔT_mín. A 16,7 MPa el economizador (252 -> 352 °C) se lleva solo
~20 % del calor, así que la sal llega al pinch a ~350 °C: bajo la saturación. "No entrega
cómodamente 538 °C" significa, para nosotros, que el evaporador no cierra.

Qué palancas mueven el pinch (lectura directa de la ecuación de arriba):
- Bajar la presión de admisión: baja T_sat (la palanca más fuerte).
- Bajar T de vapor vivo o de recalentado: baja Q_total, sube la fracción del economizador.
- Agua de alimentación más fría (desconectar CAP1): sube Q_eco.
- Subir T del tanque frío: sube toda la curva de la sal, a costa de más inventario.

Configuración modelada (supuesto declarado, la usual en centrales de torre; Zavoico 2001)
-----------------------------------------------------------------------------------------
    sal caliente --> [sobrecalentador || recalentador] --> mezcla --> evaporador --> economizador --> tanque frío
El sobrecalentador y el recalentador reciben sal en paralelo, repartida para que ambas ramas salgan
a la misma temperatura (sin pérdida de mezcla). Todos los equipos son a contracorriente.
El evaporador hierve a p_domo = p_caldera·(1 + dp_SH): la caída de presión del sobrecalentador
sube la saturación (supuestos.toml [generador_vapor_sal]).

Arreglo "dividido" (T3.2, Hito 3)
---------------------------------
En el arreglo anterior ("serie") el recalentador toma sal solo por encima del evaporador, pero su vapor
entra a ~313 °C, más frío que la saturación (~356 °C en el domo). Ese primer tramo no necesita sal tan
caliente. Si se calienta con la sal que ya pasó por el evaporador, le quita calor a la zona de arriba,
la sal llega más caliente al evaporador y el pinch se abre sin tocar el tanque frío:

    sal --> [sobrecalentador || recalentador caliente] --> evaporador
        --> [economizador caliente || recalentador frío] --> economizador frío --> tanque frío

Los cortes no son parámetros libres: el recalentador se corta en T_sat (donde empieza el evaporador) y
el economizador en la T de entrada del vapor recalentado frío (donde esa corriente aparece). Así cada
equipo recibe la sal que le tocaría en las curvas compuestas. El vapor recalentado se calcula a la
presión de salida en todo el recorrido, igual que en el arreglo en serie: su entrada queda ~4 K más fría
que la real, en un punto donde sobran más de 10 K sobre el pinch.

Convenciones: SI estricto (K, Pa, J/kg, W). Las propiedades de la sal salen de propiedades/sal_solar
(Zavoico 2001, 300-600 °C); fuera de ese rango se lanza PropiedadError, no se extrapola.
"""
from __future__ import annotations

from dataclasses import dataclass

from parametros import dato, supuesto
from propiedades import agua, sal_solar
from propiedades.agua import Estado, PropiedadError

K0 = 273.15  # solo para convertir los °C de los .toml
ARREGLOS = ("serie", "dividido")
N_PUNTOS = 40  # puntos por sección para buscar el pinch interno (las curvas del agua no son rectas)


def T_sal_caliente() -> float:
    """Tanque caliente [K]: el máximo del rango de uso de la Tabla 2 (supuesto declarado)."""
    return supuesto("generador_vapor_sal", "T_tanque_caliente_C") + K0


def T_sal_fria() -> float:
    """Tanque frío [K] (supuesto del Hito 1, [sal_solar] T_tanque_frio_C)."""
    return supuesto("sal_solar", "T_tanque_frio_C") + K0


def dT_min() -> float:
    """Diferencia mínima de temperatura sal-agua admisible en cualquier punto [K]."""
    return supuesto("generador_vapor_sal", "dT_min_K")


def T_sal_desde_dh(T_ref: float, dh: float) -> float:
    """T de la sal tal que h(T) - h(T_ref) = dh (cp lineal: se invierte por bisección)."""
    lo, hi = sal_solar.rango()
    f = lambda T: sal_solar.delta_h(T_ref, T) - dh  # noqa: E731
    if f(lo) > 0 or f(hi) < 0:
        raise PropiedadError(f"La sal tendría que salir del rango de Zavoico (Δh = {dh / 1e3:.1f} kJ/kg "
                             f"desde {T_ref - K0:.1f} °C)")
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if f(mid) > 0:
            hi = mid
        else:
            lo = mid
        if hi - lo < 1e-9:
            break
    return 0.5 * (lo + hi)


@dataclass
class Seccion:
    nombre: str
    Q: float                 # W
    T_agua_ent: float        # K
    T_agua_sal: float        # K
    T_sal_ent: float         # K (lado caliente)
    T_sal_sal: float         # K
    dT_min: float            # K, mínimo dentro de la sección
    perfil: list[tuple[float, float, float]]   # (Q acumulado desde el agua fría [W], T_agua, T_sal)


@dataclass
class PerfilGV:
    m_vapor: float           # kg/s
    m_rh: float              # kg/s
    m_sal: float             # kg/s
    T_caliente: float        # K
    T_fria: float            # K
    p_domo: float            # Pa
    T_sat: float             # K
    secciones: dict[str, Seccion]
    T_sal_mezcla: float      # K, sal a la salida del SH/RH
    T_sal_pinch: float       # K, sal a la salida del evaporador (entrada del agua a hervir)

    @property
    def Q_total(self) -> float:
        return sum(s.Q for s in self.secciones.values())

    @property
    def dT_minimo(self) -> float:
        """Menor diferencia sal-agua en todo el generador (el pinch real)."""
        return min(s.dT_min for s in self.secciones.values())

    @property
    def seccion_pinch(self) -> str:
        return min(self.secciones.values(), key=lambda s: s.dT_min).nombre

    @property
    def fraccion_economizador(self) -> float:
        return sum(s.Q for k, s in self.secciones.items() if k.startswith("economizador")) / self.Q_total

    def inventario_sal(self, horas: float | None = None) -> float:
        """Masa de sal [kg] que circula en `horas` de descarga a este caudal (Tabla 2: 8 h)."""
        h = dato("consorcio_a", "almacenamiento", "horas_descarga_nominal_h") if horas is None else horas
        return self.m_sal * h * 3600.0


def _seccion(nombre: str, m_agua: float, p: float, h_ent: float, h_sal: float,
             m_sal: float, T_sal_fria_sec: float, p_sal: float | None = None) -> Seccion:
    """Sección a contracorriente: el agua entra fría donde sale la sal. Barre N_PUNTOS para hallar
    el mínimo interno (la curva T-h del agua es curva cerca de la saturación).
    p_sal: presión de salida del agua si la sección tiene caída de presión (sobrecalentador); se
    supone lineal con el calor transferido."""
    p_sal = p if p_sal is None else p_sal
    Q = m_agua * (h_sal - h_ent)
    perfil = []
    for i in range(N_PUNTOS + 1):
        q = Q * i / N_PUNTOS
        h = h_sal if i == N_PUNTOS else h_ent + q / m_agua
        T_w = agua.desde_ph(p + (p_sal - p) * i / N_PUNTOS, h).T
        T_s = T_sal_desde_dh(T_sal_fria_sec, q / m_sal)
        perfil.append((q, T_w, T_s))
    dTs = [Ts - Tw for _, Tw, Ts in perfil]
    return Seccion(nombre, Q, perfil[0][1], perfil[-1][1], perfil[-1][2], perfil[0][2], min(dTs), perfil)


def perfil(m_vapor: float, e_alim: Estado, p_caldera: float, T_vivo: float,
           m_rh: float, e_crh: Estado, e_rh: Estado,
           T_caliente: float | None = None, T_fria: float | None = None,
           dp_SH_frac: float | None = None, arreglo: str = "serie") -> PerfilGV:
    """Perfil T-Q del generador de vapor para un punto de operación de la turbina.

    El caudal de sal sale del balance global (toda la sal va de T_caliente a T_fria); luego se
    recorre la sal desde el lado caliente: SH||RH -> evaporador -> economizador.
    arreglo: "serie" (T2.1) o "dividido" (recalentador en dos tramos, T3.2; ver el encabezado).
    """
    if arreglo not in ARREGLOS:
        raise ValueError(f"arreglo desconocido: {arreglo} (usa {ARREGLOS})")
    T_h = T_sal_caliente() if T_caliente is None else T_caliente
    T_c = T_sal_fria() if T_fria is None else T_fria
    dp = supuesto("generador_vapor_sal", "dp_sobrecalentador_frac") if dp_SH_frac is None else dp_SH_frac
    p_domo = p_caldera * (1.0 + dp)
    f, g = agua.desde_px(p_domo, 0.0), agua.desde_px(p_domo, 1.0)
    if e_alim.h >= f.h:
        raise PropiedadError("El agua de alimentación llega saturada o hirviendo al economizador")
    h_sh = agua.desde_pT(p_caldera, T_vivo).h
    Q_eco = m_vapor * (f.h - e_alim.h)
    Q_eva = m_vapor * (g.h - f.h)
    Q_sh = m_vapor * (h_sh - g.h)
    Q_rh = m_rh * (e_rh.h - e_crh.h)
    if min(Q_eco, Q_eva, Q_sh, Q_rh) <= 0:
        raise PropiedadError("Alguna sección del generador de vapor tiene calor no positivo")
    Q_tot = Q_eco + Q_eva + Q_sh + Q_rh
    m_sal = Q_tot / sal_solar.delta_h(T_c, T_h)
    if arreglo == "dividido":
        return _perfil_dividido(m_vapor, e_alim, p_caldera, h_sh, m_rh, e_crh, e_rh, T_h, T_c, p_domo, f, g, m_sal)
    T_mez = T_sal_desde_dh(T_c, (Q_eco + Q_eva) / m_sal)
    T_pin = T_sal_desde_dh(T_c, Q_eco / m_sal)
    # Ramas en paralelo: cada una recibe sal en proporción a su calor (misma T de salida = T_mez)
    m_sal_sh = m_sal * Q_sh / (Q_sh + Q_rh)
    m_sal_rh = m_sal - m_sal_sh
    p_rh = e_rh.p
    sec = {
        "economizador": _seccion("economizador", m_vapor, p_domo, e_alim.h, f.h, m_sal, T_c),
        "evaporador": _seccion("evaporador", m_vapor, p_domo, f.h, g.h, m_sal, T_pin),
        "sobrecalentador": _seccion("sobrecalentador", m_vapor, p_domo, g.h, h_sh, m_sal_sh, T_mez, p_caldera),
        "recalentador": _seccion("recalentador", m_rh, p_rh, e_crh.h, e_rh.h, m_sal_rh, T_mez),
    }
    return PerfilGV(m_vapor, m_rh, m_sal, T_h, T_c, p_domo, f.T, sec, T_mez, T_pin)


def _perfil_dividido(m_vapor, e_alim, p_caldera, h_sh, m_rh, e_crh, e_rh, T_h, T_c, p_domo, f, g,
                     m_sal) -> PerfilGV:
    """Secciones del arreglo dividido. Cada par en paralelo reparte la sal en proporción a su calor, para
    que ambas ramas salgan a la misma temperatura y no haya pérdida de mezcla."""
    p_rh = e_rh.p
    if not (e_alim.T < e_crh.T < f.T < e_rh.T):
        raise PropiedadError("El recalentador solo se puede dividir si su vapor entra entre la T del agua de "
                             "alimentación y la T de saturación del domo")
    h_x = agua.desde_pT(p_domo, e_crh.T).h      # corte del economizador
    h_r = agua.desde_pT(p_rh, f.T).h            # corte del recalentador
    Q_ef, Q_ec = m_vapor * (h_x - e_alim.h), m_vapor * (f.h - h_x)
    Q_rf, Q_rc = m_rh * (h_r - e_crh.h), m_rh * (e_rh.h - h_r)
    Q_ev, Q_sh = m_vapor * (g.h - f.h), m_vapor * (h_sh - g.h)
    T_2 = T_sal_desde_dh(T_c, Q_ef / m_sal)
    T_pin = T_sal_desde_dh(T_c, (Q_ef + Q_ec + Q_rf) / m_sal)
    T_mez = T_sal_desde_dh(T_c, (Q_ef + Q_ec + Q_rf + Q_ev) / m_sal)
    m_ec, m_sh = m_sal * Q_ec / (Q_ec + Q_rf), m_sal * Q_sh / (Q_sh + Q_rc)
    sec = {
        "economizador_frio": _seccion("economizador_frio", m_vapor, p_domo, e_alim.h, h_x, m_sal, T_c),
        "economizador_caliente": _seccion("economizador_caliente", m_vapor, p_domo, h_x, f.h, m_ec, T_2),
        "recalentador_frio": _seccion("recalentador_frio", m_rh, p_rh, e_crh.h, h_r, m_sal - m_ec, T_2),
        "evaporador": _seccion("evaporador", m_vapor, p_domo, f.h, g.h, m_sal, T_pin),
        "sobrecalentador": _seccion("sobrecalentador", m_vapor, p_domo, g.h, h_sh, m_sh, T_mez, p_caldera),
        "recalentador_caliente": _seccion("recalentador_caliente", m_rh, p_rh, h_r, e_rh.h, m_sal - m_sh, T_mez),
    }
    return PerfilGV(m_vapor, m_rh, m_sal, T_h, T_c, p_domo, f.T, sec, T_mez, T_pin)


def perfil_de_punto(pt, cfg, **kw) -> PerfilGV:
    """Atajo: perfil a partir de un Punto de ciclo/fuera_diseno (sin importar ese módulo aquí)."""
    e = pt.estados
    return perfil(pt.m_vivo, e["agua_alimentacion"], pt.p_caldera, cfg.T_vivo,
                  pt.m_grupo["MP1"], e["crh"], e["rh"], **kw)


def T_fria_requerida(pt, cfg, dT: float | None = None, T_caliente: float | None = None,
                     arreglo: str = "serie") -> float:
    """T del tanque frío [K] que hace que el pinch sea exactamente dT (más alta = más inventario).

    Subir la T fría sube toda la recta de la sal en el T-Q: es la manera de "pagar" el pinch sin
    tocar la turbina. Bisección entre el tanque frío declarado y T_sat + dT.
    """
    dT = dT_min() if dT is None else dT
    lo = T_sal_fria()
    if perfil_de_punto(pt, cfg, T_fria=lo, T_caliente=T_caliente, arreglo=arreglo).dT_minimo >= dT:
        return lo
    hi = min(sal_solar.rango()[1] - 1.0, (T_sal_caliente() if T_caliente is None else T_caliente) - 1.0)
    if perfil_de_punto(pt, cfg, T_fria=hi, T_caliente=T_caliente, arreglo=arreglo).dT_minimo < dT:
        raise PropiedadError("Ninguna T de tanque frío cierra el pinch con este punto")
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if perfil_de_punto(pt, cfg, T_fria=mid, T_caliente=T_caliente, arreglo=arreglo).dT_minimo >= dT:
            hi = mid
        else:
            lo = mid
        if hi - lo < 1e-4:
            break
    return hi


def potencia_circulacion(gv: PerfilGV) -> float:
    """W eléctricos de las bombas que hacen circular el agua del domo por el evaporador (T3.3).

    La circulación natural empuja con la diferencia de densidad entre el líquido y la mezcla. Cerca de la
    presión crítica esa diferencia se achica, así que aquí el agua se mueve con bombas. Bombean líquido
    saturado: el trabajo es chico, pero ocurre en todas las horas de descarga."""
    r = lambda k: supuesto("rediseno", k)  # noqa: E731
    v = agua.desde_px(gv.p_domo, 0.0).v
    return gv.m_vapor * r("razon_circulacion") * r("dp_circulacion_kPa") * 1e3 * v / r("eta_bomba_circulacion")
