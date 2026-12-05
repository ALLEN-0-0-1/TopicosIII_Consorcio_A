"""Figuras del balance de diseño (T1.2). Se llaman desde scripts/generar_figuras.py.

Figura T1.2a: el heat rate frente al reparto de extracciones. Muestra que el reparto es un mando
débil: alrededor del reparto equitativo el heat rate tiene un mínimo plano.
Figura T1.2b: sensibilidad del heat rate a cada supuesto (tornado). Muestra qué parámetros dominan
la incertidumbre comparados con la banda de cierre de ±1 %.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ciclo.balance_diseno import (Configuracion, calibrar, heat_rate_objetivo, reparto_inclinado,  # noqa: E402
                                  resolver, SEGUNDOS_POR_HORA)
from propiedades.agua import PropiedadError  # noqa: E402
from salidas.figuras import guardar  # noqa: E402

COLOR_SERIE = "#257de0"
COLOR_TEXTO_2 = "#666666"
COLOR_BANDA = "#e8e8e8"

# Variaciones para el tornado: (atributo, delta, etiqueta). Los deltas son la semiamplitud del rango
# de literatura declarado en supuestos.toml, para que cada barra represente "cuánto puede moverse".
VARIACIONES = (
    ("eta_caldera", 0.02, "η caldera ±2 pt"),
    ("eta_BP", 0.02, "η_s BP ±2 pt"),
    ("eta_gen", 0.005, "η generador ±0,5 pt"),
    ("eta_AP", 0.02, "η_s AP ±2 pt"),
    ("f_sellos", 0.005, "fuga de sellos ±0,5 %"),
    ("eta_MP", 0.01, "η_s MP ±1 pt"),
    ("dp_rh_frac", 0.02, "Δp recalentador ±2 %"),
    ("TTD_BP", 1.0, "TTD BP ±1 K"),
    ("dp_ext_frac", 0.02, "Δp extracciones ±2 %"),
)


def _estilo(ax):
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)
    ax.grid(True, color="#dddddd", linewidth=0.6)
    ax.set_axisbelow(True)


def figura_reparto(ruta: Path, cfg: Configuracion | None = None) -> Path:
    cfg = cfg or Configuracion.desde_parametros()
    cfg = calibrar(cfg, "eta_BP")[0].cfg
    hr0 = heat_rate_objetivo() * SEGUNDOS_POR_HORA
    ts, hrs = [], []
    for i in range(41):
        t = -0.6 + 1.2 * i / 40
        try:
            hrs.append(resolver(cfg, reparto_inclinado(t)).heat_rate_kJ_kWh)
            ts.append(t)
        except PropiedadError:
            continue  # repartos que vuelven no monótonas las presiones: físicamente imposibles
    fig, ax = plt.subplots(figsize=(6.4, 3.8))
    _estilo(ax)
    ax.axhspan(0.99 * hr0, 1.01 * hr0, color=COLOR_BANDA, zorder=0)
    ax.axhline(hr0, color=COLOR_TEXTO_2, linewidth=1, linestyle="--")
    # El rótulo va DENTRO de la banda, abajo a la derecha, donde la curva no pasa (antes la curva lo tachaba).
    ax.text(0.98, 0.04, "banda de cierre ±1 % del garantizado", transform=ax.transAxes, ha="right",
            va="bottom", color=COLOR_TEXTO_2, fontsize=8)
    ax.plot(ts, hrs, color=COLOR_SERIE, linewidth=2)
    ax.axvline(0, color=COLOR_TEXTO_2, linewidth=0.8)
    ax.set_xlabel("Inclinación del reparto t  (0 = equitativo; > 0 carga los calentadores calientes)")
    ax.set_ylabel("Heat rate neto (kJ/kWh)")
    ax.set_title("Heat rate frente al reparto de extracciones", loc="left", fontsize=10)
    fig.tight_layout()
    guardar(fig, ruta, dpi=200)
    plt.close(fig)
    return ruta


def figura_tornado(ruta: Path, cfg: Configuracion | None = None) -> Path:
    cfg = cfg or Configuracion.desde_parametros()
    cfg = calibrar(cfg, "eta_BP")[0].cfg  # sensibilidad alrededor del punto de diseño calibrado
    base = resolver(cfg).heat_rate_kJ_kWh
    filas = []
    for attr, d, etiqueta in VARIACIONES:
        v = getattr(cfg, attr)
        bajo = resolver(cfg.con(**{attr: v - d})).heat_rate_kJ_kWh / base - 1
        alto = resolver(cfg.con(**{attr: v + d})).heat_rate_kJ_kWh / base - 1
        filas.append((etiqueta, 100 * bajo, 100 * alto))
    filas.sort(key=lambda f: abs(f[2] - f[1]))
    fig, ax = plt.subplots(figsize=(6.4, 3.8))
    _estilo(ax)
    ax.axvspan(-1, 1, color=COLOR_BANDA, zorder=0)
    for i, (etq, b, a) in enumerate(filas):
        ax.barh(i, abs(a - b), left=min(a, b), height=0.55, color=COLOR_SERIE)
    lim = 1.1 * max(1.0, *(max(abs(b), abs(a)) for _, b, a in filas))
    ax.set_xlim(-lim, lim)
    ax.set_yticks(range(len(filas)), [f[0] for f in filas], fontsize=8)
    ax.axvline(0, color=COLOR_TEXTO_2, linewidth=0.8)
    ax.set_xlabel("Cambio del heat rate neto (%)  ·  zona gris = banda de cierre ±1 %")
    ax.set_title(f"Sensibilidad del heat rate (base {base:.0f} kJ/kWh)", loc="left", fontsize=10)
    fig.tight_layout()
    guardar(fig, ruta, dpi=200)
    plt.close(fig)
    return ruta


def generar(directorio: Path) -> list[Path]:
    directorio.mkdir(parents=True, exist_ok=True)
    return [figura_reparto(directorio / "h1_T1_2a_reparto.png"),
            figura_tornado(directorio / "h1_T1_2b_tornado.png")]
