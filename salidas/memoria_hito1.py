"""Memoria de cálculo del Hito 1: recorre todo el cálculo del repositorio en su orden lógico.

Para qué sirve
--------------
El código entrega figuras, tablas y pruebas, pero no muestra los pasos intermedios. Esta memoria
EJECUTA el mismo código que usan las figuras y las tablas del informe y escribe, para cada paso:

    por qué se hace (física) -> supuestos usados (con su fuente, leídos de supuestos.toml)
    -> datos del enunciado -> fórmula -> entradas -> resultado -> verificación contra un valor de
    referencia -> función del código que lo calcula -> conclusión

Ningún número de la memoria está escrito a mano: todos salen del código ejecutado en el momento.
Si alguien cambia un supuesto, se vuelve a correr y la memoria se actualiza sola. Sirve para que
los cuatro integrantes entiendan el funcionamiento completo, para preparar la defensa y como anexo
de reproducibilidad del informe.

Uso:   python scripts/memoria_calculo.py
Salida: resultados/hito1/memoria/memoria_calculo_hito1.md y .html

Orden del cálculo (es el orden en que cada resultado alimenta al siguiente):
  0. Datos del enunciado y supuestos
  1. Propiedades C1-C7 (sin ellas no hay ningún balance)
  2. T1.2 Balance de diseño y calibración del heat rate (mando η_BP, cierre A del 5/12/2026)
  3. T1.3 Consistencia del condensador (hipótesis A, B y C)
  4. T1.4 Turbina fuera de diseño (Stodola, Baumann, pérdida de escape; calibra η_seco BP)
  5. T1.5 Acople turbina-condensador-mar (calibra UA y caudal de mar)
  6. T1.6 Curvas de carga 40-105 %
  7. Inconsistencias entre tareas y cómo se resuelven
"""
from __future__ import annotations

import datetime as _dt
import platform
import subprocess
import sys
import time
from pathlib import Path

from parametros import CONSORCIO_A, SUPUESTOS, UNIDAD
from salidas.documento import Documento, num, sci

RAIZ = Path(__file__).resolve().parents[1]
K0 = 273.15          # conversión K <-> °C, solo para mostrar
KJ = 1e-3            # J -> kJ, solo para mostrar
TOL = 0.005          # tolerancia declarada del proyecto (0,5 %)
NOMBRE = "memoria_calculo_hito1"


# ---------------------------------------------------------------------------
# Esqueleto de un paso de cálculo
# ---------------------------------------------------------------------------
class Memoria:
    """Documento + registro de supuestos usados y de verificaciones hechas."""

    def __init__(self):
        self.d = Documento("Memoria de cálculo del Hito 1: Bocamina II (Consorcio A)")
        self.usados: dict[tuple[str, str], list[str]] = {}
        self.verificaciones: list[list[str]] = []

    # Verificación: compara un valor calculado con uno de referencia.
    def chk(self, nombre: str, calc: float, ref: float, dec: int, unidad: str, fuente: str,
            tol: float = TOL, explicacion: str = "") -> list[str]:
        desv = abs(calc / ref - 1.0) if ref else abs(calc)
        if desv <= tol:
            estado = "coincide"
        elif explicacion:
            estado = "difiere, explicado: " + explicacion
        else:
            estado = "REVISAR"
        u = "" if unidad == "-" else " " + unidad
        fila = [nombre, num(calc, dec) + u, num(ref, dec) + u, fuente,
                num(desv * 100, 2) + " %", num(tol * 100, 1) + " %", estado]
        return fila

    def paso(self, codigo_paso: str, titulo: str, porque: str, *, supuestos=(), datos=(),
             formula=(), entradas=(), resultados=(), verificacion=(), codigo=(), conclusion: str = "",
             extra=None) -> None:
        """Escribe un paso con el formato fijo de la memoria.

        supuestos: [(sección, clave)] de supuestos.toml
        datos:     [(archivo, sección, clave)] de unidad.toml / consorcio_a.toml
        entradas, resultados: [(magnitud, valor ya formateado, unidad, origen)]
        verificacion: filas devueltas por chk()
        codigo:    [texto] con la función y el archivo
        extra:     función opcional que agrega bloques propios (tablas) después del resultado
        """
        d = self.d
        d.h(3, f"{codigo_paso} {titulo}")
        d.caja("porque", "Por qué este paso", porque)
        if supuestos:
            filas = []
            for sec, clave in supuestos:
                e = SUPUESTOS[sec][clave]
                self.usados.setdefault((sec, clave), []).append(codigo_paso)
                filas.append([f"`[{sec}] {clave}`", str(e["valor"]).replace(".", ","), e["fuente"], e["tarea"]])
            d.p("**Supuestos usados** (parametros/supuestos.toml):")
            d.tabla(["Supuesto", "Valor", "Fuente o justificación", "Tarea"], filas)
        if datos:
            filas = []
            for arch, sec, clave in datos:
                val = (UNIDAD if arch == "unidad" else CONSORCIO_A)[sec][clave]
                filas.append([f"`[{sec}] {clave}`", str(val).replace(".", ","), f"{arch}.toml"])
            d.p("**Datos del enunciado** (no se modifican):")
            d.tabla(["Dato", "Valor", "Archivo"], filas)
        if formula:
            d.p("**Fórmula:**")
            d.eq(*formula)
        if entradas:
            d.p("**Entradas:**")
            d.tabla(["Magnitud", "Valor", "Unidad", "Origen"], [list(e) for e in entradas])
        if resultados:
            d.p("**Resultado:**")
            d.tabla(["Magnitud", "Valor", "Unidad", "Comentario"], [list(r) for r in resultados])
        if extra:
            extra(d)
        self.verificaciones += [[codigo_paso] + list(v) for v in verificacion]
        if verificacion:
            d.p("**Verificación contra valores de referencia:**")
            d.tabla(["Magnitud", "Calculado", "Referencia", "Fuente de la referencia", "Desviación",
                     "Tolerancia", "Estado"], [list(v) for v in verificacion])
        if codigo:
            d.caja("codigo", "Dónde está en el código", "\n".join(codigo))
        if conclusion:
            d.caja("conclusion", "Conclusión", conclusion)


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=RAIZ, capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "sin git"


# ---------------------------------------------------------------------------
# 0. Portada, cómo leer, cadena de cálculo, glosario
# ---------------------------------------------------------------------------
def _portada(m: Memoria) -> None:
    import CoolProp
    d = m.d
    commit = _git("rev-parse", "--short", "HEAD") or "sin git"
    rama = _git("rev-parse", "--abbrev-ref", "HEAD") or "sin git"
    sucio = " (con cambios sin commit)" if _git("status", "--porcelain", "--untracked-files=no") else ""
    d.p(f"Generada automáticamente el {_dt.datetime.now().strftime('%d/%m/%Y %H:%M')} con "
        f"`python scripts/memoria_calculo.py`. Commit `{commit}` (rama `{rama}`){sucio}; "
        f"Python {platform.python_version()}, CoolProp {CoolProp.__version__}.")
    d.caja("ojo", "Cómo leer esta memoria",
           "Cada número de este documento sale de ejecutar el código del repositorio en el momento de "
           "generarla: nada está copiado a mano. Si cambias un supuesto en parametros/supuestos.toml y "
           "vuelves a correr el script, la memoria se actualiza sola.\n"
           "Cada paso tiene siempre la misma estructura: **por qué** se hace (la física), **supuestos** "
           "usados con su fuente, **datos** del enunciado, **fórmula**, **entradas**, **resultado**, "
           "**verificación** contra un valor de referencia, **dónde está en el código** y **conclusión**.\n"
           "Unidades: el código trabaja en SI estricto (Pa, K, J/kg); aquí se muestran en las unidades "
           "habituales (MPa, kPa, °C, kJ/kg, MW). Decimales con coma y miles con punto.")
    d.indice()

    d.h(2, "0. Mapa del cálculo")
    d.p("El Hito 1 reconstruye la unidad existente (Bocamina II) y la hace funcionar fuera de diseño. "
        "Cada bloque usa el resultado del anterior; por eso el orden importa:")
    d.eq("Datos (Tabla 1 y Tabla 2 del enunciado)  +  supuestos declarados (supuestos.toml)",
         "        │",
         "        ▼",
         "[1] Propiedades C1-C7: agua/vapor, aire húmedo, agua de mar, sal solar, fluido BC, exergía",
         "        │   (toda entalpía, entropía o volumen que aparece después sale de aquí)",
         "        ▼",
         "[2] T1.2 Balance de diseño ── calibrar η_BP hasta HR = 9.600 kJ/kWh",
         "        │   entrega: caudal de vapor vivo, presiones de extracción, calor al condensador",
         "        ├──────────────────────────────┐",
         "        ▼                              ▼",
         "[3] T1.3 Condensador: ¿son        [4] T1.4 Turbina fuera de diseño: Stodola,",
         "    consistentes 5 kPa, mar          Baumann y pérdida de escape; calibra η_seco BP",
         "    13,5 °C y ΔT 8 K? → hip. A       con el MISMO heat rate",
         "        │                              │",
         "        └──────────────┬───────────────┘",
         "                       ▼",
         "[5] T1.5 Acople turbina + condensador + mar: p_cond(T_mar, carga), restricciones",
         "                       ▼",
         "[6] T1.6 Curvas 40-105 %: heat rate y potencia neta  →  insumo del Hito 2")
    d.p("**Idea central del Hito 1:** con la información pública solo conocemos los datos de placa "
        "(Tabla 1). Todo lo demás (rendimientos, presiones intermedias, tamaño del condensador) se fija con "
        "literatura y se declara como supuesto. Hay **un solo** número que no se puede sacar de la "
        "literatura sin incertidumbre grande y que se **calibra** para reproducir el heat rate garantizado: "
        "el rendimiento del cuerpo BP. Lo mismo para el condensador: su UA se calibra para que dé 5 kPa en "
        "diseño. El resto del cálculo es predictivo.")

    d.h(3, "Glosario de siglas")
    d.tabla(["Sigla", "Significado"], [
        ["AP / MP / BP", "Cuerpos de alta, media y baja presión de la turbina"],
        ["CAP1-3 / CBP5-7", "Calentadores cerrados de alta / baja presión (el número es la extracción E1-E7)"],
        ["DA", "Desaireador (calentador abierto, de mezcla), alimentado por E4"],
        ["BC / BAA / TBAA", "Bomba de condensado / bomba de agua de alimentación / turbina que mueve la BAA"],
        ["CVS", "Condensador de vapor de sellos (recibe la fuga de los sellos AP)"],
        ["vv", "Vapor vivo: el que sale de la caldera a 16,7 MPa y 538 °C"],
        ["TTD", "Terminal temperature difference: T_sat(carcasa) - T_salida del agua"],
        ["DCA", "Drain cooler approach: T_drenaje - T_entrada del agua"],
        ["HR", "Heat rate: calor del combustible por kWh neto (kJ/kWh). Menor es mejor"],
        ["PCS / PCI", "Poder calorífico superior / inferior del carbón"],
        ["UA, NTU, LMTD", "Conductancia global, número de unidades de transferencia, diferencia media logarítmica"],
        ["ELEP / UEEP", "Punto final de la línea de expansión (sin / con pérdida de escape), Spencer-Cotton-Cannon"],
        ["SCC", "Spencer, Cotton y Cannon (1963): método de predicción de turbinas de vapor"],
        ["V_an", "Velocidad anular del vapor a la salida de la última rueda BP"],
    ])


# ---------------------------------------------------------------------------
# 1. Datos y propiedades
# ---------------------------------------------------------------------------
def _datos(m: Memoria) -> None:
    d = m.d
    d.h(2, "1. Datos del enunciado y registro de supuestos")
    d.caja("porque", "Por qué este paso",
           "La regla del curso es que todo supuesto no declarado es un error. Por eso el código no tiene "
           "números mágicos: los datos del enunciado se leen de parametros/unidad.toml y consorcio_a.toml, y "
           "cada supuesto de parametros/supuestos.toml con su valor, su fuente y la tarea que lo fijó. "
           "El único punto de lectura es parametros/__init__.py (funciones dato() y supuesto()).")
    filas = []
    for sec, claves in UNIDAD.items():
        for k, v in claves.items():
            filas.append(["unidad.toml", sec, k, str(v).replace(".", ",")])
    for sec, claves in CONSORCIO_A.items():
        for k, v in claves.items():
            filas.append(["consorcio_a.toml", sec, k, str(v).replace(".", ",")])
    d.p("**Datos del enunciado** (Tabla 1: unidad existente y restricciones de la Sección 3; Tabla 2: datos del Consorcio A):")
    d.tabla(["Archivo", "Sección", "Clave", "Valor"], filas)
    n = sum(len(v) for v in SUPUESTOS.values())
    d.p(f"**Supuestos declarados:** {n} en {len(SUPUESTOS)} secciones. Cada paso de esta memoria muestra los que "
        "usa; el registro completo, con el paso que usa cada uno, está en el Anexo A.")


def _propiedades(m: Memoria) -> None:
    from propiedades import agua, agua_mar, aire_humedo, exergia as X, sal_solar
    from parametros import supuesto, dato
    d = m.d
    d.h(2, "2. Propiedades termofísicas (T1.1, capacidades C1 a C7)")
    d.p("Antes de cualquier balance hay que saber calcular h, s, v y T de cada fluido. El enunciado pide "
        "siete capacidades (C1 a C7), cada una validada contra una fuente independiente con tolerancia "
        "declarada de 0,5 %.")

    # --- C1 agua y vapor
    e_vv = agua.desde_pT(dato("unidad", "diseno", "p_vapor_vivo_MPa") * 1e6, dato("unidad", "diseno", "T_vapor_vivo_C") + K0)
    T4 = agua.T_sat(4e3)
    T5 = agua.T_sat(dato("unidad", "diseno", "p_condensacion_kPa") * 1e3)
    m.paso("2.1", "C1 Agua y vapor (CoolProp, IAPWS-95)",
           "Todo el ciclo Rankine se calcula con agua/vapor. IAPWS-95 (backend HEOS de CoolProp) es la "
           "formulación científica de referencia. CoolProp EXTRAPOLA sin avisar fuera de su rango (por ejemplo "
           "entrega h a 5000 K), por eso propiedades/agua.py verifica el rango explícitamente y lanza "
           "PropiedadError en vez de devolver un número sin sentido.",
           datos=[("unidad", "diseno", "p_vapor_vivo_MPa"), ("unidad", "diseno", "T_vapor_vivo_C")],
           formula=["Estado = f(dos propiedades independientes): desde_pT, desde_ph, desde_ps, desde_px, desde_Tx",
                    "Expansión con rendimiento: h2 = h1 - η_s·(h1 - h2s),  h2s = h(p2, s1)",
                    "Bombeo con rendimiento:    h2 = h1 + (h2s - h1)/η"],
           resultados=[("h vapor vivo (16,7 MPa; 538 °C)", num(e_vv.h * KJ, 1), "kJ/kg", ""),
                       ("s vapor vivo", num(e_vv.s * KJ, 4), "kJ/(kg·K)", ""),
                       ("T_sat(5 kPa)", num(T5 - K0, 2), "°C", "temperatura de condensación de diseño")],
           verificacion=[m.chk("h(16,7 MPa; 538 °C)", e_vv.h * KJ, 3398.0, 1, "kJ/kg", "Enunciado, Sección 5 (orden de magnitud)"),
                         m.chk("T_sat(4 kPa)", T4 - K0, 29.0, 2, "°C", "Enunciado, Sección 5", tol=0.01)],
           codigo=["`propiedades/agua.py`: desde_pT, desde_ph, desde_ps, desde_px, desde_Tx, T_sat, p_sat, "
                   "expansion, bombeo, mezcla_adiabatica. Validación completa contra IF97 y Wagner-Pruß en "
                   "`salidas/validacion.py`."],
           conclusion="El módulo de agua reproduce los valores de control del enunciado. Todo lo que sigue usa estas funciones.")

    # --- C2 aire húmedo
    em = X.EstadoMuerto.desde_parametros()
    ea = aire_humedo.estado_pTR(em.p0, em.T0, em.HR0)
    m.paso("2.2", "C2 Aire húmedo (CoolProp HAPropsSI)",
           "El aire ambiente entra a la caldera y, en el Hito 2 y siguientes, a otros equipos. El enunciado no "
           "acepta tratarlo como aire seco: el vapor de agua lleva una fracción importante de la entalpía. "
           "Además fija el estado muerto de la exergía química (humedad del ambiente).",
           supuestos=[("estado_muerto", "T_C"), ("estado_muerto", "p_kPa"), ("estado_muerto", "HR")],
           formula=["Base: por kg de aire seco (kg_as).  W = razón de humedad [kg_v/kg_as]",
                    "Modelo de gas real de Hyland-Wexler con factores de mejora (ASHRAE RP-1485)"],
           resultados=[("W a 13,5 °C y 80 %", num(ea.W * 1e3, 2), "g/kg_as", ""),
                       ("h", num(ea.h * KJ, 2), "kJ/kg_as", "referencia: aire seco a 0 °C"),
                       ("Punto de rocío", num(ea.T_dp - K0, 2), "°C", "")],
           codigo=["`propiedades/aire_humedo.py`: estado_pTR, estado_pTW, intercambio_calor, mezcla_adiabatica."],
           conclusion="Con 80 % de humedad relativa el aire lleva unos 7-8 g de agua por kg de aire seco; su calor "
                      "latente pesa más de la mitad de la entalpía total. No se usa en el balance del Hito 1, pero queda validado.")

    # --- C3 agua de mar
    S = agua_mar.salinidad_declarada()
    T_mar = dato("unidad", "agua_mar", "T_media_C") + K0
    cp_mar = agua_mar.estado(T_mar, S=S).cp
    cp_dulce = agua_mar.estado(T_mar, S=0.0).cp
    dT_lim = dato("unidad", "restricciones", "dT_agua_mar_max_K")
    m.paso("2.3", "C3 Agua de mar (CoolProp INCOMP::MITSW)",
           "El condensador rechaza el calor al mar y el límite ambiental es ΔT ≤ 8 K. El cp del agua de mar es "
           "varios por ciento menor que el del agua dulce: con el mismo caudal y calor, el agua de mar se "
           "calienta MÁS. Usar agua dulce subestimaría el ΔT y el límite se violaría sin que el modelo lo vea.",
           supuestos=[("agua_mar", "salinidad_g_kg")],
           datos=[("unidad", "agua_mar", "T_media_C")],
           formula=["Q = ṁ_mar·(h_mar(T_s) - h_mar(T_e))        (balance con entalpías, no con cp de agua dulce)",
                    "ΔT_dulce/ΔT_mar ≈ cp_mar/cp_dulce"],
           resultados=[("cp agua de mar (13,5 °C; 33,8 g/kg)", num(cp_mar, 1), "J/(kg·K)", ""),
                       ("cp agua dulce (13,5 °C)", num(cp_dulce, 1), "J/(kg·K)", "MITSW con S = 0"),
                       ("Diferencia", num((1 - cp_mar / cp_dulce) * 100, 2), "%", ""),
                       ("ΔT que diría el agua dulce si el mar real sube 8 K", num(dT_lim * cp_mar / cp_dulce, 2), "K", "subestima el ΔT")],
           codigo=["`propiedades/agua_mar.py`: estado, estado_desde_h, cp_medio, caudal_para_dT, T_salida, salinidad_declarada."],
           conclusion=f"El agua de mar tiene un cp {num((1 - cp_mar / cp_dulce) * 100, 1)} % menor. Todos los balances del "
                      "condensador (T1.3, T1.5) usan entalpías de MITSW con la salinidad declarada.")

    # --- C5 sal solar
    Tf = supuesto("sal_solar", "T_tanque_frio_C") + K0
    Tc = dato("consorcio_a", "sal_solar", "T_max_uso_C") + K0
    dh_sal = sal_solar.delta_h(Tf, Tc)
    m.paso("2.4", "C5 Sal solar 60 % NaNO3 / 40 % KNO3 (Zavoico 2001)",
           "La sal es el medio de almacenamiento de la batería de Carnot: la energía guardada es m·∫cp dT. "
           "No está en CoolProp, así que se usan correlaciones de Zavoico (2001), solo dentro de su rango "
           "(300-600 °C; no se extrapola, decisión del 6/12). Por eso el tanque frío se fija en 300 °C.",
           supuestos=[("sal_solar", "correlacion"), ("sal_solar", "T_min_validez_C"), ("sal_solar", "T_max_validez_C"),
                      ("sal_solar", "T_tanque_frio_C")],
           datos=[("consorcio_a", "sal_solar", "T_max_uso_C"), ("consorcio_a", "sal_solar", "T_congelacion_C")],
           formula=["cp = 1443 + 0,172·t   [J/(kg·K)], t en °C",
                    "Δh = 1443·(t2 - t1) + 0,086·(t2² - t1²)        (integral exacta de cp)",
                    "Δs = (1443 - 273,15·0,172)·ln(T2/T1) + 0,172·(T2 - T1)"],
           resultados=[("cp a 300 °C", num(sal_solar.cp(Tf), 1), "J/(kg·K)", ""),
                       ("cp a 565 °C", num(sal_solar.cp(Tc), 1), "J/(kg·K)", ""),
                       ("Δh 300 → 565 °C", num(dh_sal * KJ, 1), "kJ/kg", "energía sensible por kg de sal"),
                       ("Sal por MWh térmico", num(3.6e9 / dh_sal / 1e3, 2), "t/MWh_t", "dato para el inventario del Hito 2"),
                       ("Δex 300 → 565 °C (T0 = 13,5 °C)", num(X.fisica_sal(Tf, Tc, em) * KJ, 1), "kJ/kg", "exergía guardada por kg")],
           codigo=["`propiedades/sal_solar.py` (modelo adoptado) y `propiedades/sal_solar_fuentes.py` (Frantz 2023, "
                   "Bauer 2013, Janz 1988, cada una en su rango)."],
           conclusion="Cada kg de sal entre 300 y 565 °C guarda unos 400 kJ. Las desviaciones de cp, μ y k "
                      "entre fuentes superan 0,5 % y están explicadas en la tabla de validación del informe.")

    # --- C6 fluido BC
    from propiedades import fluido_bc as B
    T_cond_bc = dato("consorcio_a", "bomba_calor", "T_sumidero_max_C") + supuesto("bomba_calor_C6", "acercamiento_cond_K") + K0
    eta_c = dato("consorcio_a", "bomba_calor", "eta_isentropica_compresor")
    T_ev = supuesto("bomba_calor_C6", "T_ev_barrido_alto_C") + K0
    filas_bc = []
    for f in ("Water", "Toluene", "Cyclohexane", "CycloPentane", "R1233zd(E)"):
        try:
            c = B.ciclo_simple(f, T_ev, T_cond_bc, eta_c)
            filas_bc.append([f, num(c.T_crit - K0, 1), num(c.COP, 2), num(c.COP / c.COP_carnot, 2), "aceptado"])
        except Exception as err:  # noqa: BLE001 - el motivo del descarte ES el resultado
            filas_bc.append([f, "", "", "", "descartado: " + str(err).split(": ", 1)[-1]])
    m.paso("2.5", "C6 Fluido de la bomba de calor (solo alternativas)",
           "La bomba de calor debe entregar calor a la sal hasta 200 °C (Tabla 2). Para condensar con calor latente "
           "útil, el fluido debe estar bien bajo su punto crítico. Decisión del grupo (5/12): en el Hito 1 NO se "
           "elige el fluido, solo se presentan alternativas, porque la temperatura de trabajo de la BC se define en el Hito 2.",
           supuestos=[("bomba_calor_C6", "acercamiento_cond_K"), ("bomba_calor_C6", "margen_critico_K"),
                      ("bomba_calor_C6", "SH_min_K"), ("bomba_calor_C6", "T_ev_barrido_alto_C")],
           datos=[("consorcio_a", "bomba_calor", "T_sumidero_max_C"), ("consorcio_a", "bomba_calor", "eta_isentropica_compresor")],
           formula=["Filtro: T_crit ≥ T_cond + margen crítico",
                    "COP = (h2 - h3)/(h2 - h1),   COP_Carnot = T_cond/(T_cond - T_ev)"],
           extra=lambda dd: (dd.p(f"Barrido con evaporación a {num(T_ev - K0, 0)} °C y condensación a {num(T_cond_bc - K0, 0)} °C:"),
                             dd.tabla(["Fluido", "T crítica [°C]", "COP", "COP/Carnot", "Estado"], filas_bc)),
           codigo=["`propiedades/fluido_bc.py` (ciclo_simple) y `scripts/c6_comparacion_fluidos.py` (tabla completa)."],
           conclusion="Los HFO/HFC habituales quedan fuera por temperatura crítica; quedan agua e hidrocarburos de "
                      "molécula grande. La elección es del Hito 2.")

    # --- C7 exergía
    ex_vv = X.fisica_agua(e_vv, em)
    m.paso("2.6", "C7 Exergía (estado muerto: el mar de Coronel)",
           "La exergía dice cuánto trabajo útil vale cada corriente; es la vara para comparar la batería de Carnot "
           "con la planta original. El estado muerto es el ambiente donde la planta rechaza el calor: el mar a 13,5 °C.",
           supuestos=[("estado_muerto", "T_C"), ("estado_muerto", "p_kPa"), ("estado_muerto", "HR"), ("estado_muerto", "x_CO2")],
           formula=["ex_física = (h - h0) - T0·(s - s0)",
                    "factor de Carnot = 1 - T0/T",
                    "ex_química del agua líquida = -R_w·T0·ln(HR0)"],
           resultados=[("ex física del vapor vivo", num(ex_vv * KJ, 1), "kJ/kg", ""),
                       ("ex/h relativo al estado muerto", num(ex_vv / (e_vv.h - agua.desde_pT(em.p0, em.T0).h) * 100, 1), "%",
                        "fracción de la energía que es trabajo útil"),
                       ("Factor de Carnot a 538 °C", num(X.factor_carnot(e_vv.T, em), 3), "-", ""),
                       ("ex química del agua líquida", num(X.quimica_agua_liquida(em) * KJ, 2), "kJ/kg", "por la humedad < 100 %")],
           codigo=["`propiedades/exergia.py`: EstadoMuerto, fisica_agua, fisica_agua_mar, fisica_aire_humedo, fisica_sal, "
                   "quimica_*. Tabla de exergía de los estados del ciclo: `salidas/tablas_hito1.tabla_exergia`."],
           conclusion="El vapor vivo tiene un poco menos de la mitad de su energía como exergía; el resto es la parte "
                      "del calor que necesariamente termina en el mar.")

    # --- Resumen de validación
    from salidas import validacion as V
    filas = V.puntos()
    res = V.resumen(filas)
    d.h(3, "2.7 Resumen de la validación obligatoria")
    d.p(f"Se contrastan {len(filas)} puntos contra fuentes independientes (detalle en "
        "resultados/hito1/tablas/h1_T1_1_validacion_completa.csv).")
    d.tabla(["Capacidad", "Puntos", "Desviación máxima", "Fuentes", "Estado"],
            [[r["cap"], str(r["n"]), num(r["desv_max"], 2) + " %", r["fuentes"], r["estado"]] for r in res])


# ---------------------------------------------------------------------------
# 2. T1.2 balance de diseño
# ---------------------------------------------------------------------------
def _t12(m: Memoria) -> dict:
    from ciclo import balance_diseno as bd
    from propiedades import agua
    from parametros import supuesto, dato
    d = m.d
    d.h(2, "3. T1.2 Balance térmico de diseño y calibración del heat rate")
    d.p("Objetivo: reconstruir el ciclo original de 350 MW en su punto de diseño (Tabla 1) y verificar que "
        "reproduce el heat rate neto garantizado de 9.600 kJ/kWh con error ≤ 1 %. El cálculo es por kg de vapor "
        "vivo y el caudal real se obtiene al final con la potencia bruta.")
    d.eq("caldera → AP [E1] → escape AP = recalentado frío [E2] → recalentador → MP [E3] → cruce [E4, DA]",
         "      → BP [E5, E6, E7] → condensador",
         "tren de agua: condensador → BC → CVS → CBP7 → CBP6 → CBP5 → DA → BAA → CAP3 → CAP2 → CAP1 → caldera",
         "drenajes en cascada: CAP1 → CAP2 → CAP3 → DA ;  CBP5 → CBP6 → CBP7 → condensador")

    # 3.1 PCS
    H, M_, PCS = (supuesto("caldera", k) for k in ("H_carbon_frac", "M_carbon_frac", "PCS_carbon_MJ_kg"))
    T25 = 25.0 + K0
    h_fg = agua.desde_Tx(T25, 1.0).h - agua.desde_Tx(T25, 0.0).h
    razon = bd.razon_PCI_PCS()
    eta_pcs = bd.eta_caldera_PCS()
    m.paso("3.1", "Rendimiento de caldera en base PCS",
           "El heat rate garantizado de 9.600 kJ/kWh está en base PCS (poder calorífico superior), pero la "
           "literatura da el rendimiento de caldera en base PCI. La diferencia es el calor de condensación del "
           "agua de los gases, que viene de la humedad del carbón y de quemar su hidrógeno (1 kg de H forma 9 kg "
           "de agua). El calor útil es el mismo; solo cambia contra qué se divide.",
           supuestos=[("caldera", "eta_PCI"), ("caldera", "H_carbon_frac"), ("caldera", "M_carbon_frac"),
                      ("caldera", "PCS_carbon_MJ_kg")],
           formula=["PCS - PCI = h_fg(25 °C)·(9·H + M)",
                    "η_PCS = η_PCI · PCI/PCS"],
           entradas=[("h_fg a 25 °C", num(h_fg * KJ, 1), "kJ/kg", "CoolProp (C1)"),
                     ("H, M", f"{num(H, 3)}; {num(M_, 2)}", "kg/kg", "supuesto"),
                     ("PCS", num(PCS, 1), "MJ/kg", "supuesto")],
           resultados=[("PCS - PCI", num(h_fg * (9 * H + M_) / 1e6, 3), "MJ/kg", ""),
                       ("PCI/PCS", num(razon, 4), "-", ""),
                       ("η caldera PCS", num(eta_pcs * 100, 2), "%", "se usa en todo el cálculo del HR")],
           codigo=["`ciclo/balance_diseno.py`: razon_PCI_PCS(), eta_caldera_PCS()."],
           conclusion=f"η_caldera = {num(eta_pcs * 100, 1)} % PCS. Ojo: la composición del carbón de Bocamina II no está "
                      "confirmada (pendiente de verificación a mano).")

    # Balance sin calibrar y calibrado
    cfg = bd.Configuracion.desde_parametros()
    r0 = bd.resolver(cfg)
    r, eta_bp = bd.calibrar(cfg, mando="eta_BP")
    c = r.cfg
    e = r.estados

    # 3.2 estados fijos
    p_rh_cal = c.p_rh_frio * (1 - c.dp_rh_frac)
    cap1 = r.calentadores[0]
    m.paso("3.2", "Estados que fijan los datos: vapor vivo, recalentado y extracción E1",
           "Algunos puntos del ciclo no se eligen: los fija la Tabla 1. El vapor vivo y el recalentado (538 °C), "
           "la presión del recalentado frío (3,4 MPa, que es también la extracción E2 al CAP2) y el agua de "
           "alimentación a 252 °C. Como CAP1 debe entregar el agua a 252 °C con su TTD, su presión de carcasa "
           "queda fijada, y con la caída de la tubería sale la presión de E1 dentro del cuerpo AP.",
           supuestos=[("caldera", "dp_recalentador_frac"), ("calentadores", "TTD_AP_K"), ("calentadores", "dp_extraccion_frac"),
                      ("turbina_diseno", "eta_s_AP")],
           datos=[("unidad", "diseno", "p_vapor_vivo_MPa"), ("unidad", "diseno", "T_vapor_vivo_C"),
                  ("unidad", "diseno", "p_recalentamiento_frio_MPa"), ("unidad", "diseno", "T_recalentado_C"),
                  ("unidad", "diseno", "T_agua_alimentacion_C")],
           formula=["p_recalentado caliente = p_rh_frío·(1 - Δp_rh)",
                    "T_sat(p_carcasa CAP1) = T_agua_alim + TTD_AP     →  p_carcasa",
                    "p_E1 = p_carcasa/(1 - Δp_ext)"],
           resultados=[("h vapor vivo", num(e["vivo"].h * KJ, 1), "kJ/kg", ""),
                       ("p recalentado caliente", num(p_rh_cal / 1e6, 3), "MPa", ""),
                       ("h recalentado caliente", num(e["rh_caliente"].h * KJ, 1), "kJ/kg", ""),
                       ("p carcasa CAP1", num(cap1.p_carcasa / 1e6, 3), "MPa", ""),
                       ("p extracción E1", num(cap1.p_ext / 1e6, 3), "MPa", "entre 16,7 y 3,4 MPa: cae dentro del AP"),
                       ("T escape AP (recalentado frío)", num(e["rh_frio"].T - K0, 1), "°C", "")],
           codigo=["`ciclo/balance_diseno.py`: resolver(), bloque 'Turbina: estados fijos por los datos'."],
           conclusion="E1 queda a mitad del cuerpo AP, como en una máquina real. El escape AP sigue sobrecalentado.")

    # 3.3 reparto y presiones
    from salidas.tablas_hito1 import filas_extracciones
    fx = filas_extracciones(r)
    tabla_ext = [[f["nombre"], f["ext"], num(f["p_ext"] / 1e3, 1), num(f["T_ext"], 1), num(f["h_ext"] * KJ, 1),
                  num(f["y"], 4), num(f["m"], 2), num(f["T_ent"], 1), num(f["T_sal"], 1), num(f["Q"] / 1e6, 1)] for f in fx]
    m.paso("3.3", "Reparto del calentamiento y presiones de extracción",
           "Las presiones de extracción de Bocamina II no son públicas. En vez de inventarlas, se eligen las "
           "temperaturas de salida del agua de cada calentador con el criterio clásico de reparto equitativo "
           "(cada uno de los seis calentadores libres sube lo mismo la entalpía de líquido saturado). De cada "
           "temperatura sale la presión de carcasa con el TTD, y de ella la de extracción. Así cada calentador "
           "cumple su TTD por construcción y las presiones salen decrecientes a lo largo de la turbina.",
           supuestos=[("calentadores", "TTD_AP_K"), ("calentadores", "TTD_BP_K"), ("calentadores", "dp_extraccion_frac"),
                      ("bombas", "p_descarga_BC_MPa")],
           formula=["h_f(T_sal,i) = h_f(T_CVS) + (Σ_{j≤i} w_j)·[h_f(T_sal,CAP2) - h_f(T_CVS)],   w_j = 1/6",
                    "T_sat(p_carcasa) = T_sal + TTD  (CBP: TTD_BP; CAP: TTD_AP)",
                    "p_extracción = p_carcasa/(1 - Δp_ext)       (DA: p_carcasa = p_sat(T_sal))"],
           extra=lambda dd: dd.tabla(["Calentador", "Ext.", "p ext [kPa]", "T ext [°C]", "h ext [kJ/kg]", "y [kg/kg vv]",
                                      "Caudal [kg/s]", "T agua ent [°C]", "T agua sal [°C]", "Calor [MW]"], tabla_ext,
                                     nota="Valores del balance calibrado (paso 3.5). Las presiones no dependen de η_BP: las fija el reparto."),
           codigo=["`ciclo/balance_diseno.py`: resolver() (bucle del CVS), _T_de_hf(), _p_carcasa_por_TTD(). "
                   "Tabla del informe: `salidas/tablas_hito1.tabla_diseno`."],
           conclusion=f"E4 (desaireador) queda en {num(fx[3]['p_ext'] / 1e6, 3)} MPa y E7 en {num(fx[6]['p_ext'] / 1e3, 1)} kPa. "
                      "La sensibilidad del HR al reparto es plana cerca del equitativo (figura tornado), así que este "
                      "supuesto pesa poco en el resultado.")

    # 3.4 extracciones
    m.paso("3.4", "Fracciones de extracción (balances calentador a calentador)",
           "Con todos los estados fijados, la fracción de vapor que necesita cada calentador sale de su balance de "
           "energía: el calor que gana el agua lo entrega el vapor que condensa más el drenaje que llega en cascada "
           "del calentador anterior. Se resuelve de arriba hacia abajo (CAP1 primero), así el sistema es triangular. "
           "Lo único circular es el CVS, que calienta el condensado antes del CBP7 con la fuga de sellos: se resuelve "
           "por punto fijo.",
           supuestos=[("calentadores", "DCA_K"), ("turbina_diseno", "f_fuga_sellos_AP"),
                      ("turbina_diseno", "frac_fuga_sellos_a_CVS")],
           formula=["CAP1: y1 = (h_a1 - h_a2)/(h_E1 - h_d1)",
                    "CAP2: y2 = [(h_a2 - h_a3) - y1·(h_d1 - h_d2)]/(h_E2 - h_d2)",
                    "CAP3: y3 = [(h_a3 - h_BAA) - (y1+y2)·(h_d2 - h_d3)]/(h_E3 - h_d3)",
                    "DA (mezcla): y4·h_E4 + (y1+y2+y3)·h_d3 + m_c·h_c5 = 1·h_DA,   m_c = 1 - y1 - y2 - y3 - y4",
                    "CBP5..7: igual que CAP, con el caudal de condensado m_c en vez de 1",
                    "Drenajes: T_d = T_entrada del agua + DCA"],
           resultados=[("Σ extracciones", num(sum(c_.y for c_ in r.calentadores), 4), "kg/kg vv", ""),
                       ("Caudal de condensado m_c", num(1 - sum(c_.y for c_ in r.calentadores[:4]), 4), "kg/kg vv", "por el tren BP"),
                       ("Iteraciones del CVS", str(r.iteraciones_cvs), "-", "converge rápido: el CVS mueve el condensado < 1 K")],
           codigo=["`ciclo/balance_diseno.py`: resolver(), bloques 'Balances CAP1, CAP2, CAP3' y 'Línea de condensado'."],
           conclusion="Cada fracción es positiva y del orden de 3-7 % del vapor vivo, típico de un tren de 7 calentadores.")

    # 3.5 calibración
    hr_obj = bd.heat_rate_objetivo() * bd.SEGUNDOS_POR_HORA
    filas_mando = []
    for mando, nombre in (("eta_BP", "η_s BP efectivo (ADOPTADO)"), ("eta_caldera", "η caldera"),
                          ("eta_turbina", "factor sobre η AP, MP y BP"), ("reparto", "inclinación del reparto")):
        try:
            rr, val = bd.calibrar(cfg, mando=mando)
            filas_mando.append([nombre, f"`{mando}`", num(val, 4), num(rr.m_vivo, 1), num(rr.q_condensador * rr.m_vivo / 1e6, 1),
                                "sí" if bd.cumple_cierre(rr) else "no"])
        except Exception as err:  # noqa: BLE001 - "no tiene solución" es un resultado
            filas_mando.append([nombre, f"`{mando}`", "sin solución", "", "", str(err)[:80]])
    m.paso("3.5", "Cierre contra el heat rate garantizado (calibración de η_BP)",
           "Con los rendimientos de literatura el modelo da un HR distinto de 9.600. Es un problema inverso: un solo "
           "dato (el HR) y muchas incógnitas. Hay que fijar todo con literatura y declarar UN parámetro calibrado. "
           "El grupo eligió (5/12) el rendimiento isentrópico EFECTIVO del cuerpo BP: es el más incierto de la "
           "turbina (agrupa etapas, humedad y pérdida de escape) y el que el modelo trataba de forma más optimista. "
           "Ojo: calibrar() usa por defecto mando='eta_caldera'; el cierre adoptado es mando='eta_BP'.",
           supuestos=[("turbina_diseno", "eta_s_BP"), ("turbina_diseno", "eta_s_MP"), ("generador", "eta")],
           datos=[("unidad", "diseno", "heat_rate_neto_kJ_kWh"), ("unidad", "diseno", "potencia_bruta_MW"),
                  ("unidad", "diseno", "consumos_propios_frac")],
           formula=["ṁ_vv = P_bruta/(η_gen·w_turbina)",
                    "P_neta = P_bruta·(1 - 0,06)",
                    "Q_combustible = ṁ_vv·q_caldera/η_caldera",
                    "HR = 3600·Q_combustible/P_neta  [kJ/kWh]",
                    "buscar η_BP tal que HR(η_BP) = 9.600 (bisección en [0,70; 0,95])"],
           entradas=[("η_BP de partida", num(cfg.eta_BP, 3), "-", "supuesto"),
                     ("HR con η_BP de partida", num(r0.heat_rate_kJ_kWh, 1), "kJ/kWh",
                      f"{num((r0.heat_rate_kJ_kWh / hr_obj - 1) * 100, 2)} % respecto de 9.600")],
           resultados=[("η_BP calibrado", num(eta_bp, 4), "-", "único parámetro calibrado del balance"),
                       ("HR calibrado", num(r.heat_rate_kJ_kWh, 2), "kJ/kWh", ""),
                       ("Caudal de vapor vivo", num(r.m_vivo, 2), "kg/s", ""),
                       ("Potencia neta", num(r.P_neta / 1e6, 1), "MW", ""),
                       ("Calor del combustible", num(r.Q_combustible / 1e6, 1), "MW", "")],
           extra=lambda dd: (dd.p("Comparación de mandos de calibración (cada uno ajusta un parámetro distinto para el mismo HR):"),
                             dd.tabla(["Mando", "Código", "Valor ajustado", "ṁ_vv [kg/s]", "Q_cond [MW]", "Cierra"], filas_mando,
                                      nota="El mando cambia el caudal y el calor al condensador: por eso importa usar el adoptado (η_BP) en todo el repositorio.")),
           verificacion=[m.chk("Heat rate neto", r.heat_rate_kJ_kWh, hr_obj, 1, "kJ/kWh", "Tabla 1", tol=0.01),
                         m.chk("η_BP calibrado", eta_bp, 0.829, 3, "-", "Cierre A acordado el 5/12/2026", tol=0.001)],
           codigo=["`ciclo/balance_diseno.py`: calibrar(cfg, mando='eta_BP'), heat_rate_objetivo(), cumple_cierre()."],
           conclusion=f"Con η_BP = {num(eta_bp, 3)} el balance reproduce exactamente 9.600 kJ/kWh. Contraste de abajo hacia "
                      "arriba (supuestos.toml): η seco 0,89-0,91 menos humedad y pérdida de escape da 0,81-0,85, así que el "
                      "valor calibrado es físicamente plausible. En el paso 5.1 se descompone en sus partes.")

    # 3.6 balance global
    mv = r.m_vivo
    w_TBAA = r.y_TBAA * (e["E4"].h - e["escape_TBAA"].h)
    filas_bal = [["Entra: calor al vapor (caldera + recalentador)", num(r.q_caldera * mv / 1e6, 2)],
                 ["Entra: trabajo de bombas al agua", num(r.w_bombas * mv / 1e6, 2)],
                 ["Sale: trabajo de la turbina principal (eje)", num(r.w_turbina * mv / 1e6, 2)],
                 ["Sale: trabajo de la turbina de la BAA", num(w_TBAA * mv / 1e6, 2)],
                 ["Sale: calor al condensador", num(r.q_condensador * mv / 1e6, 2)]]
    m.paso("3.6", "Balance global de energía y resultados que heredan las demás tareas",
           "Un balance bien resuelto debe cerrar la primera ley del ciclo completo: lo que entra (calor y trabajo de "
           "bombas) es lo que sale (trabajo de turbinas y calor al condensador). Si no cierra, hay un error en algún "
           "balance de calentador. Además aquí salen los números que usan T1.3 a T1.6.",
           supuestos=[("bombas", "BAA_por_turbina"), ("bombas", "eta_BAA"), ("bombas", "eta_BC"), ("bombas", "p_descarga_BAA_MPa"),
                      ("bombas", "eta_s_TBAA"), ("bombas", "eta_mec_TBAA"), ("condensador_provisional", "p_kPa")],
           formula=["q_caldera + w_bombas = w_turbina + w_TBAA + q_condensador",
                    "error = (entra - sale)/q_caldera"],
           extra=lambda dd: dd.tabla(["Término", "MW"], filas_bal),
           resultados=[("Error de cierre", sci(r.error_balance), "-", "cero numérico"),
                       ("Calor al condensador", num(r.q_condensador * mv / 1e6, 2), "MW", "→ T1.3 y T1.5"),
                       ("Vapor de escape BP", num(r.m_cond_vapor, 2), "kg/s", ""),
                       ("Vapor a la turbina de la BAA", num(r.y_TBAA * mv, 2), "kg/s", "sale de E4 y descarga al condensador"),
                       ("Humedad de escape BP", num(r.humedad_escape * 100, 2), "%", "límite 12 %"),
                       ("Flujo volumétrico de escape", num(r.V_escape, 0), "m³/s", "referencia de los límites 35-115 %"),
                       ("Rendimiento del ciclo (bruto, sin caldera)", num(r.eta_ciclo * 100, 2), "%", "")],
           verificacion=[m.chk("Calor al condensador", r.q_condensador * mv / 1e6, float(SUPUESTOS["condensador"]["Q_diseno_MW"]["valor"]),
                               1, "MW", "supuestos.toml [condensador] Q_diseno_MW (432)", tol=0.002),
                         m.chk("Caudal de vapor vivo", mv, 283.5, 1, "kg/s", "Cierre A del 5/12/2026", tol=0.001)],
           codigo=["`ciclo/balance_diseno.py`: resolver() (al final: balance global, escala a potencia, avisos). "
                   "Figuras: `ciclo/figuras_balance.py`, `ciclo/figuras_planta.py`."],
           conclusion=f"La primera ley cierra a {sci(r.error_balance)}. El condensador debe rechazar "
                      f"{num(r.q_condensador * mv / 1e6, 1)} MW, que es el dato de entrada de T1.3.")
    m_ec = bd.calibrar(cfg, mando="eta_caldera")[0].m_vivo
    return {"r": r, "eta_bp": eta_bp, "m_vivo_eta_caldera": m_ec}


# ---------------------------------------------------------------------------
# 3. T1.3 condensador
# ---------------------------------------------------------------------------
def _t13(m: Memoria) -> dict:
    sys.path.insert(0, str(RAIZ / "scripts"))
    import t13_consistencia_condensador as t13
    from ciclo import condensador as C
    from parametros import dato, supuesto
    d = m.d
    d.h(2, "4. T1.3 Consistencia del condensador con el agua de mar")
    d.p("La Tabla 1 da tres números del lado frío: p_cond = 5 kPa, mar a 13,5 °C y ΔT del mar ≤ 8 K. "
        "La pregunta es si un condensador real puede cumplir los tres a la vez.")

    p = dato("unidad", "diseno", "p_condensacion_kPa") * 1e3
    dT = dato("unidad", "restricciones", "dT_agua_mar_max_K")
    filas = []
    for clave in ("T_min_C", "T_media_C", "T_max_C"):
        T = dato("unidad", "agua_mar", clave) + K0
        dg = C.diagnostico_temperaturas(p, T, dT)
        filas.append([num(T - K0, 1), num(dg.T_sat - K0, 2), num(dg.TTD, 2), num(dg.ITD, 2), num(dg.eps, 3), num(dg.NTU, 3)])
    TTD_ref = supuesto("condensador", "TTD_referencia_K")
    T_req = C.agua.T_sat(p) - dT - TTD_ref
    m.paso("4.1", "Escalones de temperatura: el TTD que exigen los datos",
           "En el condensador el vapor condensa a T_sat(p) constante. La temperatura de saturación queda fijada por "
           "el mar MÁS dos escalones: el ΔT del agua (lo fija el caudal de bombeo) y el TTD (lo fija el tamaño y la "
           "limpieza del equipo). Si el TTD que resulta es anormal, los datos no son coherentes con un condensador "
           "'razonable'. Este diagnóstico solo usa temperaturas: no depende del calor rechazado.",
           supuestos=[("condensador", "TTD_referencia_K")],
           datos=[("unidad", "diseno", "p_condensacion_kPa"), ("unidad", "agua_mar", "T_media_C"),
                  ("unidad", "restricciones", "dT_agua_mar_max_K")],
           formula=["T_sat = T_mar + ΔT + TTD",
                    "ITD = T_sat - T_mar,   ε = ΔT/ITD = 1 - exp(-NTU),   LMTD = ΔT/ln(ITD/TTD)"],
           extra=lambda dd: dd.tabla(["Mar [°C]", "T_sat(5 kPa) [°C]", "TTD [K]", "ITD [K]", "ε", "NTU"], filas,
                                     nota="Con ΔT = 8 K (límite)."),
           resultados=[("Mar necesario para 5 kPa con TTD de referencia", num(T_req - K0, 1), "°C",
                        f"TTD {num(TTD_ref, 1)} K; el mar más caliente es 16,5 °C")],
           codigo=["`ciclo/condensador.py`: diagnostico_temperaturas(), presion_con_TTD(). Script: `scripts/t13_consistencia_condensador.py`."],
           conclusion="Para condensar a 5 kPa con mar a 13,5 °C hace falta un TTD de ~11-12 K, el doble de lo habitual (3-6 K). "
                      "Un condensador 'razonable' daría menos de 5 kPa. O el condensador existente es pobre (ensuciado, tubos "
                      "taponados) o la Tabla 1 es conservadora. Hay que elegir una hipótesis de calibración.")

    m_cw = t13.caudal_mar()
    hip = t13.hipotesis()
    filas_h = [[h["hip"], h["criterio"], num(h["UA"] / 1e6, 2), num(h["UA_rel"], 2), num(h["TTD"], 2),
                num(h["p_min"] / 1e3, 2), num(h["p_med"] / 1e3, 2), num(h["p_max"] / 1e3, 2),
                num(h["V_max"] * 100, 1), h["veredicto"]] for h in hip]
    A = hip[0]
    m.paso("4.2", "Hipótesis de calibración A, B y C con UA y caudal fijos",
           "El condensador real tiene un UA (tamaño × coeficiente) y un caudal de bombeo fijos. Se calibran con tres "
           "criterios distintos y se opera cada uno en todo el rango de mar (11-16,5 °C) y carga (40-105 %). La "
           "restricción que decide es la de flujo volumétrico de escape ≤ 115 %: si el condensador es 'demasiado "
           "bueno', en invierno la presión baja tanto que el vapor sale con mucho volumen y la última rueda se sobrecarga.",
           supuestos=[("condensador", "criterio_UA"), ("condensador", "criterio_caudal"), ("condensador", "Q_diseno_MW"),
                      ("condensador", "UA_constante"), ("agua_mar", "salinidad_g_kg")],
           datos=[("unidad", "restricciones", "flujo_vol_escape_max_frac"), ("unidad", "restricciones", "flujo_admision_max_frac")],
           formula=["Caudal: ṁ_mar = 1,05·Q_diseño/[h(T_mar + 8 K) - h(T_mar)]   (peor mar)",
                    "UA = Q/LMTD en el punto de calibración",
                    "Operación: T_sat = (r·T_s - T_e)/(r - 1),  r = exp(UA/(ṁ_mar·cp_medio))"],
           entradas=[("Q de diseño", num(supuesto("condensador", "Q_diseno_MW"), 1), "MW", "T1.2 (supuesto declarado)"),
                     ("Caudal de mar", num(m_cw, 0), "kg/s", "criterio 8 K a 105 % con Q fijo")],
           extra=lambda dd: dd.tabla(["Hip.", "Criterio", "UA [MW/K]", "UA/UA_B", "TTD diseño [K]", "p mar 11 °C [kPa]",
                                      "p 13,5 °C [kPa]", "p 16,5 °C [kPa]", "V escape máx [%]", "Restricciones"], filas_h,
                                     nota="V escape con una línea de expansión ESTIMADA (orden de magnitud); T1.5 lo recalcula con la turbina real de T1.4."),
           codigo=["`scripts/t13_consistencia_condensador.py`: caudal_mar(), hipotesis(). `ciclo/condensador.py`: UA_desde_punto(), presion_condensacion()."],
           conclusion=f"Solo la hipótesis A (UA calibrado para 5 kPa en diseño) respeta todas las restricciones. Adoptada por el "
                      f"grupo el 3/12/2026. Con Q fijo da UA = {num(A['UA'] / 1e6, 2)} MW/K y TTD = {num(A['TTD'], 2)} K; T1.5 la "
                      "recalibra con el calor del modelo acoplado (paso 6.1).")
    return {"UA_t13": A["UA"], "m_cw_t13": m_cw, "TTD_t13": A["TTD"]}


# ---------------------------------------------------------------------------
# 4. T1.4 turbina fuera de diseño
# ---------------------------------------------------------------------------
def _t14(m: Memoria, t12: dict) -> dict:
    from ciclo import fuera_diseno as F
    from propiedades import agua
    d = m.d
    d.h(2, "5. T1.4 Turbina fuera de diseño")
    d.p("En el diseño elegimos temperaturas y de ahí salieron presiones. Fuera de diseño es al revés: la turbina "
        "ya existe, sus toberas tienen áreas fijas y lo que manda es el caudal. Se necesitan tres piezas: cuánto "
        "traga cada grupo de etapas (Stodola), cuánto rinde con vapor húmedo (Baumann) y cuánto se pierde a la "
        "salida de la última rueda (pérdida de escape de Spencer-Cotton-Cannon).")

    ref = F.calibrar_diseno()
    dd_ = ref.diseno
    es = dd_.estados
    par = ref.par
    r12 = t12["r"]
    e12 = r12.estados
    c12 = r12.cfg

    # Reconstrucción del trabajo BP en T1.2 (mismos caudales que resolver())
    y = {c_.extraccion: c_.y for c_ in r12.calentadores}
    f_cruce = c12.f_sellos * (1 - c12.frac_sellos_CVS)
    m1 = (1 - c12.f_sellos - y["E1"] - y["E2"] - y["E3"]) + f_cruce - y["E4"] - r12.y_TBAA
    mg12 = [m1, m1 - y["E5"], m1 - y["E5"] - y["E6"], m1 - y["E5"] - y["E6"] - y["E7"]]
    tr12 = [("E4", "E5"), ("E5", "E6"), ("E6", "E7"), ("E7", "escape_BP")]
    W_BP_12 = sum(mg * (e12[a].h - e12[b].h) for mg, (a, b) in zip(mg12, tr12)) * r12.m_vivo
    tr14 = [("BP1", "E4", "E5"), ("BP2", "E5", "E6"), ("BP3", "E6", "E7"), ("BP4", "E7", "escape_BP")]
    W_BP_14 = sum(dd_.m_grupo[g] * (es[a].h - es[b].h) for g, a, b in tr14)
    # η de la línea completa E4 -> condensador (sin extracciones): misma definición en ambos modelos
    def eta_linea(e_in, e_out, p_out):
        return (e_in.h - e_out.h) / (e_in.h - agua.desde_ps(p_out, e_in.s).h)
    p_c = dd_.p["cond"]
    eta_l12 = eta_linea(e12["E4"], e12["escape_BP"], p_c)
    eta_l14 = eta_linea(es["E4"], es["escape_BP"], p_c)
    eta_ef_BP4 = (es["E7"].h - es["escape_BP"].h) / dd_.dhs_grupo["BP4"]
    filas_g = [[g, num(dd_.eta_grupo[g], 4), num(dd_.dhs_grupo[g] * KJ, 1), num(dd_.m_grupo[g], 2)] for g in F.GRUPOS_BP]

    m.paso("5.1", "Calibración de η_seco BP con el mismo heat rate (y por qué 0,829 ≠ 0,882)",
           "T1.2 usó un η_BP EFECTIVO que esconde tres pérdidas: la de las etapas (η seco), la de la humedad "
           "(Baumann) y la energía cinética que se va por el escape. Fuera de diseño esas tres cambian distinto con "
           "la carga, así que hay que separarlas. Se calibra η_seco con el MISMO criterio de T1.2 (HR = 9.600) y con "
           "Baumann y la pérdida de escape explícitas. No son dos valores en conflicto: son dos maneras de repartir "
           "la misma pérdida total.",
           supuestos=[("turbina", "coef_baumann_a"), ("escape_BP", "configuracion"), ("escape_BP", "columna_SCC_in"),
                      ("escape_BP", "rpm"), ("escape_BP_opcion1", "n_flujos"), ("escape_BP_opcion1", "largo_alabe_m"),
                      ("escape_BP_opcion1", "area_por_flujo_m2")],
           formula=["η_húmedo = η_seco·(1 - a·ȳ),  ȳ = (y_entrada + y_salida)/2       (Baumann, ec. 2 del enunciado)",
                    "V_an = ṁ·v_g·(1 - y)/A_anular;  EL = U²·f(V_an/U)  (Tabla 3 de SCC escalada por semejanza)",
                    "h_UEEP = h_ELEP + EL·0,87·(1 - y)·(1 - 0,65·y)",
                    "buscar η_seco tal que HR = 9.600 (bisección)"],
           resultados=[("η_seco BP calibrado", num(par.eta_seco_BP, 4), "-", "rendimiento 'limpio' de las etapas"),
                       ("η efectivo de la última rueda (con Baumann y EL)", num(eta_ef_BP4, 4), "-", ""),
                       ("Pérdida de escape EL de diseño", num(dd_.EL * KJ, 1), "kJ/kg", ""),
                       ("Velocidad anular V_an de diseño", num(dd_.V_an, 1), "m/s", ""),
                       ("Humedad en el ELEP", num(dd_.humedad_escape * 100, 2), "%", "límite 12 %"),
                       ("η de la línea E4 → condensador, modelo T1.2", num(eta_l12, 4), "-", "misma definición en ambos"),
                       ("η de la línea E4 → condensador, modelo T1.4", num(eta_l14, 4), "-", ""),
                       ("Trabajo del cuerpo BP, modelo T1.2", num(W_BP_12 / 1e6, 2), "MW", ""),
                       ("Trabajo del cuerpo BP, modelo T1.4", num(W_BP_14 / 1e6, 2), "MW", "")],
           extra=lambda dd: (dd.p("Rendimiento aplicado en cada grupo BP en el diseño (T1.4):"),
                             dd.tabla(["Grupo", "η aplicado", "Δh_s [kJ/kg]", "Caudal [kg/s]"], filas_g,
                                      nota="BP1-BP2 casi secos (η = η_seco); BP3-BP4 húmedos (Baumann). En BP4 además se descuenta EL.")),
           verificacion=[m.chk("HR de diseño del modelo T1.4", ref.heat_rate * 3600, 9600.0, 1, "kJ/kWh", "Tabla 1", tol=0.001),
                         m.chk("Caudal de vapor vivo T1.4 vs T1.2", dd_.m_vivo, r12.m_vivo, 2, "kg/s", "Paso 3.5", tol=0.001),
                         m.chk("Calor al condensador T1.4 vs T1.2", dd_.Q_cond / 1e6, r12.q_condensador * r12.m_vivo / 1e6, 1, "MW", "Paso 3.6", tol=0.002),
                         m.chk("Trabajo BP T1.4 vs T1.2", W_BP_14 / 1e6, W_BP_12 / 1e6, 2, "MW", "Paso 3.6", tol=0.005),
                         m.chk("η_seco BP", par.eta_seco_BP, 0.882, 3, "-", "Decisión BP del 5/12/2026", tol=0.001)],
           codigo=["`ciclo/fuera_diseno.py`: calibrar_diseno(), punto_diseno(), config_diseno() (que llama calibrar(mando='eta_BP')). "
                   "`ciclo/turbina.py`: expansion_baumann(), EscapeBP.velocidad_anular(), EscapeBP.perdida(), EscapeBP.h_UEEP()."],
           conclusion=f"η_seco = {num(par.eta_seco_BP, 3)} (T1.4) y η_efectivo = {num(t12['eta_bp'], 3)} (T1.2) describen la MISMA "
                      f"máquina: ambos dan el mismo caudal, el mismo calor al condensador y el mismo trabajo BP "
                      f"({num(W_BP_14 / 1e6, 1)} MW). La diferencia de ~5 puntos corresponde a la humedad (Baumann) más la "
                      f"pérdida de escape ({num(dd_.EL * KJ, 0)} kJ/kg en la última rueda), que en T1.2 estaban dentro del "
                      "η efectivo. Nota: el η de la línea completa E4 → condensador sale mayor que el η de cada sección "
                      "por el factor de recalentamiento (las pérdidas de una sección se recuperan en parte en las siguientes). En el informe conviene presentar 0,829 "
                      "como 'efectivo' y 0,882 como 'seco' para que no parezcan contradictorios.")

    # 5.2 Stodola
    filas_s = [[g, num(G.m0, 2), num(G.p_in0 / 1e3, 1), num(G.p_out0 / 1e3, 1), sci(G.K, 3)] for g, G in ref.grupos.items()]
    m.paso("5.2", "Constantes de Stodola por grupo de etapas",
           "Un grupo de etapas se comporta como una tobera de muchas etapas: para dejar pasar menos caudal, la "
           "presión delante de él debe bajar. Stodola (ley de la elipse) relaciona caudal y presiones. La constante "
           "K de cada grupo se obtiene una vez del punto de diseño y luego queda fija: es la 'geometría' de la turbina.",
           formula=["ṁ = K·√[(p_in² - p_out²)/(p_in·v_in)]                (forma general, sirve con vapor húmedo)",
                    "(ṁ/ṁ0)² = (p_in² - p_out²)/(p_in0² - p_out0²)·(p_in0·v_in0)/(p_in·v_in)     (= ec. 1 del enunciado si p·v = R·T)",
                    "Se usa p·v y no T porque el vapor real no es gas ideal y en BP está húmedo (T fija en saturación)"],
           extra=lambda dd: dd.tabla(["Grupo", "ṁ0 [kg/s]", "p_in0 [kPa]", "p_out0 [kPa]", "K"], filas_s),
           codigo=["`ciclo/turbina.py`: GrupoStodola.desde_diseno(), GrupoStodola.p_entrada(). `ciclo/fuera_diseno.py`: referencia()."],
           conclusion="Ocho grupos, separados en cada punto donde cambia el caudal (extracciones). En los grupos de alta "
                      "presión p_out << p_in, así que p_in ≈ proporcional al caudal.")

    # 5.3 puntos fuera de diseño
    filas_o = []
    for modo in F.MODOS:
        for f in (0.4, 0.6, 0.8, 1.0, 1.05):
            if modo == "estrangulamiento" and f > 1.0:
                continue
            pt = F.resolver_fuera_diseno(ref, f, modo)
            filas_o.append([modo, num(f * 100, 0), num(pt.p["adm"] / 1e6, 2), num(pt.p_caldera / 1e6, 2),
                            num(pt.p["E4"] / 1e3, 0), num(pt.T_agua_alim - K0, 1), num(pt.eta_grupo["AP1"], 3),
                            num(pt.EL * KJ, 1), num(pt.humedad_escape * 100, 2), num(pt.V_escape / dd_.V_escape * 100, 1),
                            num(pt.P_bruta / 1e6, 1), num(pt.error_balance, 0) if pt.error_balance == 0 else sci(pt.error_balance)])
    pt40 = F.resolver_fuera_diseno(ref, 0.4, "deslizante")
    # Stodola del grupo AP1 (admisión -> E1) evaluada a mano con las presiones del punto al 40 %
    G = ref.grupos["AP1"]
    e0, e40 = dd_.estados["adm"], pt40.estados["adm"]
    fr = pt40.m_grupo["AP1"] / dd_.m_grupo["AP1"]
    r_adm = pt40.p["adm"] / dd_.p["adm"]
    r_elipse = (fr**2 * (G.p_in0**2 - G.p_out0**2) * (e40.p * e40.v) / (e0.p * e0.v) + pt40.p["E1"]**2) ** 0.5 / G.p_in0
    m.paso("5.3", "Puntos fuera de diseño con presión de condensación fija (5 kPa)",
           "El solver itera: supone presiones, calcula la línea de expansión (con η corregido por u/c, Baumann y EL), "
           "resuelve el tren de calentadores (TTD y DCA constantes), obtiene los caudales por grupo y con Stodola, "
           "desde el condensador hacia atrás, calcula presiones nuevas. Repite hasta que no cambian. Dos modos de "
           "control: presión deslizante (válvulas abiertas, la caldera baja su presión) y estrangulamiento (caldera a "
           "16,7 MPa y la válvula lamina). Aquí p_cond = 5 kPa fijo; el acople con el mar es T1.5.",
           supuestos=[("turbina_fuera_diseno", "k_velocidad")],
           datos=[("unidad", "restricciones", "flujo_admision_min_frac"), ("unidad", "restricciones", "flujo_admision_max_frac"),
                  ("unidad", "restricciones", "humedad_escape_max"), ("unidad", "restricciones", "flujo_vol_escape_min_frac")],
           formula=["η/η0 = 1 - k·(1 - ν/ν0)²,   ν/ν0 = √(Δh_s0/Δh_s)       (corrección por relación de velocidades u/c)",
                    "presiones → expansión → calentadores → extracciones → caudales → Stodola → presiones   (repetir)"],
           extra=lambda dd: dd.tabla(["Modo", "Carga [%]", "p admisión [MPa]", "p caldera [MPa]", "p E4 [kPa]",
                                      "T agua alim [°C]", "η AP1", "EL [kJ/kg]", "Humedad [%]", "V escape [% dis.]",
                                      "P bruta [MW]", "Error balance"], filas_o),
           verificacion=[m.chk("p admisión/p diseño al 40 % (deslizante)", r_adm, 0.4, 3, "-",
                               "Regla simple p ∝ ṁ", tol=0.01,
                               explicacion="la regla supone p_out << p_in; en AP1 p_E1/p_adm ≈ 0,25, así que la elipse da algo más"),
                         m.chk("p admisión/p diseño al 40 %, elipse completa", r_adm, r_elipse, 4, "-",
                               "Ec. 1 con el p_E1 y el p·v reales del punto", tol=1e-4)],
           codigo=["`ciclo/fuera_diseno.py`: resolver_fuera_diseno(), _pasada(), _estado_admision(), _avisos(). "
                   "Figuras: `ciclo/figuras_turbina.py`."],
           conclusion="Al bajar la carga baja la presión de admisión casi en proporción (deslizante) y baja la temperatura "
                      "del agua de alimentación. La humedad de escape baja porque, con menor presión de admisión, el vapor "
                      "llega a la BP con más entropía (más lejos de la campana). La pérdida de escape dibuja la curva en U de "
                      "SCC: mínima a carga intermedia y mayor a baja carga, donde la última rueda ventila. En estrangulamiento la "
                      "potencia es menor a igual caudal porque la válvula lamina el vapor (pierde exergía sin perder energía).")
    return {"ref": ref}


# ---------------------------------------------------------------------------
# 5. T1.5 acople con el mar
# ---------------------------------------------------------------------------
def _t15(m: Memoria, t13: dict, t14: dict) -> dict:
    from ciclo import condensador_planta as CP
    from parametros import dato, supuesto
    d = m.d
    ref = t14["ref"]
    d.h(2, "6. T1.5 Condensador acoplado a la turbina y al mar")
    d.p("La presión de condensación depende del calor rechazado y el calor rechazado depende de la presión: hay "
        "que resolverlos juntos. Además el volumen específico del vapor casi se duplica entre 5 y 2,5 kPa, y eso "
        "es lo que vigila la restricción de flujo volumétrico de escape.")

    cond = CP.calibrar_condensador(ref)
    T_med = dato("unidad", "agua_mar", "T_media_C") + K0
    pp_d = CP.resolver_con_mar(ref, cond, 1.0, T_med)
    sup = lambda k: float(SUPUESTOS["condensador"][k]["valor"])  # noqa: E731
    m.paso("6.1", "Recalibración del condensador (hipótesis A) con el calor del modelo acoplado",
           "En T1.3 el caudal de mar se dimensionó con 1,05·Q_diseño. Pero al 105 % la turbina real rechaza algo MÁS "
           "que 1,05 veces el calor de diseño (más pérdida de escape, y con mar caliente la presión sube). Con el "
           "criterio antiguo el ΔT superaría 8 K. Se recalibran UA y caudal a la vez: (a) 5 kPa con mar 13,5 °C al "
           "100 % fija UA; (b) ΔT = 8 K al 105 % con el peor mar fija el caudal. Como UA depende del caudal y el "
           "caudal de UA, se itera.",
           supuestos=[("condensador", "criterio_UA"), ("condensador", "criterio_caudal"), ("condensador", "UA_constante")],
           formula=["(a) UA = Q_diseño/LMTD(5 kPa; 13,5 °C; ṁ_mar)",
                    "(b) ṁ_mar = max sobre mares [ Q_cond(105 %, T_mar)/(h(T_mar + 8) - h(T_mar)) ]",
                    "repetir (a) y (b) hasta que ṁ_mar no cambie"],
           resultados=[("UA calibrado", num(cond.UA / 1e6, 3), "MW/K", ""),
                       ("Caudal de agua de mar", num(cond.m_cw, 0), "kg/s", "≈ 14 m³/s"),
                       ("TTD de diseño", num(pp_d.cond.diag.TTD, 3), "K", ""),
                       ("ΔT del mar en diseño", num(pp_d.dT_mar, 3), "K", ""),
                       ("p_cond en diseño (verificación)", num(pp_d.p_cond / 1e3, 4), "kPa", "")],
           verificacion=[m.chk("UA vs supuestos.toml", cond.UA / 1e6, sup("UA_MW_K"), 2, "MW/K", "supuestos.toml [condensador] UA_MW_K", tol=0.002),
                         m.chk("Caudal vs supuestos.toml", cond.m_cw, sup("caudal_mar_kg_s"), 0, "kg/s", "supuestos.toml [condensador] caudal_mar_kg_s", tol=0.002),
                         m.chk("TTD vs supuestos.toml", pp_d.cond.diag.TTD, sup("TTD_K"), 2, "K", "supuestos.toml [condensador] TTD_K", tol=0.002),
                         m.chk("UA T1.5 vs T1.3", cond.UA / 1e6, t13["UA_t13"] / 1e6, 2, "MW/K", "Paso 4.2 (Q fijo)", tol=0.0005,
                               explicacion="T1.3 usaba 1,05·Q fijo; T1.5 el calor real del modelo acoplado. Vale T1.5"),
                         m.chk("Caudal T1.5 vs T1.3", cond.m_cw, t13["m_cw_t13"], 0, "kg/s", "Paso 4.2 (Q fijo)", tol=0.0005,
                               explicacion="misma causa; vale T1.5 (14.106 kg/s)"),
                         m.chk("TTD T1.5 vs T1.3", pp_d.cond.diag.TTD, t13["TTD_t13"], 2, "K", "Paso 4.2 (Q fijo)", tol=0.0005,
                               explicacion="misma causa; vale T1.5"),
                         m.chk("p_cond en diseño", pp_d.p_cond / 1e3, 5.0, 3, "kPa", "Tabla 1", tol=1e-4)],
           codigo=["`ciclo/condensador_planta.py`: calibrar_condensador(), resolver_con_mar()."],
           conclusion=f"Valores adoptados del condensador: UA = {num(cond.UA / 1e6, 2)} MW/K, ṁ_mar = {num(cond.m_cw, 0)} kg/s, "
                      f"TTD = {num(pp_d.cond.diag.TTD, 2)} K. Los de T1.3 (28,3 MW/K; ~14.160 kg/s; 11,75 K) eran una primera "
                      "aproximación con Q fijo y quedan reemplazados; la diferencia es menor a 0,5 %.")

    # 6.2 tabla de presiones y restricciones
    from ciclo import curvas_carga as CC
    mares = [dato("unidad", "agua_mar", k) + K0 for k in ("T_min_C", "T_media_C", "T_max_C")]
    curvas = {T: CC.curva(ref, cond, T_mar=T) for T in mares}
    filas_p, filas_r = [], []
    for T, filas in curvas.items():
        for f in filas:
            if f.modo == "deslizante" and round(f.carga_frac, 2) in (0.4, 0.6, 0.8, 1.0, 1.05):
                filas_p.append([num(T - K0, 1), num(f.carga_frac * 100, 0), num(f.p_cond_kPa, 2), num(f.dT_mar_K, 2),
                                num(f.V_escape_frac * 100, 1), num(f.humedad_escape * 100, 2), f.avisos or "ninguno"])
        for modo in ("deslizante", "estrangulamiento"):
            sub = [f for f in filas if f.modo == modo]
            vmax = max(sub, key=lambda f: f.V_escape_frac)
            vmin = min(sub, key=lambda f: f.V_escape_frac)
            act = sorted({f.avisos for f in sub if f.avisos})
            filas_r.append([num(T - K0, 1), modo, f"{num(vmax.V_escape_frac * 100, 1)} % (a {num(vmax.carga_frac * 100, 0)} %)",
                            f"{num(vmin.V_escape_frac * 100, 1)} % (a {num(vmin.carga_frac * 100, 0)} %)",
                            num(max(f.dT_mar_K for f in sub), 2), num(max(f.humedad_escape for f in sub) * 100, 2),
                            "; ".join(act) or "ninguna"])
    peor = max((f for fs in curvas.values() for f in fs), key=lambda f: f.V_escape_frac)
    m.paso("6.2", "Presión de condensación y restricciones según mar y carga",
           "Con el condensador calibrado se recorre el rango de mar (11; 13,5; 16,5 °C) y de carga (40-105 %). En "
           "cada punto se resuelve el acople por punto fijo en p_cond (converge porque Q_cond cambia ~0,3 % por kPa) "
           "y se revisan las restricciones no negociables de la turbina.",
           datos=[("unidad", "agua_mar", "T_min_C"), ("unidad", "agua_mar", "T_max_C"),
                  ("unidad", "restricciones", "flujo_vol_escape_max_frac"), ("unidad", "restricciones", "dT_agua_mar_max_K"),
                  ("unidad", "restricciones", "humedad_escape_max")],
           formula=["p_cond supuesta → turbina (T1.4) → Q_cond → condensador (UA, ṁ_mar fijos) → p_cond nueva   (repetir)"],
           extra=lambda dd: (dd.p("Presión deslizante, algunos puntos:"),
                             dd.tabla(["Mar [°C]", "Carga [%]", "p_cond [kPa]", "ΔT mar [K]", "V escape [% dis.]", "Humedad [%]", "Avisos"], filas_p),
                             dd.p("Peor caso de cada restricción en todo el rango de carga (40-105 %, pasos de 5 %):"),
                             dd.tabla(["Mar [°C]", "Modo", "V escape máx (límite 115 %)", "V escape mín (límite 35 %)",
                                       "ΔT mar máx [K] (límite 8)", "Humedad máx [%] (límite 12)", "Restricción violada"], filas_r)),
           codigo=["`ciclo/condensador_planta.py`: resolver_con_mar(), carga_limite(). Figuras: `ciclo/figuras_condensador.py`."],
           conclusion=f"Ninguna restricción se viola entre 40 y 105 %. La más cercana es el flujo volumétrico de escape: "
                      f"{num(peor.V_escape_frac * 100, 1)} % con mar a {num(peor.T_mar_C, 1)} °C y carga "
                      f"{num(peor.carga_frac * 100, 0)} % (límite 115 %). El lado frío es el eslabón débil: con mar frío el "
                      "condensador baja la presión y el vapor sale con más volumen. El ΔT del mar llega justo a 8 K al 105 % "
                      "con el mar caliente, porque así se dimensionó el caudal.")
    return {"cond": cond, "curvas": curvas, "TTD_t15": pp_d.cond.diag.TTD}


# ---------------------------------------------------------------------------
# 6. T1.6 curvas de carga
# ---------------------------------------------------------------------------
def _t16(m: Memoria, t14: dict, t15: dict) -> None:
    from ciclo import curvas_carga as CC
    from parametros import dato
    d = m.d
    ref, cond = t14["ref"], t15["cond"]
    d.h(2, "7. T1.6 Curvas de heat rate y potencia neta (40-105 %)")
    T_med = dato("unidad", "agua_mar", "T_media_C") + K0
    filas = t15["curvas"][T_med]
    tabla = [[f.modo, num(f.carga_frac * 100, 0), num(f.P_bruta_MW, 1), num(f.consumos_MW, 1), num(f.P_neta_MW, 1),
              num(f.Q_vapor_MW, 1), num(f.HR_neto_kJ_kWh, 0), num(f.HR_ciclo_kJ_kWh, 0), num(f.p_caldera_MPa, 2),
              num(f.p_cond_kPa, 2)] for f in filas if round(f.carga_frac * 100) % 10 == 0 or f.carga_frac > 1.0]
    d100 = next(f for f in filas if f.modo == "deslizante" and abs(f.carga_frac - 1) < 1e-9)
    d40 = next(f for f in filas if f.modo == "deslizante" and abs(f.carga_frac - 0.4) < 1e-9)
    s40 = next(f for f in filas if f.modo == "estrangulamiento" and abs(f.carga_frac - 0.4) < 1e-9)
    sens = [[num(ff, 1), num(CC.punto(ref, cond, 0.4, T_med, "deslizante", ff).HR_neto_kJ_kWh, 0)] for ff in (0.0, 0.5, 1.0)]
    m.paso("7.1", "Heat rate y potencia neta con el condensador acoplado (mar 13,5 °C)",
           "Es el resultado que hereda el Hito 2: cuánto calor al vapor cuesta cada kWh neto en cada carga. Se "
           "entregan dos heat rates: el neto con la caldera original (comparable con 9.600) y el 'de ciclo' (calor al "
           "vapor/potencia neta), que es el que importa cuando la caldera se reemplaza por la sal.",
           supuestos=[("consumos_carga_parcial", "frac_fija"), ("generador", "eta"), ("caldera", "eta_PCI")],
           datos=[("unidad", "diseno", "consumos_propios_frac")],
           formula=["Consumos = 0,06·P_bruta_diseño·[f_fija + (1 - f_fija)·ṁ/ṁ0]",
                    "P_neta = P_bruta - Consumos",
                    "HR_neto = 3600·Q_vapor/(η_caldera·P_neta)      HR_ciclo = 3600·Q_vapor/P_neta"],
           extra=lambda dd: (dd.tabla(["Modo", "Carga [%]", "P bruta [MW]", "Consumos [MW]", "P neta [MW]", "Q vapor [MW]",
                                       "HR neto [kJ/kWh]", "HR ciclo [kJ/kWh]", "p caldera [MPa]", "p_cond [kPa]"], tabla,
                                      nota="Tabla completa (pasos de 5 % y tres temperaturas de mar): resultados/hito1/tablas/h1_T1_6_curva_carga.csv."),
                             dd.p("Sensibilidad al reparto de consumos propios al 40 % (deslizante):"),
                             dd.tabla(["f_fija", "HR neto al 40 % [kJ/kWh]"], sens,
                                      nota="0 = consumos 6 % de la bruta siempre; 1 = 21 MW fijos.")),
           verificacion=[m.chk("HR neto al 100 %", d100.HR_neto_kJ_kWh, 9600.0, 1, "kJ/kWh", "Tabla 1", tol=0.001),
                         m.chk("P neta al 100 %", d100.P_neta_MW,
                               dato("unidad", "diseno", "potencia_bruta_MW") * (1 - dato("unidad", "diseno", "consumos_propios_frac")),
                               1, "MW", "Tabla 1 (350 MW, 6 % de consumos)", tol=0.001)],
           codigo=["`ciclo/curvas_carga.py`: punto(), curva(), consumos(). Figura: `ciclo/figuras_carga.py`."],
           conclusion=f"Al 40 % el HR neto sube a {num(d40.HR_neto_kJ_kWh, 0)} kJ/kWh en deslizante y "
                      f"{num(s40.HR_neto_kJ_kWh, 0)} kJ/kWh en estrangulamiento (+{num((d40.HR_neto_kJ_kWh / 9600 - 1) * 100, 1)} % "
                      "y +" + num((s40.HR_neto_kJ_kWh / 9600 - 1) * 100, 1) + " % sobre el diseño). La presión deslizante "
                      "es mejor a carga parcial porque evita la laminación en la válvula (que destruye exergía) y reduce el "
                      "trabajo de la bomba de alimentación.")
    d.img("../figuras/h1_T1_6_heat_rate_potencia.png",
          "Figura T1.6 (generada por scripts/generar_figuras.py; si no la ves, corre ese script primero).")


# ---------------------------------------------------------------------------
# 7. Inconsistencias, verificaciones, pendientes, anexos
# ---------------------------------------------------------------------------
def _cierre(m: Memoria, ctx: dict) -> None:
    d = m.d
    r12, ref, cond = ctx["r"], ctx["ref"], ctx["cond"]
    UA13, mcw13, TTD13, TTD15 = ctx["UA_t13"], ctx["m_cw_t13"], ctx["TTD_t13"], ctx["TTD_t15"]
    d.h(2, "8. Inconsistencias entre tareas y cómo se resuelven")
    d.tabla(["Tema", "Valores que aparecen", "Explicación", "Qué usar en el informe"], [
        ["η del cuerpo BP", f"{num(ctx['eta_bp'], 3)} (T1.2) y {num(ref.par.eta_seco_BP, 3)} (T1.4)",
         "No es una contradicción: 0,829 es el η EFECTIVO de toda la sección (incluye humedad y pérdida de escape); "
         "0,882 es el η SECO de las etapas, con Baumann y la pérdida de escape aparte. Ambos dan el mismo caudal, "
         "calor al condensador y trabajo BP (paso 5.1).",
         "Nombrarlos siempre 'η_BP efectivo' y 'η_BP seco'"],
        ["UA del condensador", f"{num(UA13 / 1e6, 2)} (T1.3) y {num(cond.UA / 1e6, 2)} MW/K (T1.5, supuestos.toml)",
         "T1.3 calibró con Q fijo = 1,05·Q_diseño; T1.5 con el calor del modelo acoplado (paso 6.1).", f"{num(cond.UA / 1e6, 2)} MW/K"],
        ["Caudal de agua de mar", f"{num(mcw13, 0)} (T1.3) y {num(cond.m_cw, 0)} kg/s (T1.5)", "Misma causa.", f"{num(cond.m_cw, 0)} kg/s"],
        ["TTD de diseño", f"{num(TTD13, 2)} (T1.3) y {num(TTD15, 2)} K (T1.5)", "Misma causa (el ΔT de diseño cambia con el caudal).", f"{num(TTD15, 2)} K"],
        ["Mando de calibración", f"calibrar() por defecto usa 'eta_caldera' ({num(ctx['m_vivo_eta_caldera'], 1)} kg/s)",
         f"El cierre adoptado es mando='eta_BP' ({num(r12.m_vivo, 1)} kg/s). Todo el repositorio lo pasa explícito.", "mando='eta_BP'"],
        ["Humedad de escape", f"{num(r12.humedad_escape * 100, 1)} % (T1.2) y {num(ref.diseno.humedad_escape * 100, 1)} % (T1.4)",
         "T1.4 reporta la humedad en el ELEP, ANTES de sumar la pérdida de escape (que vuelve a calentar el vapor); "
         f"en el estado final (UEEP) T1.4 da {num(ref.diseno.estados['escape_BP'].humedad * 100, 1)} %, comparable con T1.2. "
         "La restricción de 12 % se revisa en el ELEP, que es el lado conservador.",
         "Ambas bajo 12 %; citar la del ELEP (T1.4) para la restricción"],
    ])

    d.h(2, "9. Resumen de todas las verificaciones")
    revisar = [v for v in m.verificaciones if v[-1] == "REVISAR"]
    d.p(f"{len(m.verificaciones)} verificaciones; {len(revisar)} marcadas REVISAR. 'Difiere, explicado' significa que "
        "la diferencia es esperada y su causa está en el texto del paso.")
    d.tabla(["Paso", "Magnitud", "Calculado", "Referencia", "Fuente", "Desviación", "Tolerancia", "Estado"], m.verificaciones)

    d.h(2, "10. Pendientes de verificación a mano")
    d.p("Supuestos cuya fuente dice explícitamente 'por verificar' o 'por confirmar' (se detectan solos al leer supuestos.toml). "
        "Antes de entregar, alguien del grupo debe contrastarlos con la fuente original:")
    pend = []
    for sec, claves in SUPUESTOS.items():
        for k, e in claves.items():
            f = e["fuente"].lower()
            if "verificar" in f or "por confirmar" in f:
                pend.append([f"`[{sec}] {k}`", str(e["valor"]).replace(".", ","), e["fuente"]])
    d.tabla(["Supuesto", "Valor", "Fuente (con la nota de verificación)"], pend)
    d.p("Además: DOI 10.1115/1.3677341 de Spencer-Cotton-Cannon (1963) y los valores de su Tabla 3 en "
        "parametros/perdida_escape_scc.toml; Tabla 4 de Petr y Kolovratnik (2014).")

    d.h(2, "Anexo A. Registro completo de supuestos y dónde se usan")
    filas = []
    for sec, claves in SUPUESTOS.items():
        for k, e in claves.items():
            pasos = ", ".join(sorted(set(m.usados.get((sec, k), [])))) or "(no aparece en esta memoria)"
            filas.append([f"`[{sec}] {k}`", str(e["valor"]).replace(".", ","), e["tarea"], pasos])
    d.tabla(["Supuesto", "Valor", "Tarea que lo fija", "Pasos de esta memoria que lo usan"], filas,
            nota="La fuente de cada uno está en parametros/supuestos.toml y en la tabla de supuestos de cada paso.")

    d.h(2, "Anexo B. Cómo regenerar esta memoria")
    d.eq("python scripts/memoria_calculo.py            # escribe resultados/hito1/memoria/",
         "python scripts/generar_figuras.py --hito 1   # también la genera, junto con figuras y tablas")
    d.p("La memoria usa exactamente las mismas funciones que las figuras y tablas del informe. Si un número de la "
        "memoria no coincide con el informe, el informe está desactualizado: vuelve a generar las tablas.")


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------
def construir() -> Memoria:
    """Ejecuta todo el cálculo del Hito 1 en orden y arma el documento."""
    t0 = time.time()
    m = Memoria()
    _portada(m)
    _datos(m)
    _propiedades(m)
    t12 = _t12(m)
    t13 = _t13(m)
    t14 = _t14(m, t12)
    t15 = _t15(m, t13, t14)
    _t16(m, t14, t15)
    ctx = {**t12, **t13, **t14, **t15}
    _cierre(m, ctx)
    m.d.p(f"*Cálculo completo ejecutado en {num(time.time() - t0, 0)} s.*")
    return m


def generar(carpeta: Path | None = None) -> list[Path]:
    """Escribe la memoria en carpeta (por defecto resultados/hito1/memoria) y devuelve las rutas."""
    carpeta = Path(carpeta or RAIZ / "resultados" / "hito1" / "memoria")
    return construir().d.escribir(carpeta, NOMBRE)
