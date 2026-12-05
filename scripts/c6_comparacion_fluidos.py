"""C6: tabla comparativa de fluidos para la bomba de calor (sumidero 200 °C).

Ejecutar desde la raíz:   python scripts/c6_comparacion_fluidos.py
(también la llama scripts/generar_figuras.py). Escribe datos/procesados/C6_comparacion_fluidos.csv.

Condensación a T_sumidero_max + 5 K (acercamiento supuesto). Dos temperaturas de evaporación de la
ETAPA SUPERIOR, porque desde el mar (13,5 °C) a 205 °C el salto es de ~190 K y ningún fluido lo hace
en una etapa con COP razonable: hará falta una cascada o una fuente más tibia (decisión del Hito 2).
"""
import csv
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from parametros import dato, supuesto
from propiedades import fluido_bc as B
from propiedades.agua import PropiedadError

K0 = 273.15
CANDIDATOS = ["Water", "CycloPentane", "n-Hexane", "Cyclohexane", "Toluene", "MM",
              "n-Pentane", "R1336mzz(Z)", "R1233zd(E)", "R245fa"]
ACERCAMIENTO_COND = supuesto("bomba_calor_C6", "acercamiento_cond_K")
T_EVAP_C = (supuesto("bomba_calor_C6", "T_ev_barrido_bajo_C"), supuesto("bomba_calor_C6", "T_ev_barrido_alto_C"))


def main() -> Path:
    T_cond = dato("consorcio_a", "bomba_calor", "T_sumidero_max_C") + ACERCAMIENTO_COND + K0
    eta = dato("consorcio_a", "bomba_calor", "eta_isentropica_compresor")
    filas = []
    for T_ev in T_EVAP_C:
        for f in CANDIDATOS:
            try:
                c = B.ciclo_simple(f, T_ev + K0, T_cond, eta)
                filas.append(dict(fluido=f, T_ev_C=T_ev, T_crit_C=round(c.T_crit - K0, 1), p_ev_bar=round(c.p_ev / 1e5, 2),
                                  p_cond_bar=round(c.p_cond / 1e5, 2), razon_p=round(c.razon_p, 1),
                                  T_desc_C=round(c.T_desc - K0, 0), SH_IHX_K=round(c.SH_IHX, 0), COP=round(c.COP, 2),
                                  COP_sobre_Carnot=round(c.COP / c.COP_carnot, 2), VHC_MJ_m3=round(c.VHC / 1e6, 2),
                                  seguridad=c.seguridad, descartado=""))
            except PropiedadError as e:
                filas.append(dict(fluido=f, T_ev_C=T_ev, descartado=str(e)))
    ruta = RAIZ / "datos" / "procesados" / "C6_comparacion_fluidos.csv"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    campos = list(filas[0].keys())
    with open(ruta, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=campos)
        w.writeheader()
        w.writerows(filas)
    return ruta


if __name__ == "__main__":
    print(main())
