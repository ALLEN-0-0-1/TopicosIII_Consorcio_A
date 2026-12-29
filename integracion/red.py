"""Red de intercambiadores del rediseño por el método del punto de pliegue (tarea T3.3, Hito 3).

Alcance
-------
El tren de regeneración existente no se rediseña: sus calentadores ya están conectados y T3.1 mostró que
recupera a menos de 0,1 % del objetivo. Se diseña lo NUEVO: el generador de vapor contra la sal, la
recuperación de la purga y del generador, y el almacén bajo si la planta conserva la bomba de calor. Son
subredes separadas y cada una cierra sola su balance de energía. El generador de vapor son trenes iguales
en paralelo: para contar unidades vale uno, porque los demás lo repiten.

Método (Linnhoff y Hindmarsh 1983)
----------------------------------
1. Se parte la red en el pliegue y se diseña hacia afuera, sin pasar calor a través de él.
2. Junto al pliegue la diferencia de temperatura no puede achicarse al alejarse: sobre el pliegue
   CP_caliente ≤ CP_fría y bajo el pliegue CP_caliente ≥ CP_fría en cada cruce. Si no se cumple, se
   divide la corriente.
3. Número mínimo de unidades: U = N + L - S (Euler), con N corrientes y servicios, L lazos y S subredes
   independientes. El mínimo es sin lazos. Con recuperación máxima se cuenta a cada lado del pliegue.

En el generador de vapor el pliegue está donde el agua empieza a hervir. La sal se divide dos veces: junto
al pliegue por abajo (economizador caliente y recalentador frío) y en el extremo caliente
(sobrecalentador y recalentador caliente).
"""
from __future__ import annotations

from dataclasses import dataclass

from almacenamiento import generador_vapor as GV
from integracion import colocacion as L
from integracion import modificaciones as M
from integracion import optimo_dT as O
from integracion.servicios import valor_extracciones
from parametros import dato, supuesto
from propiedades import agua
from propiedades.agua import PropiedadError

K0 = 273.15


@dataclass(frozen=True)
class Cruce:
    """Un intercambiador de la red."""
    n: int
    subred: str
    caliente: str
    fria: str
    Q: float
    T_cal: tuple[float, float]   # K entrada, salida
    T_fri: tuple[float, float]
    dT_min: float                # K, dentro del equipo
    A: float | None              # m² (None: no dimensionado en este hito)
    lado: str                    # "sobre", "bajo" o "-" respecto del pliegue sal-agua


@dataclass(frozen=True)
class Subred:
    nombre: str
    corrientes: tuple[str, ...]
    servicios: tuple[str, ...]
    unidades: int                # equipos de la red, incluidos los de servicio

    @property
    def minimo(self) -> int:
        """Sin lazos y conectada: U = N - 1."""
        return unidades_minimas(len(self.corrientes) + len(self.servicios))

    @property
    def lazos(self) -> int:
        return self.unidades - self.minimo


def unidades_minimas(N: int, lazos: int = 0, subredes: int = 1) -> int:
    """U = N + L - S."""
    if N < 2 or subredes < 1 or lazos < 0 or N <= subredes:
        raise ValueError("Una red necesita al menos una corriente caliente y una fría por subred")
    return N + lazos - subredes


@dataclass
class Red:
    cruces: list[Cruce]
    subredes: list[Subred]
    minimo_mer: int              # generador de vapor, contado a cada lado del pliegue
    gv: GV.PerfilGV
    purga: M.RecuperacionPurga

    def residuo_sal(self) -> float:
        """Calor de la sal menos lo que reciben sus equipos [W]: debe ser cero."""
        return self.gv.Q_total - sum(c.Q for c in self.cruces if c.caliente == "Sal")


NOMBRES = {"sobrecalentador": "Agua y vapor", "evaporador": "Agua y vapor", "economizador_caliente": "Agua y vapor",
           "economizador_frio": "Agua y vapor", "economizador": "Agua y vapor", "recalentador": "Recalentado",
           "recalentador_caliente": "Recalentado", "recalentador_frio": "Recalentado"}
ORDEN = {"dividido": ("sobrecalentador", "recalentador_caliente", "evaporador", "economizador_caliente",
                      "recalentador_frio", "economizador_frio"),
         "serie": ("sobrecalentador", "recalentador", "evaporador", "economizador")}


def armar(col: L.Colocacion, cfg, betas: dict[str, float], arreglo: str, T_fria: float,
          con_alimentacion: bool = True) -> Red:
    """Red completa en un punto de descarga. con_alimentacion=False aplica la evolución adoptada."""
    pt = col.pp.turbina
    gv = GV.perfil_de_punto(pt, cfg, T_fria=T_fria, arreglo=arreglo)
    A = O.areas(gv)
    cr = []
    for k in ORDEN[arreglo]:
        s = gv.secciones[k]
        lado = "bajo" if k.startswith("economizador") or k == "recalentador_frio" else "sobre"
        cr.append(Cruce(len(cr) + 1, "Generador de vapor", "Sal", NOMBRES[k], s.Q, (s.T_sal_ent, s.T_sal_sal),
                        (s.T_agua_ent, s.T_agua_sal), s.dT_min, A[k], lado))
    n_gv = len(cr)
    p = M.recuperar_purga(pt, cfg, gv, betas, con_alimentacion=con_alimentacion)
    for e in p.equipos:
        cal, fri = e.nombre.split(" a ")
        cr.append(Cruce(len(cr) + 1, "Purga y reposición", cal, fri.capitalize(), e.Q, e.caliente, e.fria,
                        e.dT_min, e.A, "-"))
    if col.claves not in ((), ("E3",)):
        raise PropiedadError("La red de T3.3 supone la bomba de calor en el CAP3 o ninguna")
    if col.claves:
        ent = pt.corrientes["ent_AP"]["E3"]
        T_ag = agua.desde_ph(ent.p, ent.h + col.Q_total / pt.m_vivo).T
        dif = (col.T_bajo[1] - T_ag, col.T_bajo[0] - ent.T)
        cr.append(Cruce(len(cr) + 1, "Almacén bajo", "Almacén bajo", "Agua y vapor", col.Q_total,
                        (col.T_bajo[1], col.T_bajo[0]), (ent.T, T_ag), min(dif), None, "-"))
    sub = [Subred("Generador de vapor", ("Sal", "Agua y vapor", "Recalentado"), (), n_gv),
           # Servicios: vapor E4 en el desaireador (últimos grados de la reposición) y los dos enfriadores.
           Subred("Purga y reposición", ("Purga", "Generador", "Reposición") +
                  (("Alimentación",) if con_alimentacion else ()),
                  ("Vapor de extracción", "Enfriador de la purga", "Enfriador del generador"), len(p.equipos) + 3)]
    if col.claves:
        sub.append(Subred("Almacén bajo", ("Almacén bajo", "Agua y vapor"), (), 1))
    # Sobre y bajo el pliegue están las tres corrientes (la sal, el agua y el recalentado) si el
    # recalentador cruza el pliegue; en serie el recalentador solo existe arriba.
    mer = 2 * unidades_minimas(3) if arreglo == "dividido" else unidades_minimas(3) + unidades_minimas(2)
    return Red(cr, sub, mer, gv, p)


def regla_CP(gv: GV.PerfilGV) -> list[tuple[str, float, float, bool]]:
    """(sección, CP sal, CP agua, cumple) junto al pliegue, W/K, para los cruces que lo tocan por debajo.

    CP del agua como pendiente del último tramo del perfil. Junto a la saturación el cp del agua crece
    mucho: si supera al de la sal, el ΔT mínimo cae un poco DENTRO del economizador."""
    res = []
    for k in ("economizador_caliente", "recalentador_frio"):
        (q1, w1, s1), (q2, w2, s2) = gv.secciones[k].perfil[-2:]
        a, b = (q2 - q1) / (s2 - s1), (q2 - q1) / (w2 - w1)
        res.append((k, a, b, a >= b))
    return res


@dataclass(frozen=True)
class CargaParcial:
    m_frac: float
    T_alim: float            # K, agua que entra al economizador
    T_sat: float
    T_crh: float             # K, vapor que entra al recalentador
    area_rel: float          # área necesaria / instalada, con el tanque frío del diseño
    recirculacion: float     # kg de agua del domo por kg de alimentación para no congelar la sal

    @property
    def tramo_frio_util(self) -> bool:
        """El tramo frío del recalentador solo sirve si su vapor entra más frío que la saturación."""
        return self.T_crh < self.T_sat


def carga_parcial(ref, cond, m_frac: float, T_mar: float, T_fria: float, area_diseno: float) -> CargaParcial:
    """Qué le pasa al generador de vapor a otra admisión (arranque y turbina a menor carga)."""
    pt = L.resolver(ref, cond, L.claves_diseno(), m_frac, T_mar).pp.turbina
    e = pt.estados
    p_domo = pt.p_caldera * (1 + supuesto("generador_vapor_sal", "dp_sobrecalentador_frac"))
    f = agua.desde_px(p_domo, 0.0)
    T_min = dato("consorcio_a", "sal_solar", "T_congelacion_C") + supuesto("rediseno", "margen_congelamiento_K") + K0
    al = e["agua_alimentacion"]
    r = 0.0
    if al.T < T_min:
        h = agua.desde_pT(p_domo, T_min).h
        r = (h - al.h) / (f.h - h)
    # Sin tramo frío útil, esa carcasa se aísla y el generador opera como el arreglo en serie.
    arr = "dividido" if e["crh"].T < f.T else "serie"
    gv = GV.perfil_de_punto(pt, ref.cfg, T_fria=T_fria, arreglo=arr)
    return CargaParcial(m_frac, al.T, f.T, e["crh"].T, sum(O.areas(gv).values()) / area_diseno, r)


def betas(ref, cond, m_frac: float, T_mar: float) -> dict[str, float]:
    return {v.clave: v.beta for v in valor_extracciones(ref, cond, m_frac, T_mar)}
