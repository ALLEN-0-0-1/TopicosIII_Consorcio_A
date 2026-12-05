"""C6: tabla comparativa de fluidos para la bomba de calor (sumidero 200 °C).

Ejecutar desde la raíz:   python scripts/c6_comparacion_fluidos.py
(también la llama scripts/generar_figuras.py). Escribe en resultados/hito1/tablas/:
  h1_C6_comparacion_fluidos.csv  todos los fluidos, con el motivo de cada descarte;
  h1_C6_comparacion_fluidos.tex  solo los aceptados (la tabla del informe).

Condensación a T_sumidero_max + 5 K (acercamiento supuesto). Dos temperaturas de evaporación de la
ETAPA SUPERIOR, porque desde el mar (13,5 °C) a 205 °C el salto es de ~190 K y ningún fluido lo hace
en una etapa con COP razonable: hará falta una cascada o una fuente más tibia (decisión del Hito 2).
"""
import CoolProp.CoolProp as CP
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from parametros import dato, supuesto
from propiedades import fluido_bc as B
from salidas.tablas import Columna, escribir_tabla, escribir_tabla_latex
from propiedades.agua import PropiedadError

K0 = 273.15
CANDIDATOS = ["Water", "CycloPentane", "n-Hexane", "Cyclohexane", "Toluene", "MM",
              "n-Pentane", "R1336mzz(Z)", "R1233zd(E)", "R245fa"]
ACERCAMIENTO_COND = supuesto("bomba_calor_C6", "acercamiento_cond_K")
T_EVAP_C = (supuesto("bomba_calor_C6", "T_ev_barrido_bajo_C"), supuesto("bomba_calor_C6", "T_ev_barrido_alto_C"))


# Columnas de la tabla para personas (salidas/tablas.py). Los fluidos descartados conservan su
# T_crit, que es justamente el motivo del descarte.
COLUMNAS = [
    Columna("fluido", "Fluido"),
    Columna("T_ev_C", "T evaporación [°C]", 0),
    Columna("T_cond_C", "T condensación [°C]", 0),
    Columna("T_crit_C", "T crítica [°C]", 1),
    Columna("p_ev_bar", "p evaporación [bar]", 2),
    Columna("p_cond_bar", "p condensación [bar]", 2),
    Columna("razon_p", "Razón de presiones [-]", 1),
    Columna("T_desc_C", "T descarga compresor [°C]", 0),
    Columna("SH_IHX_K", "Recalentamiento en IHX [K]", 0),
    Columna("COP", "COP [-]", 2),
    Columna("COP_sobre_Carnot", "COP / COP Carnot [-]", 2),
    Columna("VHC_MJ_m3", "Capacidad volumétrica VHC [MJ/m³]", 2),
    Columna("seguridad", "Seguridad (ASHRAE 34)"),
    Columna("estado", "Estado"),
]


def main(carpeta: Path | None = None) -> list[Path]:
    carpeta = Path(carpeta or RAIZ / "resultados" / "hito1" / "tablas")
    T_cond = dato("consorcio_a", "bomba_calor", "T_sumidero_max_C") + ACERCAMIENTO_COND + K0
    eta = dato("consorcio_a", "bomba_calor", "eta_isentropica_compresor")
    filas = []
    for T_ev in T_EVAP_C:
        for f in CANDIDATOS:
            fila = dict(fluido=f, T_ev_C=T_ev, T_cond_C=T_cond - K0)
            try:
                c = B.ciclo_simple(f, T_ev + K0, T_cond, eta)
                fila.update(T_crit_C=c.T_crit - K0, p_ev_bar=c.p_ev / 1e5, p_cond_bar=c.p_cond / 1e5,
                            razon_p=c.razon_p, T_desc_C=c.T_desc - K0, SH_IHX_K=c.SH_IHX, COP=c.COP,
                            COP_sobre_Carnot=c.COP / c.COP_carnot, VHC_MJ_m3=c.VHC / 1e6,
                            seguridad=c.seguridad, estado="aceptado")
            except PropiedadError as e:
                fila["estado"] = "descartado: " + str(e).removeprefix(f"{f}: ")
                try:  # la T_crit explica el descarte; si CoolProp no trae el fluido, queda vacía
                    fila["T_crit_C"] = CP.PropsSI("Tcrit", f) - K0
                except ValueError:
                    pass
            filas.append(fila)
    # Primero los aceptados (por T_ev y COP descendente), luego los descartados.
    filas.sort(key=lambda r: (r["estado"] != "aceptado", r["T_ev_C"], -(r.get("COP") or 0)))
    aceptados = [r for r in filas if r["estado"] == "aceptado"]
    nota = (f"Ciclo simple con IHX, eta_s = {eta:g}. Descartados (ver CSV): T_crit < T_cond + 15 K. "
            "Alternativas, no selección: la temperatura de trabajo de la bomba de calor se fija en el Hito 2.")
    return [escribir_tabla(carpeta / "h1_C6_comparacion_fluidos.csv", filas, COLUMNAS),
            escribir_tabla_latex(carpeta / "h1_C6_comparacion_fluidos.tex", aceptados,
                                 [c for c in COLUMNAS if c.clave != "estado"],
                                 "Alternativas de fluido para la bomba de calor (C6)", "tab:h1_C6_comparacion_fluidos",
                                 nota, ancho=True)]


if __name__ == "__main__":
    print(main())
