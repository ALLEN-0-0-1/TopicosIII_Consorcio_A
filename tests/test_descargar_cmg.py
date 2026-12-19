"""Prueba del lector del CSV de costos marginales del CEN (sin red: ZIP armado en memoria)."""
import datetime as dt
import importlib.util
import io
import zipfile
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("descargar_cmg", Path(__file__).parents[1] / "scripts" / "descargar_cmg.py")
D = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(D)


def _zip(filas):
    txt = "BARRA;BARRA INFO ID;BARRA INFO NOMBRE;FECHA;HORA;MINUTO;CMg[CLP/KWh];CMg[USD/MWh];INTERVALO;REPORTE\n"
    txt += "".join(f"{b};1;x;20251201;{h};{m};{c};{u};15;R\n" for b, h, m, c, u in filas)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("PromediosBarras_20251201_20251201_R.csv", txt.encode("latin-1"))
        z.writestr("otro.csv", "nada")
    return buf.getvalue()


def test_promedia_cuartos_de_hora_y_filtra_barras():
    f = [("BOCAMINA______154", 20, m, 50.0, u) for m, u in zip((0, 15, 30, 45), (50.0, 54.0, 58.0, 62.0))]
    f.append(("OTRA__________220", 20, 0, 1.0, 999.0))
    r = D.leer_promedios(_zip(f))
    assert set(r) == {("BOCAMINA______154", 20)}
    assert r[("BOCAMINA______154", 20)][0] == pytest.approx(56.0)


def test_zip_sin_csv_falla():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("otro.csv", "nada")
    with pytest.raises(ValueError):
        D.leer_promedios(buf.getvalue())


def test_respaldo_con_comparativo():
    txt = ("FECHA;HORA;MINUTO;BARRA;INFO_BARRA_ID;INFO_BARRA_NOMBRE;CMG_EN_LINEA[USD/MWh];CMG_REAL_PRE[USD/MWh];"
           "CMG_REAL_DEF[USD/MWh];USD;MODIFICADO\n"
           "20250803;5;0;BOCAMINA______154;1;x;1;1;40.0;900;NO\n20250803;5;15;BOCAMINA______154;1;x;1;1;44.0;900;NO\n")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("sub/CmgBarrasComparativo_20250803_20250803_15.csv", txt.encode("latin-1"))
    r = D.leer_promedios(buf.getvalue())
    assert r[("BOCAMINA______154", 5)][0] == pytest.approx(42.0)


def test_carpetas_cruzan_el_anio():
    assert D.carpetas(dt.date(2025, 12, 31), 2) == ["2025/12", "2026/01", "2026/02"]
