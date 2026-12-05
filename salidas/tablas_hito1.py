"""Tablas del informe del Hito 1 (CSV para revisar en Excel + .tex para el informe).

Por qué existe: las figuras ya salían de scripts/generar_figuras.py, pero los números que el
informe cita (validación, punto de diseño, extracciones, hipótesis del condensador, exergías) se
copiaban a mano desde prints. Copiar a mano rompe la regla "todo regenerable por script" y es
donde se cuelan errores de transcripción. Cada función de aquí recalcula con el código del
repositorio y escribe resultados/hito1/tablas/<nombre>.csv y .tex.

Cierre del balance usado en todas las tablas: calibrar(mando="eta_BP"), el cierre A adoptado el
5/12/2026 (HR 9600 kJ/kWh, η_BP 0,829, vapor vivo 283,5 kg/s). OJO: calibrar() sin argumentos usa
mando="eta_caldera" y da otro punto (277 kg/s); por eso se pasa explícito.
"""
from __future__ import annotations

import sys
from pathlib import Path

from salidas import validacion as V
from salidas.tablas import Columna, escribir_ambas

K0 = 273.15
RAIZ = Path(__file__).resolve().parents[1]


def cierre_diseno():
    """Balance de diseño con el cierre adoptado (mando η_BP)."""
    from ciclo import balance_diseno as bd
    r, _ = bd.calibrar(mando="eta_BP")
    return r


def _num(x: float, dec: int) -> str:
    return f"{x:.{dec}f}".replace(".", ",")


# --- Validación (T1.1, "Validación obligatoria") --------------------------------------------------
def tabla_validacion(carpeta: Path) -> list[Path]:
    """Tabla completa (anexo) y resumen por capacidad (cuerpo del informe)."""
    filas = V.puntos()
    nota = ("Desviación = |modelo/referencia - 1|. Tolerancia declarada del proyecto: 0,5 %. "
            "Las filas 'explicada' superan la tolerancia y se justifican en el texto. "
            "Fuentes completas en salidas/validacion.py.")
    return (escribir_ambas(carpeta, "h1_T1_1_validacion_completa", filas, V.COLUMNAS,
                           "Validación del módulo de propiedades contra fuentes independientes", nota, ancho=True)
            + escribir_ambas(carpeta, "h1_T1_1_validacion_resumen", V.resumen(filas), V.COLUMNAS_RESUMEN,
                             "Resumen de la validación por capacidad", nota, ancho=True))


# --- T1.2 punto de diseño y extracciones ---------------------------------------------------------
COL_DISENO = [Columna("mag", "Magnitud"), Columna("valor", "Valor"), Columna("unidad", "Unidad"),
              Columna("origen", "Origen")]

COL_EXTR = [
    Columna("nombre", "Calentador"), Columna("ext", "Extracción"),
    Columna("p_ext", "p extracción [kPa]", 1, 1e-3), Columna("T_ext", "T extracción [°C]", 1),
    Columna("h_ext", "h extracción [kJ/kg]", 1, 1e-3), Columna("y", "y [kg/kg vv]", 4),
    Columna("m", "Caudal [kg/s]", 2), Columna("T_ent", "T agua entrada [°C]", 1),
    Columna("T_sal", "T agua salida [°C]", 1), Columna("Q", "Calor al agua [MW]", 1, 1e-6),
]


def filas_punto_diseno(r) -> list[dict]:
    c = r.cfg
    m = r.m_vivo
    return [
        dict(mag="Potencia bruta", valor=_num(c.P_bruta / 1e6, 1), unidad="MW", origen="Tabla 1"),
        dict(mag="Potencia neta", valor=_num(r.P_neta / 1e6, 1), unidad="MW", origen="Resultado"),
        dict(mag="Heat rate neto (PCS)", valor=_num(r.heat_rate_kJ_kWh, 0), unidad="kJ/kWh",
             origen="Tabla 1 (objetivo de calibración)"),
        dict(mag="η caldera (PCS)", valor=_num(c.eta_caldera * 100, 1), unidad="%",
             origen="Supuesto (Spliethoff 2010, 94 % PCI)"),
        dict(mag="η isentrópico BP (sección)", valor=_num(c.eta_BP, 3), unidad="-",
             origen="Calibrado para cerrar el heat rate"),
        dict(mag="Caudal de vapor vivo", valor=_num(m, 1), unidad="kg/s", origen="Resultado"),
        dict(mag="Calor del combustible", valor=_num(r.Q_combustible / 1e6, 1), unidad="MW", origen="Resultado"),
        dict(mag="Calor al vapor (caldera)", valor=_num(r.q_caldera * m / 1e6, 1), unidad="MW",
             origen="Resultado"),
        dict(mag="Calor al condensador", valor=_num(r.q_condensador * m / 1e6, 1), unidad="MW",
             origen="Resultado"),
        dict(mag="Trabajo de turbinas", valor=_num(r.w_turbina * m / 1e6, 1), unidad="MW", origen="Resultado"),
        dict(mag="Trabajo de bombas", valor=_num(r.w_bombas * m / 1e6, 1), unidad="MW", origen="Resultado"),
        dict(mag="Rendimiento del ciclo", valor=_num(r.eta_ciclo * 100, 1), unidad="%", origen="Resultado"),
        dict(mag="Presión de condensación", valor=_num(c.p_cond / 1e3, 1), unidad="kPa", origen="Tabla 1"),
        dict(mag="Humedad de escape", valor=_num(r.humedad_escape * 100, 1), unidad="%",
             origen="Resultado (límite 12 %)"),
        dict(mag="Flujo volumétrico de escape", valor=_num(r.V_escape, 0), unidad="m³/s", origen="Resultado"),
        dict(mag="Vapor a la turbina de la BAA", valor=_num(r.y_TBAA * m, 2), unidad="kg/s", origen="Resultado"),
        dict(mag="Error de cierre del balance", valor=f"{r.error_balance:.1e}".replace(".", ","), unidad="-",
             origen="Verificación"),
    ]


def filas_extracciones(r) -> list[dict]:
    """Una fila por calentador. La extracción E2 es el recalentado frío (escape AP)."""
    nombre_estado = {"E2": "rh_frio"}
    filas = []
    for c in r.calentadores:
        e = r.estados[nombre_estado.get(c.extraccion, c.extraccion)]
        filas.append(dict(nombre=c.nombre, ext=c.extraccion, p_ext=c.p_ext, T_ext=e.T - K0, h_ext=e.h,
                          y=c.y, m=c.y * r.m_vivo, T_ent=c.T_ent - K0, T_sal=c.T_sal - K0,
                          Q=c.Q_por_kg * r.m_vivo))
    return filas


def tabla_diseno(carpeta: Path, r=None) -> list[Path]:
    r = r or cierre_diseno()
    nota = ("Cierre A del 5/12/2026: calibrar(mando = 'eta_BP'). y = caudal extraído por kg de vapor vivo. "
            "Calor al agua por calentador referido al caudal de vapor vivo.")
    return (escribir_ambas(carpeta, "h1_T1_2_punto_diseno", filas_punto_diseno(r), COL_DISENO,
                           "Punto de diseño de la unidad (T1.2)", nota)
            + escribir_ambas(carpeta, "h1_T1_2_extracciones", filas_extracciones(r), COL_EXTR,
                             "Extracciones y calentadores en el punto de diseño (T1.2)", nota, ancho=True))


# --- T1.3 hipótesis del condensador --------------------------------------------------------------
COL_COND = [
    Columna("hip", "Hipótesis"), Columna("criterio", "Criterio de calibración"),
    Columna("UA", "UA [MW/K]", 1, 1e-6), Columna("UA_rel", "UA / UA_B", 2),
    Columna("TTD", "TTD diseño [K]", 2), Columna("p_min", "p mar 11 °C [kPa]", 2, 1e-3),
    Columna("p_med", "p mar 13,5 °C [kPa]", 2, 1e-3), Columna("p_max", "p mar 16,5 °C [kPa]", 2, 1e-3),
    Columna("V_max", "V escape máx [%]", 0, 100), Columna("veredicto", "Restricciones"),
]


def tabla_condensador(carpeta: Path) -> list[Path]:
    sys.path.insert(0, str(RAIZ / "scripts"))
    import t13_consistencia_condensador as t13
    nota = ("UA y caudal de mar constantes (ΔT = 8 K a 105 % con mar 16,5 °C). Presiones a 100 % de carga. "
            "V escape máx: peor caso en mar 11-16,5 °C y carga 40-105 %, con la línea de expansión estimada "
            "de scripts/t13_consistencia_condensador.py (límite 115 %). Hipótesis adoptada: A.")
    return escribir_ambas(carpeta, "h1_T1_3_hipotesis_condensador", t13.hipotesis(), COL_COND,
                          "Hipótesis de calibración del condensador (T1.3)", nota, ancho=True)


# --- C7 exergía de los estados principales ---------------------------------------------------------
COL_EX = [
    Columna("estado", "Estado"), Columna("p", "p [kPa]", 1, 1e-3), Columna("T", "T [°C]", 1),
    Columna("h", "h [kJ/kg]", 1, 1e-3), Columna("s", "s [kJ/(kg·K)]", 4, 1e-3),
    Columna("ex", "ex física [kJ/kg]", 1, 1e-3), Columna("m", "Caudal [kg/s]", 1),
    Columna("Ex", "Flujo de exergía [MW]", 1, 1e-6),
]

ESTADOS_EX = [("vivo", "Vapor vivo"), ("rh_frio", "Recalentado frío"), ("rh_caliente", "Recalentado caliente"),
              ("escape_MP", "Cruce MP-BP"), ("escape_BP", "Escape BP"), ("pozo", "Condensado (pozo caliente)"),
              ("agua_alimentacion", "Agua de alimentación")]


def filas_exergia(r) -> list[dict]:
    """Exergía física por kg y, donde el caudal es directo del balance, el flujo de exergía."""
    from propiedades import exergia as X
    em = X.EstadoMuerto.desde_parametros()
    caudal = {"vivo": r.m_vivo, "agua_alimentacion": r.m_vivo, "escape_BP": r.m_cond_vapor}
    filas = []
    for clave, nombre in ESTADOS_EX:
        e = r.estados[clave]
        ex = X.fisica_agua(e, em)
        m = caudal.get(clave)
        filas.append(dict(estado=nombre, p=e.p, T=e.T - K0, h=e.h, s=e.s, ex=ex, m=m,
                          Ex=None if m is None else m * ex))
    return filas


def tabla_exergia(carpeta: Path, r=None) -> list[Path]:
    from propiedades import exergia as X
    r = r or cierre_diseno()
    em = X.EstadoMuerto.desde_parametros()
    nota = (f"Estado muerto: T0 = {_num(em.T0 - K0, 1)} °C, p0 = {_num(em.p0 / 1e3, 3)} kPa "
            "(parametros/supuestos.toml [estado_muerto]). Caudal solo donde sale directo del balance.")
    return escribir_ambas(carpeta, "h1_T1_1_exergia_estados", filas_exergia(r), COL_EX,
                          "Exergía física de los estados principales en el punto de diseño (C7)", nota, ancho=True)
