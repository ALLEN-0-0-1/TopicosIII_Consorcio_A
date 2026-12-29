"""Tabla de problema, curvas compuestas y gran compuesta: algoritmo propio (tarea T3.1, Hito 3).

Qué responde (punto 3.1 del enunciado)
--------------------------------------
Dado un conjunto de corrientes que hay que calentar (frías) o enfriar (calientes) y una diferencia
mínima de temperatura, cuánto calor externo hace falta COMO MÍNIMO (Q_H,mín), cuánto hay que botar
como mínimo (Q_C,mín) y a qué temperatura está el pliegue. Los dos números son objetivos: se conocen
antes de diseñar la red de intercambiadores.

Física del algoritmo (Linnhoff y Flower 1978, doi:10.1002/aic.690240411; Kemp 2007)
-----------------------------------------------------------------------------------
1. El calor solo pasa de una corriente caliente a una fría si hay diferencia de temperatura. En vez de
   verificarla par a par, se DESPLAZAN las temperaturas: las calientes bajan su contribución y las
   frías suben la suya. Si después del desplazamiento la caliente está a igual o mayor temperatura
   que la fría, la diferencia real es al menos la suma de las dos contribuciones.
2. Se corta el eje de temperatura desplazada en intervalos. Dentro de cada uno todo el calor se puede
   intercambiar libremente, así que solo importa el balance: lo que ceden las calientes menos lo que
   piden las frías.
3. El excedente de un intervalo sirve para los de más abajo (cascada), nunca para los de más arriba.
   Si la cascada partiendo de cero se hace negativa, ese déficit máximo es el calor externo que tiene
   que entrar por arriba: Q_H,mín. Donde la cascada corregida vale cero está el pliegue: por ahí no
   pasa calor.

Dos detalles que un ejemplo de libro no trae y esta planta sí
-------------------------------------------------------------
- CAMBIO DE FASE: un vapor que condensa cede calor a temperatura constante (CP infinito). No se
  aproxima con 1 K ficticio: el calor latente entra como un salto en la cascada, en su temperatura.
- CONTRIBUCIÓN POR CORRIENTE: los calentadores existentes trabajan con acercamientos de -1,7 a 5,6 K
  y los equipos nuevos se diseñan con otro. Cada corriente lleva su propia contribución dT; un
  ΔT_mín global es el caso particular dT = ΔT_mín/2 para todas.

Convenciones: SI estricto (K, W). Ninguna función devuelve NaN.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

from propiedades.agua import PropiedadError

TOL_T = 1e-6   # K: dos temperaturas más cercanas que esto son la misma (tolerancia numérica)


@dataclass(frozen=True)
class Corriente:
    """Una corriente térmica como poligonal temperatura-calor.

    puntos: ((T [K], H [W]), ...) ordenados en el sentido del flujo. H es un flujo de entalpía con
        cero arbitrario: solo importan las diferencias. Dos puntos seguidos con la misma T son un
        cambio de fase. Una corriente caliente baja en T y H; una fría sube en ambos.
    dT: contribución [K] a la diferencia mínima de temperatura.
    """
    nombre: str
    puntos: tuple[tuple[float, float], ...]
    dT: float = 0.0
    grupo: str = ""

    def __post_init__(self):
        if len(self.puntos) < 2:
            raise ValueError(f"{self.nombre}: una corriente necesita al menos dos puntos")
        a = np.asarray(self.puntos, dtype=float)
        if not np.all(np.isfinite(a)):
            raise PropiedadError(f"{self.nombre}: la corriente tiene valores no finitos")
        if np.any(a[:, 0] <= 0):
            raise PropiedadError(f"{self.nombre}: temperatura no positiva [K]")
        dH, dT = np.diff(a[:, 1]), np.diff(a[:, 0])
        s = np.sign(a[-1, 1] - a[0, 1])
        if s == 0 or np.any(s * dH < 0) or np.any(s * dT < -TOL_T):
            raise ValueError(f"{self.nombre}: T y H deben avanzar en el mismo sentido (una caliente "
                             "baja en ambas, una fría sube en ambas) y con calor distinto de cero")

    @classmethod
    def lineal(cls, nombre: str, T_ent: float, T_sal: float, CP: float, dT: float = 0.0,
               grupo: str = "") -> "Corriente":
        """Corriente de capacidad térmica constante CP [W/K], como las de los ejemplos de libro."""
        return cls(nombre, ((T_ent, CP * T_ent), (T_sal, CP * T_sal)), dT, grupo)

    @property
    def caliente(self) -> bool:
        return self.puntos[-1][1] < self.puntos[0][1]

    @property
    def Q(self) -> float:
        """Calor intercambiado [W], positivo."""
        return abs(self.puntos[-1][1] - self.puntos[0][1])

    @property
    def T_entrada(self) -> float:
        return self.puntos[0][0]

    @property
    def T_salida(self) -> float:
        return self.puntos[-1][0]

    def con_dT(self, dT: float) -> "Corriente":
        return replace(self, dT=dT)

    def tramos(self, desplazada: bool = True) -> list[tuple[float, float, float]]:
        """[(T_baja, T_alta, Q)] de cada tramo. T_baja = T_alta en un cambio de fase."""
        d = 0.0 if not desplazada else (-self.dT if self.caliente else self.dT)
        res = []
        for (T1, H1), (T2, H2) in zip(self.puntos, self.puntos[1:]):
            q = abs(H2 - H1)
            if q == 0.0:
                continue
            lo, hi = min(T1, T2) + d, max(T1, T2) + d
            if hi - lo < TOL_T:
                lo = hi = 0.5 * (lo + hi)
            res.append((lo, hi, q))
        return res


def con_dT_global(corrientes: list[Corriente], dT_min: float) -> list[Corriente]:
    """Las mismas corrientes con un ΔT_mín único (la mitad a cada lado)."""
    return [c.con_dT(dT_min / 2.0) for c in corrientes]


def _nodos(tramos: list[tuple[float, float, float]]) -> list[float]:
    Ts = sorted({t for lo, hi, _ in tramos for t in (lo, hi)}, reverse=True)
    nodos: list[float] = []
    for t in Ts:
        if not nodos or nodos[-1] - t > TOL_T:
            nodos.append(t)
    return nodos


def _calor(tramos, nodos) -> tuple[np.ndarray, np.ndarray]:
    """(calor sensible por intervalo, calor latente por nodo) de un grupo de tramos [W]."""
    n = np.asarray(nodos)
    sens, lat = np.zeros(max(len(n) - 1, 0)), np.zeros(len(n))
    for lo, hi, q in tramos:
        if lo == hi:
            lat[int(np.argmin(np.abs(n - lo)))] += q
        else:
            solape = np.minimum(n[:-1], hi) - np.maximum(n[1:], lo)
            sens += q / (hi - lo) * np.clip(solape, 0.0, None)
    return sens, lat


@dataclass(frozen=True)
class Intervalo:
    """Una fila de la tabla de problema (T desplazadas, K; calores en W)."""
    T_sup: float
    T_inf: float           # igual a T_sup si la fila es un cambio de fase
    Q_calientes: float
    Q_frias: float
    entra: float           # cascada corregida: calor que llega de arriba
    sale: float            # calor que pasa hacia abajo

    @property
    def neto(self) -> float:
        return self.Q_calientes - self.Q_frias


@dataclass
class ResultadoPinch:
    QH_min: float                     # W
    QC_min: float                     # W
    pliegues: list[float]             # K desplazados donde la cascada vale cero (vacío = sin pliegue)
    intervalos: list[Intervalo]
    gran_compuesta: list[tuple[float, float]]   # (T desplazada [K], calor de la cascada [W])
    corrientes: list[Corriente] = field(repr=False, default_factory=list)

    @property
    def T_pliegue(self) -> float | None:
        """Temperatura desplazada del pliegue (la más alta si hay varias)."""
        return self.pliegues[0] if self.pliegues else None

    @property
    def umbral(self) -> bool:
        """True si el problema es de umbral: solo hace falta un tipo de servicio."""
        escala = max(sum(c.Q for c in self.corrientes), 1.0)
        return min(self.QH_min, self.QC_min) < 1e-9 * escala

    def calor_en(self, T: float) -> float:
        """Calor de la cascada [W] a la temperatura desplazada T (bajo el salto si hay uno)."""
        g = self.gran_compuesta
        if T > g[0][0]:
            return self.QH_min
        for (T1, q1), (T2, q2) in zip(g, g[1:]):
            if T2 <= T <= T1 and T1 - T2 > TOL_T:
                return q1 + (q2 - q1) * (T1 - T) / (T1 - T2)
        return self.QC_min


def tabla_problema(corrientes: list[Corriente], tol_rel: float = 1e-6) -> ResultadoPinch:
    """Objetivos de energía por el algoritmo de la tabla de problema.

    tol_rel: la cascada se considera cero (pliegue) bajo esta fracción del calor total. Es 1e-6
    porque los puntos de operación se resuelven por iteración y traen ese orden de residuo."""
    if not corrientes:
        raise ValueError("No hay corrientes")
    cal = [t for c in corrientes if c.caliente for t in c.tramos()]
    fri = [t for c in corrientes if not c.caliente for t in c.tramos()]
    nodos = _nodos(cal + fri)
    sc, lc = _calor(cal, nodos)
    sf, lf = _calor(fri, nodos)
    # Filas de la tabla: en cada nodo, primero el cambio de fase y después el intervalo sensible.
    filas: list[tuple[float, float, float, float]] = []
    for i, T in enumerate(nodos):
        if lc[i] > 0 or lf[i] > 0:
            filas.append((T, T, float(lc[i]), float(lf[i])))
        if i < len(nodos) - 1:
            filas.append((T, nodos[i + 1], float(sc[i]), float(sf[i])))
    acum, minimo = 0.0, 0.0
    for _, _, qc, qf in filas:
        acum += qc - qf
        minimo = min(minimo, acum)
    QH = -minimo
    intervalos, gcc, q = [], [(filas[0][0], QH)], QH
    for Ts, Ti, qc, qf in filas:
        q_sal = q + qc - qf
        intervalos.append(Intervalo(Ts, Ti, qc, qf, q, q_sal))
        gcc.append((Ti, q_sal))
        q = q_sal
    escala = max(sum(c.Q for c in corrientes), 1.0)
    tol = tol_rel * escala
    # Un cero en un extremo de la cascada no es pliegue: es un problema de umbral (falta un servicio).
    pl: list[float] = []
    for T, v in gcc[1:-1]:
        if abs(v) <= tol and (not pl or pl[-1] - T > TOL_T):
            pl.append(T)
    return ResultadoPinch(QH, max(q, 0.0), pl, intervalos, gcc, list(corrientes))


def compuesta(corrientes: list[Corriente], caliente: bool, desplazada: bool = False,
              H0: float = 0.0) -> list[tuple[float, float]]:
    """Curva compuesta [(H [W], T [K])] desde el extremo frío, partiendo de H0.

    Suma, a cada temperatura, el calor de todas las corrientes del mismo tipo: es la corriente
    equivalente que las reemplaza a todas."""
    tr = [t for c in corrientes if c.caliente == caliente for t in c.tramos(desplazada)]
    if not tr:
        return []
    nodos = _nodos(tr)
    s, lat = _calor(tr, nodos)
    H, pts = H0, []
    for i in range(len(nodos) - 1, -1, -1):
        pts.append((H, nodos[i]))
        if lat[i] > 0:
            H += float(lat[i])
            pts.append((H, nodos[i]))
        if i > 0:
            H += float(s[i - 1])
    return pts


def curvas_compuestas(res: ResultadoPinch, desplazada: bool = False) -> tuple[list, list]:
    """(caliente, fría) ubicadas para que el solape sea la recuperación máxima: la fría parte en Q_C,mín."""
    return (compuesta(res.corrientes, True, desplazada),
            compuesta(res.corrientes, False, desplazada, H0=res.QC_min))
