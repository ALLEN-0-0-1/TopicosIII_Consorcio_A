"""Anexo C: registro de supuestos generado desde parametros/supuestos.toml.

Qué se prueba y por qué:
- Completitud: la tabla tiene exactamente los supuestos del archivo, ni uno menos. La regla del
  curso es que todo supuesto no declarado es un error; si la tabla filtrara alguno, el informe
  dejaría de declarar algo que el código sí usa.
- Cada sección tiene un título legible (TITULOS_SUPUESTOS): avisa cuando alguien agrega una
  sección nueva al archivo y olvida nombrarla para el anexo.
- Unidades: el sufijo de la clave se lee de más largo a más corto ("_MW_K" es MW/K, no K).
- Valores: se copian sin redondear y con coma decimal (es un registro, no un resultado).
- Marcas: un supuesto cuya fuente dice "por verificar" o "provisional" queda marcado en el CSV.
- LaTeX: el .tex usa longtable (la tabla ocupa varias páginas) y escapa los guiones bajos.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from parametros import SUPUESTOS  # noqa: E402
from salidas import tablas_hito1 as T  # noqa: E402


def test_tabla_tiene_todos_los_supuestos():
    grupos = T.filas_supuestos()
    en_tabla = {(f["seccion"], f["clave"]) for _, filas in grupos for f in filas}
    en_archivo = {(s, k) for s, entradas in SUPUESTOS.items() for k in entradas}
    assert en_tabla == en_archivo
    assert len(grupos) == len(SUPUESTOS)


def test_supuestos_titulos():
    sin_titulo = [s for s in SUPUESTOS if s not in T.TITULOS_SUPUESTOS]
    assert not sin_titulo, f"Agregar un título en TITULOS_SUPUESTOS para: {sin_titulo}"


def test_unidades_por_sufijo():
    assert T.unidad_supuesto("UA_MW_K") == "MW/K"
    assert T.unidad_supuesto("TTD_K") == "K"
    assert T.unidad_supuesto("p_kPa") == "kPa"
    assert T.unidad_supuesto("p_descarga_BAA_MPa") == "MPa"
    assert T.unidad_supuesto("caudal_mar_kg_s") == "kg/s"
    assert T.unidad_supuesto("T_tanque_frio_C") == "°C"
    assert T.unidad_supuesto("area_por_flujo_m2") == "m²"
    assert T.unidad_supuesto("largo_alabe_m") == "m"
    assert T.unidad_supuesto("frantz_R_J_molK") == "J/(mol·K)"
    assert T.unidad_supuesto("x_CO2") == "mol/mol"
    assert T.unidad_supuesto("eta_BAA") == "-"


def test_valores_sin_redondear_y_con_coma():
    assert T._valor_supuesto(101.325) == "101,325"
    assert T._valor_supuesto(0.00042) == "0,00042"
    assert T._valor_supuesto(14106.0) == "14106"
    assert T._valor_supuesto("A") == "A"
    assert T._valor_supuesto(float("nan")) == "pendiente (nan)"


def test_marca_por_verificar():
    falso = {"prueba": {
        "a_K": {"valor": 1.0, "fuente": "Libro X, p. 3", "tarea": "T1.2"},
        "b_K": {"valor": 2.0, "fuente": "Paper Y, DOI por verificar", "tarea": "T1.2"},
    }}
    filas = T.filas_supuestos(falso)[0][1]
    assert [f["estado"] for f in filas] == ["declarado", "por verificar"]


def test_archivos_csv_y_latex(tmp_path):
    csv, tex = T.tabla_supuestos(tmp_path)
    texto = tex.read_text(encoding="utf-8")
    assert r"\begin{longtable}" in texto and r"\end{longtable}" in texto
    assert r"coef\_" in texto  # guion bajo escapado
    n_filas_csv = len(csv.read_text(encoding="utf-8-sig").strip().splitlines()) - 1
    assert n_filas_csv == sum(len(e) for e in SUPUESTOS.values())
