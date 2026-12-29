"""ΔT mínimo óptimo del generador de vapor: área contra almacén (tarea T3.2, Hito 3).

Qué se optimiza y por qué ahí
-----------------------------
El tren de regeneración existe: sus áreas ya están pagadas. El equipo nuevo donde ΔT_mín es una
decisión es el generador de vapor sal-agua. La variable que se mueve es la temperatura del tanque
frío: si sube, toda la curva de la sal se separa de la del agua (ΔT_mín mayor, menos área), pero cada
kg de sal entrega menos calor y se necesita más sal y tanques más grandes.

En una central normal bajar ΔT_mín ahorra combustible. Aquí NO: el calor que pide la turbina es fijo y
con resistencias cada joule guardado cuesta lo mismo a cualquier temperatura. Lo que ΔT_mín ahorra es
CAPITAL del almacén; la energía (bombeo de sal y pérdidas de los tanques) es un término menor. El
compromiso es capital contra capital, y por eso el óptimo casi no depende de la tasa de descuento.

Área
----
De las curvas compuestas balanceadas (agua del generador contra la sal), con transferencia vertical:
    A = Σ_tramos Σ_corrientes q_c / (U_c · ΔT_ln,tramo)
U de cada servicio según Solar Two. Contracorriente pura (F = 1): los generadores de vapor de sal se
construyen con carcasas en serie, que se acercan a ella. Es el OBJETIVO de área. El área del arreglo
construible sale de sus secciones; la diferencia mide cuánto se aleja de las compuestas.

Dos arreglos (almacenamiento/generador_vapor.py): "serie" (Hito 2) y "dividido" (recalentador en dos
tramos).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

from almacenamiento import generador_vapor as GV
from ciclo import carga as CG
from economia import costos as K
from integracion.pinch import Corriente, compuesta
from parametros import dato, supuesto
from propiedades import sal_solar
from propiedades.agua import PropiedadError

K0 = 273.15
J_MWH = 3.6e9
HORAS_ANO = 8760.0


def coeficientes() -> dict[str, float]:
    """U [W/m²K] por servicio. El del recalentador se arma con la resistencia de la sal (más pared y
    ensuciamiento) despejada del sobrecalentador y la película del vapor recalentado."""
    r = lambda k: supuesto("coeficientes_gv", k)  # noqa: E731
    R_sal = 1.0 / r("U_sobrecalentador_W_m2K") - 1.0 / r("h_vapor_vivo_W_m2K")
    return {"economizador": r("U_economizador_W_m2K"), "evaporador": r("U_evaporador_W_m2K"),
            "sobrecalentador": r("U_sobrecalentador_W_m2K"),
            "recalentador": 1.0 / (R_sal + 1.0 / r("h_vapor_recalentado_W_m2K"))}


def servicio(nombre: str) -> str:
    """Servicio (clave de U, material y presión) de una sección o corriente del generador."""
    return nombre.lower().split("_")[0].split(" ")[0]


def _dT_ln(d1: float, d2: float) -> float:
    if min(d1, d2) <= 0:
        raise PropiedadError("La sal queda más fría que el agua: no hay área que transfiera ese calor")
    return d1 if abs(d1 - d2) < 1e-6 * d1 else (d1 - d2) / math.log(d1 / d2)


def area_seccion(s: GV.Seccion, U: float) -> float:
    """m² de una sección a contracorriente, integrando su perfil (las curvas no son rectas)."""
    return sum((q2 - q1) / (U * _dT_ln(s1 - w1, s2 - w2))
               for (q1, w1, s1), (q2, w2, s2) in zip(s.perfil, s.perfil[1:]))


def areas(gv: GV.PerfilGV) -> dict[str, float]:
    U = coeficientes()
    return {k: area_seccion(s, U[servicio(k)]) for k, s in gv.secciones.items()}


def corrientes_gv(gv: GV.PerfilGV) -> list[Corriente]:
    """Las corrientes de agua del generador, una por sección, como poligonales T-H (sin contribución)."""
    res = []
    for k, s in gv.secciones.items():
        pts = []
        for q, Tw, _ in s.perfil:
            pts.append((max(Tw, pts[-1][0]) if pts else Tw, q))
        if servicio(k) == "evaporador":       # cambio de fase: quita el ruido numérico de T_sat
            pts = [(gv.T_sat, 0.0), (gv.T_sat, s.Q)]
        res.append(Corriente(k, tuple(pts), 0.0, "generador de vapor"))
    return res


def area_objetivo(gv: GV.PerfilGV) -> float:
    """m² con transferencia vertical entre las compuestas balanceadas (agua contra sal).

    Es el mínimo exacto solo si todos los U son iguales. Con U distintos una red puede quedar un poco
    por debajo, dando más ΔT al servicio de peor U: por eso el arreglo dividido puede ser ~1 % menor."""
    U = coeficientes()
    cs = corrientes_gv(gv)
    comp = compuesta(cs, caliente=False)
    T_sal = lambda H: GV.T_sal_desde_dh(gv.T_fria, H / gv.m_sal)  # noqa: E731
    tramos = [(t, U[servicio(c.nombre)]) for c in cs for t in c.tramos()]
    A, Ts1 = 0.0, T_sal(comp[0][0])
    for (H1, T1), (H2, T2) in zip(comp, comp[1:]):
        Ts2 = T_sal(H2)
        if H2 - H1 > 0:
            # Σ q_c/U_c de las corrientes presentes en el tramo (o del latente si T1 = T2).
            s = 0.0
            for (lo, hi, q), u in tramos:
                if T2 - T1 < 1e-6:
                    s += q / u if hi - lo < 1e-6 and abs(lo - T1) < 1e-5 else 0.0
                elif hi > lo:
                    s += q / u * max(0.0, min(hi, T2) - max(lo, T1)) / (hi - lo)
            A += s / _dT_ln(Ts1 - T1, Ts2 - T2)
        Ts1 = Ts2
    return A


@dataclass(frozen=True)
class Economia:
    """Bases económicas y multiplicadores para la sensibilidad (1 = caso base)."""
    tasa: float
    vida: float
    horas: float             # h/año equivalentes de descarga
    p_compra: float          # USD/J
    p_venta: float           # USD/J
    f_almacen: float = 1.0
    f_intercambiador: float = 1.0
    f_U: float = 1.0

    @classmethod
    def base(cls, **kw) -> "Economia":
        r = lambda k: supuesto("economia", k)  # noqa: E731
        return replace(cls(r("tasa_descuento_frac"), r("vida_anos"), r("horas_equivalentes_h"),
                           r("precio_compra_usd_mwh") / J_MWH, r("precio_venta_usd_mwh") / J_MWH), **kw)

    @property
    def CRF(self) -> float:
        return K.factor_recuperacion_capital(self.tasa, self.vida)


def costo_almacen_por_kg() -> dict[str, float]:
    """USD de 2023 por kg de sal: medio, tanque caliente y tanque frío (con fundaciones a medias).

    La fuente da USD por kWh térmico con 565/293 °C. Lo que se compra son kilos de sal y m³ de tanque,
    así que se convierte con el calor que guarda cada kg en ese caso."""
    r = lambda k: supuesto("costo_almacen_sal", k)  # noqa: E731
    Th, Tc = r("T_caliente_ref_C") + K0, r("T_fria_ref_C") + K0
    T1 = GV.T_sal_fria()
    cp = sal_solar.delta_h(T1, Th) / (Th - T1)
    f = cp * (Th - Tc) / 3.6e6 * supuesto("economia", "CEPCI_base") / supuesto("economia", "CEPCI_2011")
    fund = r("fundacion_usd_kwh_t") / 2
    return {"sal": r("medio_usd_kwh_t") * f, "tanque caliente": (r("tanque_caliente_usd_kwh_t") + fund) * f,
            "tanque frío": (r("tanque_frio_usd_kwh_t") + fund) * f}


@dataclass(frozen=True)
class Resultado:
    arreglo: str
    T_fria: float            # K
    dT_min: float            # K
    masa_sal: float          # kg
    areas: dict[str, float]  # m² por sección
    area_objetivo: float     # m² de las compuestas balanceadas
    inv_intercambiadores: float   # USD
    inv_almacen: float            # USD
    energia: float                # USD/año, bombeo de sal y pérdidas de tanques
    CRF: float

    @property
    def area(self) -> float:
        return sum(self.areas.values())

    @property
    def inversion(self) -> float:
        return self.inv_intercambiadores + self.inv_almacen

    @property
    def total(self) -> float:
        """Costo total anualizado [USD/año] de lo que depende de ΔT_mín (no es el CAPEX de la planta)."""
        return self.CRF * self.inversion + self.energia


def costo_energia(gv: GV.PerfilGV, eco: Economia) -> float:
    """USD/año del bombeo de sal (descarga: deja de venderse; carga: se compra) y de reponer con las
    resistencias las pérdidas de los tanques, que son continuas."""
    masa = gv.inventario_sal()
    t = dato("consorcio_a", "almacenamiento", "horas_descarga_nominal_h")
    E_desc = CG.potencia_bomba_sal(gv.m_sal, gv.T_fria) * eco.horas * 3600.0
    E_carga = CG.potencia_bomba_sal(1.0, gv.T_fria) * masa * eco.horas / t
    P_perd = CG.dimensionar_tanques(masa, gv.T_caliente, gv.T_fria).P_perdida
    E_perd = P_perd * HORAS_ANO * 3600.0 / dato("consorcio_a", "resistencia", "eficiencia")
    return E_desc * eco.p_venta + (E_carga + E_perd) * eco.p_compra


@dataclass(frozen=True)
class Diseno:
    """Lo que no depende de los precios: perfil y áreas. Se calcula una vez y sirve para toda la sensibilidad."""
    arreglo: str
    gv: GV.PerfilGV
    areas: dict[str, float]
    area_objetivo: float
    p_rh: float              # Pa, vapor recalentado


def disenar(pt, cfg, T_fria: float, arreglo: str) -> Diseno:
    gv = GV.perfil_de_punto(pt, cfg, T_fria=T_fria, arreglo=arreglo)
    return Diseno(arreglo, gv, areas(gv), area_objetivo(gv), pt.estados["rh"].p)


def trenes() -> int:
    """Trenes iguales en paralelo del generador de vapor (no cambian el área total, sí el número de carcasas)."""
    return int(supuesto("rediseno", "trenes_gv"))


def costear(d: Diseno, eco: Economia | None = None) -> Resultado:
    eco = Economia.base() if eco is None else eco
    gv = d.gv
    A = {k: a / eco.f_U for k, a in d.areas.items()}      # A es proporcional a 1/U
    inv = sum(K.costo_intercambiador(a, d.p_rh if servicio(k) == "recalentador" else gv.p_domo,
                                     "inox" if servicio(k) in ("recalentador", "sobrecalentador") else "CrMo", trenes())
              for k, a in A.items())
    masa = gv.inventario_sal()
    alm = masa * sum(costo_almacen_por_kg().values())
    return Resultado(d.arreglo, gv.T_fria, gv.dT_minimo, masa, A, d.area_objetivo / eco.f_U,
                     inv * eco.f_intercambiador, alm * eco.f_almacen, costo_energia(gv, eco), eco.CRF)


def evaluar(pt, cfg, T_fria: float, arreglo: str, eco: Economia | None = None) -> Resultado:
    return costear(disenar(pt, cfg, T_fria, arreglo), eco)


def barrido(pt, cfg, arreglo: str, T_max_C: float = 335.0, paso: float = 0.5) -> list[Diseno]:
    """Diseños desde el piso del tanque frío (300 °C, Hito 1: bajo él no hay correlaciones de la sal)."""
    T0 = GV.T_sal_fria()
    n = int(round((T_max_C + K0 - T0) / paso))
    return [disenar(pt, cfg, T0 + i * paso, arreglo) for i in range(n + 1)]


@dataclass(frozen=True)
class Optimo:
    resultado: Resultado
    en_piso: bool            # True si manda la T fría mínima (300 °C), no el balance de costos
    pendiente: float         # USD/año por K de tanque frío en el piso (cuánto cuesta alejarse de él)


def optimo(pt, cfg, disenos: list[Diseno], eco: Economia | None = None) -> Optimo:
    """Mínimo del costo total sobre un barrido, afinado con la parábola por los tres puntos vecinos."""
    eco = Economia.base() if eco is None else eco
    r = [costear(d, eco) for d in disenos]
    pend = (r[1].total - r[0].total) / (r[1].T_fria - r[0].T_fria)
    i = min(range(len(r)), key=lambda j: r[j].total)
    if i == len(r) - 1:
        raise PropiedadError("El óptimo queda sobre la T fría máxima explorada")
    if i == 0:
        # ¿Mínimo exactamente en el piso o entre los dos primeros puntos? Lo decide el signo en el piso.
        h = 0.02
        cerca = evaluar(pt, cfg, r[0].T_fria + h, r[0].arreglo, eco)
        pend = (cerca.total - r[0].total) / h
        if pend >= 0:
            return Optimo(r[0], True, pend)
        i = 1
    h = r[i + 1].T_fria - r[i].T_fria
    a, b, c = r[i - 1].total, r[i].total, r[i + 1].total
    T = r[i].T_fria + 0.5 * h * (a - c) / (a - 2 * b + c)
    return Optimo(evaluar(pt, cfg, max(T, r[0].T_fria), r[0].arreglo, eco), False, pend)


def valor_calor(gv: GV.PerfilGV, eco: Economia | None = None) -> tuple[float, float]:
    """(almacén, electricidad) en USD/año por W de calor que la sal deja de entregar en la descarga.

    Es el precio del servicio caliente de una batería. Cada W durante la descarga exige guardar 8 h de
    calor: se paga en sal y tanques todos los años, se use o no, además de la electricidad de carga."""
    eco = Economia.base() if eco is None else eco
    kg = gv.inventario_sal() / gv.Q_total
    alm = kg * sum(costo_almacen_por_kg().values()) * eco.f_almacen * eco.CRF
    ele = eco.horas * 3600.0 / dato("consorcio_a", "resistencia", "eficiencia") * eco.p_compra
    return alm, ele


def casos_sensibilidad() -> list[tuple[str, Economia]]:
    """Un parámetro a la vez. Rangos: ±30 % en costos de equipos (precisión de estas correlaciones en
    ingeniería conceptual) y en U; tasa 6-12 %; 300 ciclos al año de la Tabla 2 del enunciado."""
    b = Economia.base
    t = dato("consorcio_a", "almacenamiento", "horas_descarga_nominal_h")
    return [("Caso base", b()),
            ("Almacén −30 %", b(f_almacen=0.7)), ("Almacén +30 %", b(f_almacen=1.3)),
            ("Intercambiadores −30 %", b(f_intercambiador=0.7)), ("Intercambiadores +30 %", b(f_intercambiador=1.3)),
            ("U −30 %", b(f_U=0.7)), ("U +30 %", b(f_U=1.3)),
            ("Tasa 6 %", b(tasa=0.06)), ("Tasa 12 %", b(tasa=0.12)),
            ("300 ciclos al año", b(horas=dato("consorcio_a", "almacenamiento", "ciclos_por_ano_min") * t))]
