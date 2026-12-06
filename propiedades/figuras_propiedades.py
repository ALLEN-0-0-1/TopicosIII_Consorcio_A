"""Figura de validación de C5 (llamar generar() desde scripts/generar_figuras.py).

h1_T1_1_sal_solar.png: ρ, cp, μ y k de la sal solar según Zavoico (2001, el modelo adoptado) y las
fuentes de contraste Frantz et al. (2023), Bauer et al. (2013) y Janz (1988).

Cada curva se dibuja SOLO en el rango de temperatura para el que su fuente la define (decisión de
Alejandro, 06/12/2026): nada se extrapola. Por eso las curvas no empiezan ni terminan juntas. El
rango de uso del proyecto (290-565 °C, Tabla 2) va sombreado, y la banda 290-300 °C, donde el modelo
adoptado no está definido, va rayada para que se vea que es un vacío, no un error de la figura.

La desviación máxima que se escribe en la leyenda se calcula solo donde los dos modelos están
definidos y dentro del rango de uso (la misma regla que salidas/validacion.py).
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from parametros import dato  # noqa: E402
from propiedades import sal_solar as S  # noqa: E402
from propiedades import sal_solar_fuentes as SF  # noqa: E402
from salidas.figuras import guardar, leyenda  # noqa: E402

K0 = 273.15
ZAV = "Zavoico (2001), adoptada"
COLOR = {ZAV: "#257de0", "Frantz et al. (2023)": "#8e44ad", "Bauer et al. (2013)": "#f47230",
         "Janz (1988)": "#00b894"}
ESTILO = {"Frantz et al. (2023)": "--", "Bauer et al. (2013)": "-.", "Janz (1988)": ":"}
# (etiqueta del eje, función de Zavoico, factor para presentar en las unidades del eje)
PANELES = {
    "rho": ("Densidad [kg/m³]", S.densidad, 1.0),
    "cp": ("Calor específico [J/(kg·K)]", S.cp, 1.0),
    "mu": ("Viscosidad [mPa·s]", S.viscosidad, 1e3),
    "k": ("Conductividad térmica [W/(m·K)]", S.conductividad, 1.0),
}


def _malla(lo: float, hi: float, n: int = 200) -> np.ndarray:
    return np.linspace(lo, hi, n)


def _coma(x: float, fmt: str = ".1f") -> str:
    return f"{x:{fmt}}".replace(".", ",")


def generar(carpeta: Path) -> list[Path]:
    carpeta.mkdir(parents=True, exist_ok=True)
    uso_lo = dato("consorcio_a", "sal_solar", "T_min_uso_C") + K0
    uso_hi = dato("consorcio_a", "sal_solar", "T_max_uso_C") + K0
    z_lo, z_hi = S.rango()
    fuentes = SF.fuentes()

    fig, axs = plt.subplots(2, 2, figsize=(10.5, 7.4))
    for ax, (prop, (ylab, f_z, esc)) in zip(axs.flat, PANELES.items()):
        Tz = _malla(z_lo, z_hi)
        ax.plot(Tz - K0, [f_z(x) * esc for x in Tz], lw=2.2, color=COLOR[ZAV],
                label=ZAV + f" ({z_lo - K0:.0f}-{z_hi - K0:.0f} °C)")
        for nombre, props in fuentes.items():
            if prop not in props:
                continue
            c = props[prop]
            Tc = _malla(c.T_min, c.T_max)
            tramo = SF.interseccion(c, max(z_lo, uso_lo), min(z_hi, uso_hi))
            etiqueta = f"{nombre} ({c.T_min - K0:.0f}-{c.T_max - K0:.0f} °C)"
            if tramo:
                # El número es lo que cuenta: el eje Y se ajusta a los datos y puede exagerar o
                # esconder visualmente una diferencia.
                Tt = _malla(*tramo)
                d = max(abs(f_z(x) / c(x) - 1.0) for x in Tt) * 100
                etiqueta += ": desv. máx. " + _coma(d) + " %"
                if (nombre, prop) in SF.INCERTIDUMBRE_PCT:
                    etiqueta += " (fuente ±" + _coma(SF.INCERTIDUMBRE_PCT[(nombre, prop)], "g") + " %)"
            ax.plot(Tc - K0, [c(x) * esc for x in Tc], lw=1.8, color=COLOR[nombre], ls=ESTILO[nombre],
                    label=etiqueta)
        ax.axvspan(uso_lo - K0, uso_hi - K0, color="#f2f2f2", lw=0, zorder=0)
        ax.axvspan(uso_lo - K0, z_lo - K0, facecolor="none", edgecolor="#999999", hatch="////", lw=0,
                   zorder=0)
        ax.set_xlim(280, 610)
        ax.set_xlabel("Temperatura [°C]")
        ax.set_ylabel(ylab)
        ax.grid(color="#e3e3e3", lw=0.8)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        leyenda(ax, fontsize=7)
    fig.suptitle("Sal solar 60/40: cada correlación solo en el rango que define su fuente\n"
                 "(gris: rango de uso 290-565 °C; rayado: 290-300 °C, sin modelo adoptado; tanque frío fijado en 300 °C)", fontsize=10.5)
    # La diagramación (constrained, con espacio para las leyendas) la hace guardar().
    ruta = carpeta / "h1_T1_1_sal_solar.png"
    guardar(fig, ruta, dpi=200)
    plt.close(fig)
    return [ruta]
