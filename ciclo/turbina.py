"""Modelo de la turbina fuera de diseño: piezas por grupo de etapas (tarea T1.4, Hito 1).

Qué contiene
------------
1. Capacidad de tragado de un grupo de etapas: ley de la elipse de Stodola (ec. 1 del enunciado).
2. Corrección del rendimiento del grupo por relación de velocidades (u/c).
3. Corrección por humedad de Baumann (ec. 2 del enunciado).
4. Pérdida de escape de la última rueda BP en función de la velocidad anular (Spencer, Cotton y
   Cannon 1963, Tabla 3), escalada por semejanza cinemática a la máquina real.

Física de cada pieza (resumen; el detalle está en cada función)
---------------------------------------------------------------
- Un grupo de etapas se comporta como una tobera de muchas etapas: el caudal que deja pasar depende
  de las presiones de entrada y salida y del volumen específico de entrada. Stodola encontró que,
  con un número grande de etapas, ṁ²·(p_in·v_in) es proporcional a (p_in² - p_out²): una elipse
  en el plano (ṁ, p_in) para p_out fijo.
- El rendimiento de una etapa depende de la relación u/c entre la velocidad del álabe (fija, la
  turbina gira a 3000 rpm sincrónicas) y la velocidad del vapor (c ∝ raíz del salto isentrópico).
  Si el salto cambia, u/c se aleja del óptimo y el rendimiento cae como una parábola.
- Las gotas de agua en el vapor húmedo frenan el rotor y no se expanden: cada 1 % de humedad media
  resta ~a % de rendimiento (Baumann).
- El vapor sale de la última rueda con velocidad axial V_an; su energía cinética no hace trabajo.
  A bajo caudal, además, el último álabe ventila. Juntas forman la curva en U de pérdida de escape.

Convenciones: SI estricto (Pa, K, J/kg, m, m/s). Datos de literatura en parametros/*.toml.
Ninguna función devuelve NaN: fuera de rango se lanza PropiedadError.
"""
from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from propiedades import agua
from propiedades.agua import Estado, PropiedadError

# Conversiones de unidades de la fuente (SCC 1963 usa unidades inglesas). Son definiciones exactas,
# no supuestos: 1 ft = 0,3048 m; 1 Btu_IT/lb = 2326 J/kg; 1 in = 0,0254 m.
M_POR_FT = 0.3048
J_KG_POR_BTU_LB = 2326.0
M_POR_IN = 0.0254
S_POR_MIN = 60.0

_DIR_PARAM = Path(__file__).resolve().parent.parent / "parametros"


# ---------------------------------------------------------------------------
# 1. Stodola
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class GrupoStodola:
    """Constante de tragado de un grupo de etapas, obtenida de su punto de diseño.

    Forma general (válida también con vapor húmedo):
        ṁ = K · sqrt( (p_in² - p_out²) / (p_in · v_in) )
    Para un gas ideal p·v = R·T, y el cociente ṁ/ṁ0 se reduce exactamente a la ec. (1) del
    enunciado:  (ṁ/ṁ0)² = (p_in² - p_out²)/(p_in0² - p_out0²) · (p_in0·v_in0)/(p_in·v_in)
                        = (p_in² - p_out²)/(p_in0² - p_out0²) · T_in0/T_in.
    Usamos p·v y no T porque el vapor real no es gas ideal (Z = pv/RT cambia con p) y porque en
    la BP el vapor de entrada puede estar húmedo: ahí T queda fija en saturación y no representa
    el volumen específico, que es lo que de verdad controla el caudal.
    """
    nombre: str
    K: float          # kg·s⁻¹·(Pa·m³/kg)^½ / Pa  -> tal que ṁ queda en kg/s
    m0: float         # kg/s, caudal de diseño (solo para informar)
    p_in0: float      # Pa
    p_out0: float     # Pa

    @classmethod
    def desde_diseno(cls, nombre: str, m0: float, e_in0: Estado, p_out0: float) -> "GrupoStodola":
        if not (m0 > 0 and e_in0.p > p_out0 > 0):
            raise PropiedadError(f"Grupo {nombre}: diseño inválido (ṁ0={m0}, p_in0={e_in0.p}, p_out0={p_out0})")
        K = m0 / math.sqrt((e_in0.p**2 - p_out0**2) / (e_in0.p * e_in0.v))
        return cls(nombre, K, m0, e_in0.p, p_out0)

    def flujo(self, p_in: float, v_in: float, p_out: float) -> float:
        """Caudal que traga el grupo con esas presiones (kg/s)."""
        if not p_in > p_out > 0:
            raise PropiedadError(f"Grupo {self.nombre}: se requiere p_in > p_out > 0 (p_in={p_in}, p_out={p_out})")
        return self.K * math.sqrt((p_in**2 - p_out**2) / (p_in * v_in))

    def p_entrada(self, m: float, pv_in: float, p_out: float) -> float:
        """Presión de entrada que hace pasar el caudal m con p_out y p_in·v_in dados.

        Despeje de la elipse: p_in² = p_out² + (m/K)²·(p_in·v_in).
        Se despeja con el PRODUCTO p·v como dato y no con v, porque p·v casi no cambia con p (en un
        gas ideal es R·T); con v sola la iteración oscilaría (v ∝ 1/p). El solver actualiza p·v desde
        afuera con el estado en la nueva presión.
        """
        if m <= 0 or pv_in <= 0 or p_out <= 0:
            raise PropiedadError(f"Grupo {self.nombre}: m, p·v y p_out deben ser positivos")
        return math.sqrt(p_out**2 + (m / self.K) ** 2 * pv_in)


def stodola_razon_T(p_in: float, p_out: float, T_in: float, p_in0: float, p_out0: float, T_in0: float) -> float:
    """ṁ/ṁ0 según la ec. (1) del enunciado, en su forma con temperatura (para contraste)."""
    return math.sqrt((p_in**2 - p_out**2) / (p_in0**2 - p_out0**2)) * math.sqrt(T_in0 / T_in)


# ---------------------------------------------------------------------------
# 2. Corrección de rendimiento por relación de velocidades
# ---------------------------------------------------------------------------
def eta_por_velocidad(eta0: float, dhs0: float, dhs: float, k: float) -> float:
    """η del grupo cuando su salto isentrópico cambia de dhs0 a dhs.

    Física: la velocidad del vapor c ∝ sqrt(Δh_s) y la del álabe u es fija (3000 rpm). Para una
    etapa, η(ν) con ν = u/c es aproximadamente una parábola con máximo en el diseño:
        η/η0 = 1 - k·(1 - ν/ν0)²,     ν/ν0 = sqrt(Δh_s0/Δh_s)
    k = 1 es la parábola completa de la etapa ideal de acción (η ∝ 2ν/ν0 - (ν/ν0)²).
    En los grupos intermedios Stodola hace que la razón de presiones casi no cambie, así que Δh_s y
    η casi no cambian: la corrección actúa sobre todo en el primer y el último grupo.
    """
    if dhs <= 0 or dhs0 <= 0:
        raise PropiedadError(f"Salto isentrópico no positivo (dhs={dhs}, dhs0={dhs0})")
    nu = math.sqrt(dhs0 / dhs)
    eta = eta0 * (1.0 - k * (1.0 - nu) ** 2)
    if not 0.0 < eta <= 1.0:
        raise PropiedadError(f"η corregido fuera de (0,1]: {eta:.3f} (ν/ν0 = {nu:.3f})")
    return eta


# ---------------------------------------------------------------------------
# 3. Expansión de un grupo con corrección de Baumann
# ---------------------------------------------------------------------------
def expansion_baumann(e_in: Estado, p_out: float, eta_seco: float, a: float,
                      tol: float = 1e-10, max_iter: int = 50) -> tuple[Estado, float, float]:
    """Expansión de un grupo con η_húmedo = η_seco·(1 - a·ȳ)  (ec. 2 del enunciado).

    ȳ = humedad media del grupo = (y_entrada + y_salida)/2 (supuesto declarado: promedio aritmético
    de los extremos de la línea de expansión). Como y_salida depende de η, se itera (punto fijo;
    converge en 3-5 pasos porque η depende poco de ȳ).
    Devuelve (estado de salida, η aplicado, ȳ).
    """
    y_in = e_in.humedad
    eta = eta_seco
    y_med = y_in
    for _ in range(max_iter):
        e_out, _ = agua.expansion(e_in, p_out, eta)
        y_med = 0.5 * (y_in + e_out.humedad)
        eta_nuevo = eta_seco * (1.0 - a * y_med)
        if abs(eta_nuevo - eta) < tol:
            return agua.expansion(e_in, p_out, eta_nuevo)[0], eta_nuevo, y_med
        eta = eta_nuevo
    raise PropiedadError("La corrección de Baumann no convergió")


# ---------------------------------------------------------------------------
# 4. Pérdida de escape (Spencer, Cotton y Cannon 1963, Tabla 3)
# ---------------------------------------------------------------------------
@lru_cache(maxsize=None)
def _tabla_scc() -> dict:
    with open(_DIR_PARAM / "perdida_escape_scc.toml", "rb") as f:
        return tomllib.load(f)


@dataclass(frozen=True)
class EscapeBP:
    """Geometría de escape de la BP y su curva de pérdida.

    La curva de la fuente es de una máquina de referencia (columna de la Tabla 3). Para llevarla a
    nuestra máquina se usa semejanza cinemática: dos turbinas con triángulos de velocidades
    semejantes tienen la misma pérdida adimensional EL/U² a igual V/U, donde U es la velocidad del
    álabe en el diámetro medio. Eso respeta los dos extremos de la U:
      - caudal alto: EL ≈ V²/2, que no depende de U (el escalado lo deja intacto);
      - caudal bajo: la ventilación escala con U², como toda potencia de arrastre de un rotor.
    """
    n_flujos: int
    area_por_flujo: float     # m²
    largo_alabe: float        # m
    rpm: float
    columna: str              # columna de la Tabla 3 usada como referencia

    @property
    def area_total(self) -> float:
        return self.n_flujos * self.area_por_flujo

    @property
    def diametro_medio(self) -> float:
        """A = π·D_m·L para un anillo de álabes de largo L."""
        return self.area_por_flujo / (math.pi * self.largo_alabe)

    @property
    def U_medio(self) -> float:
        return math.pi * self.diametro_medio * self.rpm / S_POR_MIN

    def _ref(self) -> tuple[list[float], list[float], float]:
        t = _tabla_scc()
        col = t["columnas"][self.columna]
        V = [x * M_POR_FT for x in t["V_an_ft_s"]]
        EL = [x * J_KG_POR_BTU_LB for x in col["EL_Btu_lb"]]
        U_ref = math.pi * col["diametro_paso_in"] * M_POR_IN * col["rpm"] / S_POR_MIN
        return V, EL, U_ref

    def velocidad_anular(self, m_vapor: float, p_escape: float, humedad: float) -> float:
        """V_an = ṁ·v_g·(1 - y)/A  (definición de SCC: solo el vapor ocupa volumen)."""
        v_g = agua.desde_px(p_escape, 1.0).v
        return m_vapor * v_g * (1.0 - humedad) / self.area_total

    def perdida(self, V_an: float) -> float:
        """Pérdida de escape EL (J/kg) a la velocidad anular V_an (m/s), escalada a esta máquina."""
        V, EL, U_ref = self._ref()
        s = self.U_medio / U_ref
        x = V_an / s
        if not V[0] <= x <= V[-1]:
            raise PropiedadError(
                f"V_an = {V_an:.1f} m/s cae fuera de la Tabla 3 de SCC escalada "
                f"({V[0]*s:.1f}-{V[-1]*s:.1f} m/s); no se extrapola")
        # Interpolación lineal en la tabla (SCC: "use interpolation routine").
        for i in range(len(V) - 1):
            if V[i] <= x <= V[i + 1]:
                f = (x - V[i]) / (V[i + 1] - V[i])
                return s**2 * (EL[i] + f * (EL[i + 1] - EL[i]))
        raise PropiedadError("Interpolación de la pérdida de escape fallida")  # inalcanzable

    @staticmethod
    def h_UEEP(h_ELEP: float, EL: float, humedad: float) -> float:
        """Entalpía real al condensador: UEEP = ELEP + EL·0,87·(1 - 0,01Y)·(1 - 0,0065Y), Y en %.

        Con y en fracción: (1 - 0,01Y) = (1 - y) y (1 - 0,0065Y) = (1 - 0,65y).
        0,87 y las humedades son los factores de SCC (Figs. 16-18): el líquido no lleva la misma
        energía cinética que el vapor y parte de la pérdida se recupera en la capota.
        """
        t = _tabla_scc()["ueep"]
        return h_ELEP + EL * t["factor"] * (1.0 - humedad) * (1.0 - t["coef_humedad"] * humedad)
