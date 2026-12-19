"""Figuras y tabla de la operación anual (T2.6): precios, despacho y restricciones hora a hora."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ciclo import exergia_planta as EP  # noqa: E402
from ciclo import operacion_anual as OA  # noqa: E402
from parametros import dato, supuesto, supuesto_texto  # noqa: E402
from salidas.figuras import ANCHO_INFORME_IN, estilo_informe, guardar, leyenda  # noqa: E402
from salidas.tablas import Columna, escribir_ambas  # noqa: E402

K0 = 273.15
RAIZ = Path(__file__).resolve().parents[1]
GRIS_TXT, GRIS_GRID = "#555555", "#e3e3e3"
C_CARGA, C_DESC, C_PRECIO, C_SOC = "#3b6fb6", "#c8414b", "#555555", "#2a9d8f"
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def nombre_barra() -> str:
    """Nombre legible de la barra de precios del supuesto (p. ej. LAGUNILLAS____220 -> Lagunillas 220 kV)."""
    b = supuesto_texto("operacion_anual", "barra_precios")
    nombre, kv = b.rstrip("0123456789").strip("_"), b[len(b.rstrip("0123456789")):]
    return f"{nombre.replace('_', ' ').title()} {int(kv)} kV"


def ruta_precios() -> Path:
    return RAIZ / "datos" / "crudos" / "cmg_real_2025.csv"


def _estilo(ax, eje="y"):
    ax.grid(color=GRIS_GRID, lw=0.8, axis=eje)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=GRIS_TXT)


def _ticks_meses(ax, eje="x", por_hora=False):
    ini = [(dt.date(2025, m, 1) - dt.date(2025, 1, 1)).days for m in range(1, 13)]
    pos = [d * 24 for d in ini] if por_hora else ini
    (ax.set_xticks if eje == "x" else ax.set_yticks)(pos)
    (ax.set_xticklabels if eje == "x" else ax.set_yticklabels)(MESES)


def figura_mapas(op: OA.Operacion, carpeta: Path) -> Path:
    """Precio y operación como mapas día × hora."""
    p = op.precio.reshape(365, 24).T
    neta = (op.descarga * op.P_desc - op.carga).reshape(365, 24).T
    fig, axs = plt.subplots(2, 1, figsize=(ANCHO_INFORME_IN, 5.6), sharex=True)
    # pcolormesh y no imshow: imshow incrusta el mapa como imagen de píxeles dentro del PDF; pcolormesh
    # lo dibuja como 8760 celdas vectoriales, nítidas a cualquier zoom (la figura queda 100 % vectorial).
    xd, yh = np.arange(366) - 0.5, np.arange(25) - 0.5
    im0 = axs[0].pcolormesh(xd, yh, p, cmap="magma", vmin=0, vmax=np.percentile(p, 99), lw=0,
                            antialiased=False)
    cb = fig.colorbar(im0, ax=axs[0], label="Costo marginal [USD/MWh]")
    cb.solids.set_rasterized(False)   # matplotlib rasteriza la barra de colores por omisión
    axs[0].set_title(f"Costo marginal real, barra {nombre_barra()} (2025)")
    lim = max(op.P_desc.max(), dato("consorcio_a", "almacenamiento", "potencia_carga_max_MW"))
    im1 = axs[1].pcolormesh(xd, yh, neta, cmap="RdBu_r", vmin=-lim, vmax=lim, lw=0, antialiased=False)
    cb = fig.colorbar(im1, ax=axs[1], label="Potencia con la red [MW]\n(− carga, + descarga)")
    cb.solids.set_rasterized(False)   # matplotlib rasteriza la barra de colores por omisión
    axs[1].set_title("Despacho óptimo de la batería")
    for ax in axs:
        ax.set_ylabel("Hora del día")
        ax.set_yticks([0, 6, 12, 18, 23])
    _ticks_meses(axs[1])
    return guardar(fig, carpeta / "h2_T2_6a_mapas_precio_operacion.png")


def figura_semana(op: OA.Operacion, carpeta: Path, dia0: int | None = None) -> Path:
    """Una semana típica: precio, carga/descarga y estado de carga."""
    if dia0 is None:   # semana con más energía descargada
        e = (op.descarga * op.P_desc).reshape(365, 24).sum(axis=1)
        sem = np.convolve(e, np.ones(7), "valid")
        dia0 = int(sem.argmax())
    s = slice(24 * dia0, 24 * (dia0 + 7))
    h = np.arange(24 * 7)
    fig, axs = plt.subplots(2, 1, figsize=(ANCHO_INFORME_IN, 4.8), sharex=True)
    axs[0].step(h, op.precio[s], where="post", color=C_PRECIO, lw=1.3)
    axs[0].set_ylabel("Costo marginal\n[USD/MWh]")
    _estilo(axs[0])
    axs[1].bar(h, -op.carga[s], width=1.0, align="edge", color=C_CARGA, label="Carga (resistencias + BC)")
    axs[1].bar(h, op.descarga[s] * op.P_desc[s], width=1.0, align="edge", color=C_DESC, label="Descarga (turbina a 100 %)")
    axs[1].set_ylabel("MW con la red")
    _estilo(axs[1])
    ax2 = axs[1].twinx()
    ax2.plot(h, 100 * op.soc[s] / op.soc_max, color=C_SOC, lw=1.6, label="Estado de carga")
    ax2.set_ylabel("Estado de carga [%]", color=C_SOC)
    ax2.set_ylim(0, 105)
    ax2.spines["top"].set_visible(False)
    f0 = dt.date(2025, 1, 1) + dt.timedelta(days=dia0)
    axs[1].set_xticks(np.arange(0, 24 * 7 + 1, 24))
    axs[1].set_xticklabels([(f0 + dt.timedelta(days=i)).strftime("%d/%m") for i in range(8)])
    axs[1].set_xlim(0, 24 * 7)
    # leyenda única bajo el eje X con los artistas de ambos ejes
    for ln in ax2.get_lines():
        axs[1].plot([], [], color=ln.get_color(), lw=ln.get_linewidth(), label=ln.get_label())
    ax2.get_lines()[0].set_label("_")
    leyenda(axs[1], ncol=3)
    return guardar(fig, carpeta / "h2_T2_6b_semana.png")


def figura_restricciones(op: OA.Operacion, carpeta: Path) -> Path:
    """Margen de las restricciones a 100 % a lo largo del año y horas de descarga."""
    tb = op.tabla
    on = op.descarga > 1e-6
    h = np.arange(op.T_mar.size)
    dT = tb.en(op.T_mar, "dT_mar")
    V = 100 * tb.en(op.T_mar, "V_frac")
    fig, axs = plt.subplots(3, 1, figsize=(ANCHO_INFORME_IN, 6.4), sharex=True)
    axs[0].plot(h, op.T_mar - K0, color=C_PRECIO, lw=1.2, label="Temperatura del mar")
    axs[0].set_ylabel("T mar [°C]")
    axs[1].plot(h, dT, color=C_CARGA, lw=1.0, label="ΔT del mar a 100 % (si descargara)")
    axs[1].plot(h[on], dT[on], ".", ms=3, color=C_DESC, label="Horas de descarga")
    axs[1].axhline(dato("unidad", "restricciones", "dT_agua_mar_max_K"), color="k", lw=1.0, ls="--", label="Límite")
    axs[1].set_ylabel("ΔT mar [K]")
    axs[1].set_ylim(7.8, 8.05)
    axs[2].plot(h, V, color=C_CARGA, lw=1.0, label="V escape a 100 % (si descargara)")
    axs[2].plot(h[on], V[on], ".", ms=3, color=C_DESC, label="Horas de descarga")
    axs[2].axhline(100 * dato("unidad", "restricciones", "flujo_vol_escape_max_frac"), color="k", lw=1.0, ls="--",
                   label="Límite")
    axs[2].set_ylabel("V escape [% diseño]")
    for ax in axs:
        _estilo(ax)
    _ticks_meses(axs[2], por_hora=True)
    axs[2].set_xlim(0, h[-1])
    leyenda(axs[2], ncol=3)
    return guardar(fig, carpeta / "h2_T2_6c_restricciones.png")


COLUMNAS = [Columna("magnitud", "Magnitud"), Columna("valor", "Valor", 2), Columna("unidad", "Unidad")]


def filas(op: OA.Operacion, r: dict, avisos: list[str]) -> list[dict]:
    p = op.precio
    E_d = op.descarga * op.P_desc
    out = [
        ("Precio medio de la barra", p.mean(), "USD/MWh"),
        ("Horas con precio < 1 USD/MWh", float((p < 1).sum()), "h"),
        ("Energía cargada", op.E_cargada / 1e3, "GWh"),
        ("Energía descargada (neta)", op.E_descargada / 1e3, "GWh"),
        ("η_RT anual (incluye pérdidas de tanques en ciclos parciales)", 100 * op.eta_RT_anual, "%"),
        ("Ciclos equivalentes (8 h de diseño)", op.ciclos_equivalentes, "ciclos/año"),
        ("Horas cargando", float(op.horas_carga), "h"),
        ("Horas descargando (alguna fracción de la hora)", float(op.horas_descarga), "h"),
        ("Horas equivalentes a 100 %", op.horas_equivalentes, "h"),
        ("Precio medio de compra", (p * op.carga).sum() / op.carga.sum(), "USD/MWh"),
        ("Precio medio de venta", (p * E_d).sum() / E_d.sum(), "USD/MWh"),
        ("Margen de arbitraje (sin costos fijos)", op.ingreso_neto / 1e6, "MUSD/año"),
        ("Horas con alguna restricción de la turbina violada", float(sum(r["violadas"].values())), "h"),
        ("Margen mínimo ΔT del mar en descarga", r["margen_min"]["ΔT del mar (K)"], "K"),
        ("Margen mínimo V escape máx en descarga", 100 * r["margen_min"]["V escape máx"], "p.p."),
        ("Margen mínimo humedad en descarga", 100 * r["margen_min"]["humedad"], "p.p."),
        ("Admisión máxima que permitiría la turbina (peor hora)", 100 * r["m_max_min"], "%"),
    ]
    return [dict(magnitud=a, valor=b, unidad=c) for a, b, c in out]


def generar(carpeta: Path, carpeta_tablas: Path | None = None) -> list[Path]:
    carpeta.mkdir(parents=True, exist_ok=True)
    ref, cond = EP.base()
    precio, avisos = OA.leer_precios(ruta_precios())
    op = OA.despachar(ref, cond, precio)
    r = OA.restricciones(op)
    nota = (f"Costo marginal real definitivo 2025 de la barra {nombre_barra()} (CEN), promedio horario. "
            + " ".join(avisos) + " Descarga siempre a 100 % de admisión; carga hasta 150 MWe; despacho por programación "
            "lineal que maximiza el margen de arbitraje con el año cerrado (estado de carga final = inicial).")
    tablas = escribir_ambas(carpeta_tablas or carpeta.parent / "tablas", "h2_T2_6_operacion_anual",
                            filas(op, r, avisos), COLUMNAS, "Operación anual de la batería (T2.6)", nota)
    with estilo_informe():
        figs = [figura_mapas(op, carpeta), figura_semana(op, carpeta), figura_restricciones(op, carpeta)]
    return figs + tablas
