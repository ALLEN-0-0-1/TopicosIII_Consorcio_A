"""Pruebas de T2.6: mar estacional, lectura de precios y despacho anual.

- El mar respeta mínimo, media y máximo de la Tabla 1 (el segundo armónico no corre la media).
- Precios: las horas faltantes se rellenan con días vecinos.
- Despacho: balance del estado de carga hora a hora, sin cargar y descargar a la vez, sin pasar la
  capacidad; con precio constante no conviene operar (todo ciclo pierde energía).
"""
import csv

import numpy as np
import pytest

from ciclo import exergia_planta as EP
from ciclo import operacion_anual as OA
from parametros import dato

K0 = 273.15


@pytest.fixture(scope="module")
def base():
    ref, cond = EP.base()
    return ref, cond, OA.tabla_descarga(ref, cond, paso_K=1.0)


def test_mar_respeta_tabla_1():
    T = OA.T_mar_horaria() - K0
    assert T.min() == pytest.approx(dato("unidad", "agua_mar", "T_min_C"), abs=0.01)
    assert T.max() == pytest.approx(dato("unidad", "agua_mar", "T_max_C"), abs=0.01)
    assert T.mean() == pytest.approx(dato("unidad", "agua_mar", "T_media_C"), abs=0.01)


def test_precios_rellena_faltantes(tmp_path):
    ruta = tmp_path / "p.csv"
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["fecha", "hora", "barra", "cmg_usd_mwh", "cmg_clp_kwh"])
        for d in ("2025-01-01", "2025-01-03"):
            for h in range(24):
                w.writerow([d, h, "BOCAMINA______154", 10.0 * h, 0])
    p, avisos = OA.leer_precios(ruta, "BOCAMINA______154")
    assert p.size == 8760 and not np.isnan(p).any()
    assert p[24 + 5] == pytest.approx(50.0)          # 2 de enero copiado de un vecino
    assert avisos


def test_despacho_balance(base):
    ref, cond, tb = base
    h = np.arange(8760) % 24
    precio = np.where((h >= 8) & (h < 18), 0.0, 60.0)
    op = OA.despachar(ref, cond, precio, tabla=tb)
    Pc = dato("consorcio_a", "almacenamiento", "potencia_carga_max_MW")
    assert (op.soc >= -1e-6).all() and (op.soc <= op.soc_max + 1e-6).all()
    assert (op.carga + Pc * op.descarga <= Pc + 1e-6).all()
    Q = tb.en(op.T_mar, "Q_sal") / 1e6
    rt_perd = (op.soc[:-1] + op.k_c * op.carga - op.descarga * Q) - op.soc[1:]
    assert np.allclose(rt_perd, rt_perd[0], atol=1e-5)    # pérdida constante de los tanques
    assert op.soc[0] == pytest.approx(op.soc[-1], abs=1e-6)
    assert 0.3 < op.eta_RT_anual < 0.42
    r = OA.restricciones(op)
    assert sum(r["violadas"].values()) == 0


def test_precio_constante_no_opera(base):
    ref, cond, tb = base
    op = OA.despachar(ref, cond, np.full(8760, 50.0), tabla=tb)
    assert op.E_descargada < 1.0
