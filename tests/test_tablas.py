"""Pruebas del formato de tablas (salidas/tablas.py).

Se verifica lo que hace legible el archivo en Excel en español: separador ";", coma decimal,
BOM UTF-8, escala (fracción -> %) y que los valores faltantes queden vacíos y no como "nan".
"""
import pytest

from salidas.tablas import Columna, escribir_tabla, formatear


def test_formato_coma_decimal_y_escala():
    assert formatear(0.41803, Columna("x", "η [%]", 2, 100)) == "41,80"
    assert formatear(9599.99999, Columna("x", "HR", 0)) == "9600"
    assert formatear("deslizante", Columna("x", "Modo")) == "deslizante"
    assert formatear(None, Columna("x", "COP", 2)) == ""


def test_nan_falla():
    with pytest.raises(ValueError):
        formatear(float("nan"), Columna("x", "COP", 2))


def test_archivo_legible_en_excel(tmp_path):
    cols = [Columna("f", "Fluido"), Columna("t", "T [°C]", 1)]
    ruta = escribir_tabla(tmp_path / "t.csv", [{"f": "Water", "t": 205.04}, {"f": "R245fa"}], cols)
    crudo = ruta.read_bytes()
    assert crudo.startswith(b"\xef\xbb\xbf")  # BOM: Excel reconoce UTF-8 (° y acentos)
    lineas = crudo.decode("utf-8-sig").splitlines()
    assert lineas == ["Fluido;T [°C]", "Water;205,0", "R245fa;"]
