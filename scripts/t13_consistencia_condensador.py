"""T1.3: verificación de consistencia del condensador (Sección 3 del enunciado).

Ejecutar desde la raíz del repositorio:   python scripts/t13_consistencia_condensador.py

Imprime cuatro resultados:
  1. El TTD que exigen los datos del enunciado (5 kPa, mar 13,5 °C, ΔT 8 K).
  2. La presión que daría un condensador con TTD "razonable" (2,8 a 6 K).
  3. Tres hipótesis de calibración del condensador (A, B, C) operadas con UA y caudal fijos
     en todo el rango estacional y de carga, con el flujo volumétrico de escape estimado.
  4. La presión mínima de condensación que respeta el +15 % de flujo volumétrico de escape.

Advertencias:
- El calor de diseño Q_DISENO, la salinidad y el TTD de referencia se leen de parametros/supuestos.toml.
  Q viene del balance calibrado de T1.2 (432 MW, cierre del 5/12/2026).
  El hallazgo central (punto 1 y 2) NO depende de Q: solo usa temperaturas.
- El flujo volumétrico de escape usa una línea de expansión ESTIMADA (cruce a 0,9 MPa,
  rendimientos 0,90 IP y 0,88 BP). Es orden de magnitud hasta que T1.2 y T1.4 la fijen.
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from parametros import UNIDAD, supuesto  # noqa: E402
from ciclo import condensador as C  # noqa: E402
from propiedades import agua as A
from propiedades import agua_mar as M

K = 273.15
U = UNIDAD

P_COND = U["diseno"]["p_condensacion_kPa"] * 1e3
T_MEDIA = U["agua_mar"]["T_media_C"] + K
T_MIN = U["agua_mar"]["T_min_C"] + K
T_MAX = U["agua_mar"]["T_max_C"] + K
DT_MAX = U["restricciones"]["dT_agua_mar_max_K"]
F_MAX = U["restricciones"]["flujo_admision_max_frac"]
F_MIN = U["restricciones"]["flujo_admision_min_frac"]
V_MAX = U["restricciones"]["flujo_vol_escape_max_frac"]

# --- Supuestos de esta verificación (declarados en parametros/supuestos.toml) -------------
Q_DISENO = supuesto("condensador", "Q_diseno_MW") * 1e6   # W, cierre A de T1.2 (incluye escape TBAA)
S = M.salinidad_declarada()                                # kg/kg, 33,8 g/kg (T1.1c)
TTD_REFERENCIA = supuesto("condensador", "TTD_referencia_K")  # K, condensador de referencia (hipótesis B)


def linea_expansion_estimada():
    """Estado de cruce IP->BP estimado, para el volumen específico de escape."""
    e_rh = A.desde_pT(3.06e6, 538.0 + K)          # recalentado con ~10 % de pérdida
    e_x, _ = A.expansion(e_rh, 0.9e6, 0.90)
    return lambda p: A.expansion(e_x, p, 0.88)[0]


def biseccion(f, a, b, n=60):
    for _ in range(n):
        c = 0.5 * (a + b)
        if f(a) * f(c) <= 0:
            b = c
        else:
            a = c
    return 0.5 * (a + b)


def caudal_mar() -> float:
    """Caudal de circulación constante: ΔT = 8 K a 105 % de flujo con el peor mar."""
    return min(M.caudal_para_dT(F_MAX * Q_DISENO, T, DT_MAX, S=S) for T in (T_MIN, T_MEDIA, T_MAX))


def hipotesis() -> list[dict]:
    """Las tres hipótesis de calibración del condensador, operadas en todo el rango.

    Cada hipótesis fija un UA (constante) con un criterio distinto; luego se recorre mar
    (11; 13,5; 16,5 °C) × carga (40; 100; 105 %) y se guarda el peor caso de cada restricción.
    Es la fila que va a la tabla del informe (salidas/tablas_hito1.py).
    """
    m_cw = caudal_mar()
    dT_d = M.T_salida(Q_DISENO, m_cw, T_MEDIA, S=S) - T_MEDIA
    escape = linea_expansion_estimada()
    v_d = escape(P_COND).v
    criterios = [
        ("A", "5 kPa en diseño (mar 13,5 °C)", P_COND, T_MEDIA),
        ("B", f"TTD {TTD_REFERENCIA:g} K en diseño".replace(".", ","),
         C.presion_con_TTD(T_MEDIA, dT_d, TTD_REFERENCIA), T_MEDIA),
        ("C", "5 kPa en verano (mar 16,5 °C)", P_COND, T_MAX),
    ]
    UA = {k: C.UA_desde_punto(Q_DISENO, m_cw, T, p, S) for k, _, p, T in criterios}
    filas = []
    for k, texto, _, _ in criterios:
        V_max, dT_max, p_dis = 0.0, 0.0, {}
        for T in (T_MIN, T_MEDIA, T_MAX):
            for f in (F_MIN, 1.0, F_MAX):
                r = C.presion_condensacion(f * Q_DISENO, m_cw, T, UA[k], S)
                V_max = max(V_max, f * escape(r.p).v / v_d)
                dT_max = max(dT_max, r.diag.dT)
                if f == 1.0:
                    p_dis[T] = r
        viola = []
        if V_max > V_MAX:
            viola.append(f"V escape {V_max * 100:.0f} % > {V_MAX * 100:.0f} %")
        # El caudal se dimensiona para ΔT = 8 K justo en el peor caso: la diferencia de ~0,004 K
        # viene de que caudal_para_dT usa cp medio y presion_condensacion el balance en entalpía.
        if dT_max > DT_MAX + 0.01:
            viola.append(f"ΔT mar {dT_max:.2f} K > {DT_MAX:g} K")
        filas.append(dict(hip=k, criterio=texto, UA=UA[k], UA_rel=UA[k] / UA["B"],
                          TTD=p_dis[T_MEDIA].diag.TTD, p_min=p_dis[T_MIN].p, p_med=p_dis[T_MEDIA].p,
                          p_max=p_dis[T_MAX].p, V_max=V_max, dT_max=dT_max,
                          veredicto="cumple" if not viola else "; ".join(viola)))
    return filas


def main() -> None:
    print("1) TTD exigido por los datos del enunciado (ΔT = 8 K)")
    for T in (T_MIN, T_MEDIA, T_MAX):
        d = C.diagnostico_temperaturas(P_COND, T, DT_MAX)
        print(f"   mar {T-K:4.1f} °C: T_sat={d.T_sat-K:.2f} °C  TTD={d.TTD:5.2f} K  "
              f"ε={d.eps:.3f}  NTU={d.NTU:.3f}")
    T_req = A.T_sat(P_COND) - DT_MAX - TTD_REFERENCIA
    print(f"   Mar necesario para 5 kPa con TTD {TTD_REFERENCIA} K: {T_req-K:.1f} °C "
          f"(máximo estacional {T_MAX-K:.1f} °C)")

    print("\n2) Presión con TTD razonable y ΔT = 8 K [kPa]")
    for ttd in (2.8, 4.0, 5.0, 6.0):
        ps = [C.presion_con_TTD(T, DT_MAX, ttd) / 1e3 for T in (T_MIN, T_MEDIA, T_MAX)]
        print(f"   TTD {ttd:3.1f} K: " + "  ".join(f"{p:4.2f}" for p in ps))

    # Caudal constante: ΔT = 8 K a 105 % de flujo (Q ≈ 1,05 Q_diseño), el peor mar
    m_cw = caudal_mar()
    dT_d = M.T_salida(Q_DISENO, m_cw, T_MEDIA, S=S) - T_MEDIA
    print(f"\n3) Caudal de circulación {m_cw:,.0f} kg/s  (ΔT a 100 % = {dT_d:.2f} K)")
    escape = linea_expansion_estimada()
    v_d = escape(P_COND).v
    hip = {
        "A: 5 kPa en diseño (mar 13,5 °C)": C.UA_desde_punto(Q_DISENO, m_cw, T_MEDIA, P_COND, S),
        "B: condensador razonable, TTD 4,5 K": C.UA_desde_punto(
            Q_DISENO, m_cw, T_MEDIA, C.presion_con_TTD(T_MEDIA, dT_d, TTD_REFERENCIA), S),
        "C: 5 kPa en verano (mar 16,5 °C)": C.UA_desde_punto(Q_DISENO, m_cw, T_MAX, P_COND, S),
    }
    UA_B = hip["B: condensador razonable, TTD 4,5 K"]
    for nombre, UA in hip.items():
        print(f"   {nombre}: UA = {UA/1e6:.1f} MW/K ({UA/UA_B:.2f} del de B)")
        for T in (T_MIN, T_MEDIA, T_MAX):
            for f in (F_MIN, 1.0, F_MAX):
                r = C.presion_condensacion(f * Q_DISENO, m_cw, T, UA, S)
                V = f * escape(r.p).v / v_d     # flujo de escape ∝ carga (aprox.)
                marca = "  <-- excede +15 %" if V > V_MAX else ""
                print(f"      mar {T-K:4.1f} °C, carga {f:4.2f}: p={r.p/1e3:4.2f} kPa  "
                      f"TTD={r.diag.TTD:5.2f} K  ΔT={r.diag.dT:4.2f} K  V/Vd≈{V:4.2f}{marca}")

    print("\n4) Presión mínima que respeta V/Vd ≤ 1,15 (línea de expansión estimada)")
    for f in (1.0, F_MAX):
        p = biseccion(lambda p: f * escape(p).v / v_d - V_MAX, 2e3, 6e3)
        print(f"   carga {f:4.2f}: p ≥ {p/1e3:.2f} kPa")


if __name__ == "__main__":
    main()
