"""Pruebas de la memoria de cálculo (salidas/documento.py y salidas/memoria_hito1.py).

Qué se verifica y por qué:
- El formato de números (coma decimal, punto de miles) y el rechazo de NaN: la memoria es para
  personas y nunca debe mostrar un número indefinido.
- Que el documento se escriba en Markdown y HTML con las mismas secciones.
- Una corrida completa (tarda ~25 s): todas las secciones del cálculo aparecen en orden, ninguna
  verificación queda en "REVISAR" y el heat rate de diseño que se muestra es el garantizado.
"""
from __future__ import annotations

import re

import pytest

from salidas.documento import Documento, num, sci


def test_formato_numeros():
    assert num(14105.7, 1) == "14.105,7"
    assert num(0.8292, 4) == "0,8292"
    assert num(-3.5, 1) == "-3,5"
    assert num(9600, 0) == "9.600"
    assert sci(4.6e-10) == "4,6·10⁻¹⁰"
    with pytest.raises(ValueError):
        num(float("nan"))


def test_documento_md_y_html(tmp_path):
    d = Documento("Prueba")
    d.indice()
    d.h(2, "Sección uno")
    d.p("Texto con **negrita** y `código`.")
    d.eq("a = b + c")
    d.tabla(["x", "y"], [["1", "2"]], nota="nota")
    d.caja("conclusion", "Conclusión", "Listo")
    d.h(2, "Sección uno")  # ancla repetida: debe quedar única
    md, html = (p.read_text(encoding="utf-8") for p in d.escribir(tmp_path, "doc"))
    assert "## Sección uno" in md and "| x | y |" in md
    assert "<strong>negrita</strong>" in html and "<code>código</code>" in html
    assert 'id="seccion-uno"' in html and 'id="seccion-uno-2"' in html
    with pytest.raises(ValueError):
        d.tabla(["a", "b"], [["solo una"]])


@pytest.fixture(scope="module")
def memoria(tmp_path_factory):
    from salidas import memoria_hito1
    carpeta = tmp_path_factory.mktemp("memoria")
    rutas = memoria_hito1.generar(carpeta)
    return {r.suffix: r.read_text(encoding="utf-8") for r in rutas}


def test_memoria_secciones_en_orden(memoria):
    md = memoria[".md"]
    titulos = ["## 0. Mapa del cálculo", "## 2. Propiedades", "## 3. T1.2", "## 4. T1.3", "## 5. T1.4",
               "## 6. T1.5", "## 7. T1.6", "## 8. Inconsistencias", "## 9. Resumen", "## Anexo A"]
    pos = [md.find(t) for t in titulos]
    assert all(p >= 0 for p in pos), [t for t, p in zip(titulos, pos) if p < 0]
    assert pos == sorted(pos)


def test_memoria_sin_revisar_ni_nan(memoria):
    md = memoria[".md"]
    assert re.search(r"\| REVISAR \|", md) is None
    assert re.search(r"\bnan\b", md, re.IGNORECASE) is None  # ninguna celda con NaN (NaNO3 no cuenta)
    assert "0 marcadas REVISAR" in md


def test_memoria_cierre_de_diseno(memoria):
    md = memoria[".md"]
    # El cierre adoptado (mando η_BP) debe aparecer y reproducir el heat rate garantizado.
    assert "| η_BP calibrado | 0,829" in md
    assert "| HR neto al 100 % | 9.600,0 kJ/kWh |" in md
    # Cada paso trae su conclusión y la función del código que lo calcula.
    assert md.count("**Conclusión.**") == md.count("**Dónde está en el código.**")
    assert "<!DOCTYPE html>" in memoria[".html"]
