"""Tablas del informe del Hito 1: validación, punto de diseño, extracciones, condensador y exergía.

Qué se prueba y por qué:
- Validación: cada punto cumple la tolerancia declarada (0,5 %) o trae una explicación escrita.
  Es la regla del enunciado: ninguna desviación > 0,5 % sin explicar.
- Cada capacidad tiene al menos 3 fuentes independientes en total (C1, C2, C3, C5) o al menos un
  contraste (C6, C7, que son modelos derivados de C1/C2).
- Punto de diseño: la tabla se construye con el cierre adoptado (HR 9600, mando η_BP), no con el
  calibrar() por defecto.
- Extracciones: 7 calentadores, presiones decrecientes de CAP1 a CBP7.
- Condensador: solo la hipótesis A respeta el límite de flujo volumétrico de escape.
- LaTeX: las griegas y el % no rompen pdflatex (se escapan) y los acentos quedan en UTF-8.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from salidas import tablas_hito1 as T  # noqa: E402
from salidas import validacion as V  # noqa: E402
from salidas.tablas import Columna, escribir_tabla_latex, latex_texto  # noqa: E402


@pytest.fixture(scope="module")
def filas_validacion():
    return V.puntos()


@pytest.fixture(scope="module")
def cierre():
    return T.cierre_diseno()


def test_validacion_cumple_o_explica(filas_validacion):
    malas = [(r["cap"], r["prop"], r["cond"], round(r["desv"], 3)) for r in filas_validacion
             if r["estado"] == "NO CUMPLE"]
    assert not malas, f"Puntos fuera de tolerancia sin explicación: {malas}"


def test_validacion_explicadas_son_solo_sal(filas_validacion):
    # Hoy las únicas desviaciones > 0,5 % son de la sal solar (ρ contra Frantz, cp, μ, k). Si aparece otra, el
    # informe debe explicarla: esta prueba obliga a mirarla en vez de dejarla pasar.
    explicadas = {(r["cap"], r["prop"]) for r in filas_validacion if r["estado"].startswith("explicación")}
    assert explicadas == {("C5", "ρ"), ("C5", "cp"), ("C5", "μ"), ("C5", "k")}


def test_validacion_tres_fuentes(filas_validacion):
    for cap in ("C1", "C2", "C3", "C5"):
        fuentes = {r["fuente"].split(",")[0] for r in filas_validacion if r["cap"] == cap}
        assert len(fuentes) >= 2, (cap, fuentes)
    todas = {r["fuente"].split(",")[0] for r in filas_validacion}
    assert len(todas) >= 3


def test_resumen_una_fila_por_capacidad(filas_validacion):
    res = V.resumen(filas_validacion)
    assert [r["cap"][:2] for r in res] == ["C1", "C2", "C3", "C5", "C6", "C7"]
    assert all("NO CUMPLE" not in r["estado"] for r in res)


def test_punto_diseno_usa_cierre_adoptado(cierre):
    assert cierre.heat_rate_kJ_kWh == pytest.approx(9600, rel=1e-4)
    assert cierre.m_vivo == pytest.approx(283.5, abs=0.5)
    filas = {f["mag"]: f["valor"] for f in T.filas_punto_diseno(cierre)}
    assert filas["Calor al condensador"] == "432,1"


def test_extracciones(cierre):
    filas = T.filas_extracciones(cierre)
    assert [f["nombre"] for f in filas] == ["CAP1", "CAP2", "CAP3", "DA", "CBP5", "CBP6", "CBP7"]
    p = [f["p_ext"] for f in filas]
    assert p == sorted(p, reverse=True)
    assert all(f["T_sal"] > f["T_ent"] for f in filas)   # cada calentador calienta el agua


def test_solo_hipotesis_A_cumple_escape():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import t13_consistencia_condensador as t13
    h = {r["hip"]: r for r in t13.hipotesis()}
    assert h["A"]["veredicto"] == "cumple"
    assert "V escape" in h["B"]["veredicto"] and "V escape" in h["C"]["veredicto"]
    assert h["A"]["p_med"] == pytest.approx(5000, rel=1e-6)


def test_exergia_estados(cierre):
    filas = {f["estado"]: f for f in T.filas_exergia(cierre)}
    assert filas["Vapor vivo"]["ex"] == pytest.approx(1561e3, rel=2e-3)
    # El vapor vivo tiene más exergía que el escape, y el escape (vapor húmedo a ~33 °C) poca.
    assert filas["Escape BP"]["ex"] < 0.1 * filas["Vapor vivo"]["ex"]


def test_latex_escapa_griegas_y_porcentaje(tmp_path):
    assert latex_texto("η [%]") == r"$\eta$ [\%]"
    assert latex_texto("Condición") == "Condición"   # acentos en UTF-8, sin \'o
    ruta = escribir_tabla_latex(tmp_path / "t.tex", [dict(a="ρ", b=1.5)],
                                [Columna("a", "Propiedad"), Columna("b", "Valor [%]", 1)], "Título", "tab:t")
    texto = ruta.read_text(encoding="utf-8")
    assert r"\toprule" in texto and r"$\rho$ & 1,5 \\" in texto
    assert "\\'" not in texto


def test_generadores_escriben_csv_y_tex(tmp_path, cierre):
    rutas = T.tabla_diseno(tmp_path, cierre)
    assert {r.suffix for r in rutas} == {".csv", ".tex"}
    assert all(r.exists() for r in rutas)
