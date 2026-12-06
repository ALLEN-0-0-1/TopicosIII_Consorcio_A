"""Documento simple (títulos, párrafos, ecuaciones, tablas, cajas) con salida Markdown y HTML.

Por qué existe: la memoria de cálculo (salidas/memoria_hito1.py) debe escribirse UNA vez y leerse
en dos formatos: Markdown (se ve bien en GitHub y en VS Code) y HTML autocontenido (se abre con
doble clic en cualquier navegador y se puede imprimir a PDF). Para no depender de paquetes extra
(markdown, jinja, pandoc) el documento se arma como una lista de bloques y cada formato tiene su
propio "renderizador" de pocas líneas.

Formato de texto dentro de los bloques (mínimo, igual en ambos formatos):
    **negrita**   y   `código`
Las ecuaciones se escriben en texto plano con Unicode (η, Δ, ṁ, ², √): se leen igual en Markdown,
en HTML y al copiarlas al informe. No se usan comandos LaTeX.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from pathlib import Path


# ---------------------------------------------------------------------------
# Formato de números (español de Chile: coma decimal, punto de miles)
# ---------------------------------------------------------------------------
def num(x: float, dec: int = 2, miles: bool = True) -> str:
    """Número con coma decimal y punto de miles: 14105.7 -> '14.105,7'.

    Lanza ValueError con NaN: la memoria nunca debe mostrar un número indefinido.
    """
    x = float(x)
    if x != x:
        raise ValueError("NaN en la memoria de cálculo")
    s = f"{x:,.{dec}f}" if miles else f"{x:.{dec}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", "." if miles else "")


def sci(x: float, dec: int = 1) -> str:
    """Notación científica con coma decimal: 4.6e-10 -> '4,6·10⁻¹⁰'."""
    m, e = f"{float(x):.{dec}e}".split("e")
    sup = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
    return f"{m.replace('.', ',')}·10{str(int(e)).translate(sup)}"


# ---------------------------------------------------------------------------
# Bloques
# ---------------------------------------------------------------------------
@dataclass
class Bloque:
    tipo: str                      # h, p, eq, tabla, lista, caja, img, toc
    texto: str = ""
    nivel: int = 0
    ancla: str = ""
    filas: list = field(default_factory=list)
    cabeceras: list = field(default_factory=list)
    nota: str = ""
    estilo: str = ""               # tipo de caja: porque, conclusion, ojo, codigo


def _ancla(texto: str) -> str:
    t = texto.lower()
    for a, b in zip("áéíóúñü", "aeiounu"):
        t = t.replace(a, b)
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t[:60]


class Documento:
    """Lista ordenada de bloques. Se llena con los métodos y se escribe con md() o html()."""

    def __init__(self, titulo: str):
        self.titulo = titulo
        self.bloques: list[Bloque] = []
        self._anclas: set[str] = set()

    # --- construcción ---
    def h(self, nivel: int, texto: str) -> str:
        base = _ancla(texto) or "seccion"
        ancla, i = base, 2
        while ancla in self._anclas:
            ancla, i = f"{base}-{i}", i + 1
        self._anclas.add(ancla)
        self.bloques.append(Bloque("h", texto, nivel=nivel, ancla=ancla))
        return ancla

    def p(self, texto: str) -> None:
        self.bloques.append(Bloque("p", texto))

    def eq(self, *lineas: str) -> None:
        self.bloques.append(Bloque("eq", "\n".join(lineas)))

    def lista(self, items: list[str], ordenada: bool = False) -> None:
        self.bloques.append(Bloque("lista", filas=list(items), estilo="ol" if ordenada else "ul"))

    def tabla(self, cabeceras: list[str], filas: list[list], nota: str = "") -> None:
        filas = [[str(c) for c in f] for f in filas]
        for f in filas:
            if len(f) != len(cabeceras):
                raise ValueError(f"Fila con {len(f)} celdas y {len(cabeceras)} cabeceras: {f}")
        self.bloques.append(Bloque("tabla", cabeceras=list(cabeceras), filas=filas, nota=nota))

    def caja(self, estilo: str, titulo: str, texto: str) -> None:
        self.bloques.append(Bloque("caja", texto, estilo=estilo, ancla=titulo))

    def img(self, ruta: str, pie: str) -> None:
        self.bloques.append(Bloque("img", pie, ancla=ruta))

    def indice(self) -> None:
        self.bloques.append(Bloque("toc"))

    # --- salida ---
    def _titulos(self, nivel_max: int = 3) -> list[Bloque]:
        return [b for b in self.bloques if b.tipo == "h" and b.nivel <= nivel_max]

    def md(self) -> str:
        out = [f"# {self.titulo}", ""]
        for b in self.bloques:
            if b.tipo == "h":
                out += [f'<a id="{b.ancla}"></a>', "", "#" * b.nivel + " " + b.texto, ""]
            elif b.tipo == "p":
                out += [b.texto, ""]
            elif b.tipo == "eq":
                out += ["```text", b.texto, "```", ""]
            elif b.tipo == "lista":
                for i, it in enumerate(b.filas, 1):
                    out.append(f"{i}. {it}" if b.estilo == "ol" else f"- {it}")
                out.append("")
            elif b.tipo == "tabla":
                esc = lambda c: c.replace("|", "\\|").replace("\n", " ")  # noqa: E731
                out.append("| " + " | ".join(esc(c) for c in b.cabeceras) + " |")
                out.append("|" + "|".join("---" for _ in b.cabeceras) + "|")
                for f in b.filas:
                    out.append("| " + " | ".join(esc(c) for c in f) + " |")
                out.append("")
                if b.nota:
                    out += [f"*{b.nota}*", ""]
            elif b.tipo == "caja":
                lineas = b.texto.split("\n")
                out.append(f"> **{b.ancla}.** {lineas[0]}")
                out += [f"> {l}" for l in lineas[1:]]
                out.append("")
            elif b.tipo == "img":
                out += [f"![{b.texto}]({b.ancla})", "", f"*{b.texto}*", ""]
            elif b.tipo == "toc":
                out += ["**Contenido**", ""]
                for t in self._titulos():
                    out.append("  " * (t.nivel - 2) + f"- [{t.texto}](#{t.ancla})")
                out.append("")
        return "\n".join(out)

    def html(self) -> str:
        def inl(t: str) -> str:
            t = html.escape(t)
            t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
            t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
            return t

        cuerpo = [f"<h1>{html.escape(self.titulo)}</h1>"]
        for b in self.bloques:
            if b.tipo == "h":
                n = min(b.nivel, 6)
                cuerpo.append(f'<h{n} id="{b.ancla}">{inl(b.texto)}</h{n}>')
            elif b.tipo == "p":
                cuerpo.append(f"<p>{inl(b.texto)}</p>")
            elif b.tipo == "eq":
                cuerpo.append(f'<pre class="eq">{html.escape(b.texto)}</pre>')
            elif b.tipo == "lista":
                tag = b.estilo
                cuerpo.append(f"<{tag}>" + "".join(f"<li>{inl(i)}</li>" for i in b.filas) + f"</{tag}>")
            elif b.tipo == "tabla":
                cab = "".join(f"<th>{inl(c)}</th>" for c in b.cabeceras)
                filas = "".join("<tr>" + "".join(f"<td>{inl(c)}</td>" for c in f) + "</tr>" for f in b.filas)
                nota = f"<p class='nota'>{inl(b.nota)}</p>" if b.nota else ""
                cuerpo.append(f"<div class='tw'><table><thead><tr>{cab}</tr></thead><tbody>{filas}</tbody></table></div>{nota}")
            elif b.tipo == "caja":
                parr = "".join(f"<p>{inl(l)}</p>" for l in b.texto.split("\n"))
                cuerpo.append(f"<div class='caja {b.estilo}'><div class='ct'>{html.escape(b.ancla)}</div>{parr}</div>")
            elif b.tipo == "img":
                cuerpo.append(f"<figure><img src='{html.escape(b.ancla)}' alt=''>"
                              f"<figcaption>{inl(b.texto)}</figcaption></figure>")
            elif b.tipo == "toc":
                items = "".join(f"<li class='n{t.nivel}'><a href='#{t.ancla}'>{inl(t.texto)}</a></li>"
                                for t in self._titulos())
                cuerpo.append(f"<nav class='toc'><div class='ct'>Contenido</div><ul>{items}</ul></nav>")
        return _PLANTILLA.replace("{{titulo}}", html.escape(self.titulo)).replace("{{cuerpo}}", "\n".join(cuerpo))

    def escribir(self, carpeta: Path, nombre: str) -> list[Path]:
        carpeta = Path(carpeta)
        carpeta.mkdir(parents=True, exist_ok=True)
        rutas = [carpeta / f"{nombre}.md", carpeta / f"{nombre}.html"]
        rutas[0].write_text(self.md(), encoding="utf-8")
        rutas[1].write_text(self.html(), encoding="utf-8")
        return rutas


_PLANTILLA = """<!DOCTYPE html>
<html lang="es-CL"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{titulo}}</title>
<style>
:root{--t:#1d2433;--s:#5b6475;--b:#d9dee7;--f:#f6f8fb;--a:#1f5fa8}
body{font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--t);max-width:1050px;margin:0 auto;padding:24px 28px 80px}
h1{font-size:28px;margin:8px 0 4px}h2{font-size:22px;margin-top:44px;padding-top:12px;border-top:2px solid var(--b)}
h3{font-size:18px;margin-top:30px}h4{font-size:16px;margin-top:22px;color:var(--a)}
code{font:13px ui-monospace,Consolas,monospace;background:var(--f);padding:1px 4px;border-radius:3px}
pre.eq{font:14px/1.5 ui-monospace,Consolas,monospace;background:var(--f);border-left:3px solid var(--a);padding:10px 14px;overflow-x:auto;white-space:pre}
.tw{overflow-x:auto;margin:10px 0}table{border-collapse:collapse;font-size:13.5px}
th,td{border:1px solid var(--b);padding:4px 8px;text-align:left;vertical-align:top}th{background:var(--f)}
td{font-variant-numeric:tabular-nums}.nota{font-size:13px;color:var(--s);margin-top:-4px}
.caja{border:1px solid var(--b);border-left-width:4px;border-radius:4px;padding:6px 14px;margin:12px 0;background:#fff}
.caja .ct{font-weight:600;font-size:13px;text-transform:uppercase;letter-spacing:.03em;margin:4px 0}
.caja p{margin:6px 0}.porque{border-left-color:#1f5fa8}.conclusion{border-left-color:#2e7d4f;background:#f4faf6}
.ojo{border-left-color:#b26a00;background:#fffaf2}.codigo{border-left-color:#6b5ca5}
.toc{background:var(--f);border:1px solid var(--b);border-radius:4px;padding:8px 18px}
.toc ul{margin:4px 0;padding-left:18px}.toc li.n2{font-weight:600;margin-top:4px}.toc li.n3{margin-left:18px;font-size:14px}
figure{margin:14px 0}figure img{max-width:100%;border:1px solid var(--b)}figcaption{font-size:13px;color:var(--s)}
a{color:var(--a)}
@media print{body{max-width:none;padding:0}h2{break-before:page}.caja,pre,table{break-inside:avoid}}
</style></head><body>
{{cuerpo}}
</body></html>
"""
