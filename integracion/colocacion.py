"""Dónde poner la bomba de calor en el tren y qué cuesta cruzar el pliegue (tareas T3.4 y T3.6, Hito 3).

Colocación con la planta completa (3.4)
---------------------------------------
La bomba de calor carga un almacén de agua que, en la descarga, calienta el agua del ciclo en uno o más
calentadores. Mover ese aporte cambia dos cosas en sentidos opuestos:
- más arriba del tren desplaza vapor más valioso (β mayor), pero exige más temperatura (COP menor);
- más abajo el COP sube, pero el vapor desplazado casi no producía potencia.
Aquí cada colocación se resuelve con la planta entera, no con la suma de los β de T3.1: así entran el
condensador, el mar y el calor extra del recalentador.

El calentador sigue conectado: la fuente externa lleva el agua hasta `aprox` antes de su salida normal
y la extracción completa el resto. El desaireador necesita ese vapor para desairear.

Almacén: el agua entrega su calor en contracorriente, primero al calentador más caliente. Se supone un
solo circuito de caudal constante (una recta en el T-Q), y su retorno es lo más frío posible sin
acercarse a menos de `aprox` al agua del ciclo en ningún punto.

El pliegue (3.6)
----------------
Un calor agregado sobre el pliegue ahorra servicio caliente; bajo el pliegue solo aumenta lo que se
bota. Y si la bomba de calor toma su calor de una corriente que está SOBRE el pliegue, ese calor ya
servía: el ahorro neto es solo su electricidad, o sea que trabaja como una resistencia más cara.

Esa regla trata las extracciones como corrientes fijas. La planta real puede extraer más o menos vapor, y
entonces cada nivel de temperatura tiene su precio en potencia (β). Por eso cada caso se informa de las
dos maneras: el servicio caliente de la tabla de problema y la potencia que gana la turbina.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from almacenamiento import generador_vapor as GV
from ciclo import carga as CG
from ciclo import condensador_planta as CP
from ciclo import fuera_diseno as F
from integracion.pinch import Corriente, tabla_problema
from integracion.servicios import EQUIPO, _calor_extraccion, _lado_agua
from parametros import dato, supuesto, supuesto_texto
from propiedades import agua
from propiedades.agua import PropiedadError

K0 = 273.15
ORDEN = ("E3", "E4", "E5", "E6", "E7")      # de caliente a frío; E1 y E2 exigen más de 200 °C


def diseno_gv() -> dict:
    """Arreglo del generador de vapor y tanque frío con que se evalúa el Hito 3 ([rediseno])."""
    return dict(arreglo=supuesto_texto("rediseno", "arreglo_gv"),
                T_fria=supuesto("rediseno", "T_tanque_frio_C") + K0)


def claves_diseno() -> tuple[str, ...]:
    """Calentadores que recibe la bomba de calor en la planta rediseñada (vacío: se retiró)."""
    return ("E3",) if supuesto("rediseno", "bomba_calor_en_planta") else ()


@dataclass
class Colocacion:
    claves: tuple[str, ...]
    m_frac: float
    T_mar: float
    pp: CP.PuntoPlanta
    op: F.OperacionTren | None
    Q: dict[str, float]                       # W en cada calentador
    T_bajo: tuple[float, float] | None        # K (fría, caliente)
    tramos: list[tuple[float, float, float]] = field(default_factory=list)   # (T_ent, T_sal, Q) del agua

    @property
    def nombre(self) -> str:
        return " + ".join(EQUIPO[k] for k in self.claves) if self.claves else "Sin bomba de calor"

    @property
    def Q_total(self) -> float:
        return sum(self.Q.values())


def _salida_normal(pt: F.Punto, k: str):
    c = pt.corrientes
    if k in ("E1", "E2", "E3"):
        return c["sal_AP"][k]
    return c["DA"] if k == "E4" else c["sal_BP"][k]


def temperaturas_almacen(tramos: list[tuple[float, float, float]], aprox: float, T_max: float
                         ) -> tuple[float, float]:
    """(T fría, T caliente) [K] del almacén que cubre `tramos` = [(T_ent, T_sal, Q)] de caliente a frío."""
    Th = min(tramos[0][1] + aprox, T_max)
    if Th - tramos[0][1] < aprox - 1e-3:
        raise PropiedadError("El almacén bajo no alcanza la temperatura del agua que debe calentar")
    q, CPmin = 0.0, 0.0
    for T1, T2, Q in tramos:
        for x, T in ((q, T2), (q + Q, T1)):
            if x > 0:
                if Th - T - aprox <= 0:
                    raise PropiedadError("El almacén bajo no alcanza la temperatura del agua que debe calentar")
                CPmin = max(CPmin, x / (Th - T - aprox))
        q += Q
    return Th - q / CPmin, Th


def resolver(ref, cond, claves: tuple[str, ...], m_frac: float, T_mar: float, f_Q: float = 1.0,
             tol: float = 1e-5) -> Colocacion:
    """Punto de descarga con el aporte de la bomba de calor en `claves`.

    f_Q: fracción del calor máximo que cabe en cada calentador (1 = hasta `aprox` de su salida)."""
    claves = tuple(k for k in ORDEN if k in claves)
    if not claves:
        return Colocacion((), m_frac, T_mar, CP.resolver_con_mar(ref, cond, m_frac, T_mar), None, {}, None)
    aprox = supuesto("bomba_calor", "aprox_subenfriamiento_K")
    T_max = dato("consorcio_a", "bomba_calor", "T_sumidero_max_C") + K0
    f_max = supuesto("rediseno", "fraccion_max_extraccion_frac")
    pp, op, q = CP.resolver_con_mar(ref, cond, m_frac, T_mar), None, {}
    tope = {k: f_max * _calor_extraccion(pp.turbina, k)[0] / pp.turbina.m_vivo for k in claves}   # J/kg vv
    for _ in range(25):
        pt = pp.turbina
        tramos, nuevo = [], {}
        for k in claves:
            m_w, ent = _lado_agua(pt, k)
            T_obj = min(_salida_normal(pt, k).T, T_max) - aprox
            dh = min(agua.desde_pT(ent.p, T_obj).h - ent.h, tope[k] * pt.m_vivo / m_w)
            h_obj = ent.h + f_Q * dh
            nuevo[k] = m_w * (h_obj - ent.h) / pt.m_vivo
            tramos.append((ent.T, agua.desde_ph(ent.p, h_obj).T, nuevo[k] * pt.m_vivo))
        if q and max(abs(nuevo[k] / q[k] - 1) for k in claves) < tol:
            return Colocacion(claves, m_frac, T_mar, pp, op, {k: q[k] * pt.m_vivo for k in claves},
                              temperaturas_almacen(tramos, aprox, T_max), tramos)
        q = nuevo
        op = F.OperacionTren(calor_externo=tuple(q.items()))
        pp = CP.resolver_con_mar(ref, cond, m_frac, T_mar, op=op)
    raise PropiedadError(f"La colocación {claves} no convergió")


def admision_admisible(ref, cond, claves: tuple[str, ...], tol: float = 1e-4) -> float:
    """Mayor admisión (≤ 100 %) con que la colocación cumple los 8 K del mar en su peor mes.

    Cada MW que entrega la bomba de calor deja vapor sin extraer, que termina en el condensador. Con el
    condensador existente esa es la restricción que manda, y no el flujo de escape."""
    dT_max = dato("unidad", "restricciones", "dT_agua_mar_max_K")
    T = dato("unidad", "agua_mar", "T_max_C") + K0
    f = lambda m: resolver(ref, cond, claves, m, T).pp.dT_mar - dT_max  # noqa: E731
    m1, f1 = supuesto("descarga", "caudal_admision_frac"), 0.0
    f1 = f(m1)
    if f1 <= 0:
        return m1
    m0, f0 = m1, f1
    m1 = m0 * dT_max / (dT_max + f0)       # el calor rechazado es casi proporcional a la admisión
    for _ in range(12):
        f1 = f(m1)
        if -tol * dT_max <= f1 <= 0:
            return m1
        m0, f0, m1 = m1, f1, m1 - (f1 + 0.5 * tol * dT_max) * (m1 - m0) / (f1 - f0)
    raise PropiedadError("La admisión admisible no convergió")


@dataclass
class ResultadoColocacion:
    nombre: str
    Q: float               # W a 100 % de admisión
    COP: float | None
    rt: CG.CicloRT         # a 100 % de admisión, mar medio
    dT_mar_peor: float     # K a 100 % de admisión, mar más caliente
    m_adm: float           # admisión que cumple los 8 K
    rt_adm: CG.CicloRT     # ciclo a esa admisión
    tramos_adm: list[tuple[float, float, float]] = field(default_factory=list)

    @property
    def P(self) -> float:
        return self.rt.E_desc / self.rt.t_desc

    @property
    def P_adm(self) -> float:
        return self.rt_adm.E_desc / self.rt_adm.t_desc


def calor_maximo(corrientes: list[Corriente], T: float, dT: float) -> float:
    """W que se pueden agregar a la temperatura T [K] antes de que sobren: el menor calor de la gran
    compuesta desde ese nivel hacia arriba. Más que eso crea un pliegue nuevo y el exceso se bota."""
    r = tabla_problema(corrientes)
    return min([r.calor_en(T - dT)] + [q for Tg, q in r.gran_compuesta if Tg >= T - dT])


def evaluar(ref, cond, claves: tuple[str, ...], T_mar: float | None = None) -> ResultadoColocacion:
    T_mar = dato("unidad", "agua_mar", "T_media_C") + K0 if T_mar is None else T_mar
    m0 = supuesto("descarga", "caudal_admision_frac")

    def ciclo(m):
        c = resolver(ref, cond, claves, m, T_mar)
        # El tanque frío fijo a 300 °C cumple con más holgura a menor admisión (menos presión, menos T_sat).
        return c, CG.evaluar(ref, cond, c.nombre if claves else "ninguno", m_frac=m, T_mar=T_mar, op=c.op,
                             T_bajo=c.T_bajo, etapas=int(supuesto("rediseno", "etapas_compresor_agua")),
                             **diseno_gv())

    c, rt = ciclo(m0)
    peor = resolver(ref, cond, claves, m0, dato("unidad", "agua_mar", "T_max_C") + K0).pp.dT_mar
    m = admision_admisible(ref, cond, claves)
    c_adm, rt_adm = (c, rt) if m == m0 else ciclo(m)
    return ResultadoColocacion(c.nombre, c.Q_total, rt.bc.COP if rt.bc else None, rt, peor, m, rt_adm, c_adm.tramos)


# ---------------------------------------------------------------------------
# 3.6: el pliegue
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CasoPliegue:
    nombre: str
    T_fuente: float        # K
    T_entrega: float       # K
    COP: float
    Q: float               # W entregados
    dQH: float             # W, cambio del servicio caliente mínimo
    dQC: float             # W, cambio del servicio frío mínimo
    W: float               # W eléctricos de la bomba de calor
    dE: float              # W eléctricos ahorrados: resistencias evitadas menos bomba de calor
    dP: float              # W que gana la turbina con extracciones ajustables

    @property
    def bien(self) -> bool:
        return self.dE > 0.01 * self.Q


def penalizacion_pliegue(corrientes: list[Corriente], Q: float, casos: list[tuple],
                         f_lorenz: float, dT: float) -> list[CasoPliegue]:
    """Agrega una bomba de calor a las corrientes y rehace la tabla de problema.

    casos: (nombre, T fuente, T entrega, β de la entrega, β de la fuente). β de la fuente None = el mar,
    que no quita calor al proceso. COP: la misma fracción del COP de Lorenz para todos, para comparar la
    colocación y no los compresores (T constantes: Lorenz = Carnot entre fuente y entrega)."""
    eta = dato("consorcio_a", "resistencia", "eficiencia")
    base = tabla_problema(corrientes)
    res = []
    for nombre, Tf, Te, b_ent, b_fue in casos:
        if Te <= Tf:
            raise ValueError(f"{nombre}: la entrega debe estar más caliente que la fuente")
        COP = max(1.0, f_lorenz * Te / (Te - Tf))
        W = Q / COP
        extra = [Corriente("Entrega de la bomba de calor", ((Te, Q), (Te, 0.0)), dT)]
        if b_fue is not None and Q > W:
            extra.append(Corriente("Fuente de la bomba de calor", ((Tf, 0.0), (Tf, Q - W)), dT))
        r = tabla_problema(corrientes + extra)
        dQH, dQC = r.QH_min - base.QH_min, r.QC_min - base.QC_min
        res.append(CasoPliegue(nombre, Tf, Te, COP, Q, dQH, dQC, W, -dQH / eta - W,
                               b_ent * Q - (b_fue or 0.0) * (Q - W)))
    return res
