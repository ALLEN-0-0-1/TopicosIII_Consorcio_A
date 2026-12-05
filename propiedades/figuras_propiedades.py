"""Figura de validación de C5 (llamar generar() desde scripts/generar_figuras.py).

h1_T1_1_sal_solar.png: ρ, cp, μ y k de la sal solar según Zavoico (2001, el modelo adoptado) y las
fuentes de contraste Bauer et al. (2013) y Janz (1988), en el rango de uso 290-565 °C.
(Frantz et al. 2023, del script del grupo, queda fuera hasta tener su cita completa.)
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from propiedades import sal_solar as S  # noqa: E402
from salidas.figuras import guardar  # noqa: E402

K0, R = 273.15, 8.314
C = {"Zavoico (2001), adoptada": "#257de0", "Bauer et al. (2013)": "#f47230", "Janz (1988)": "#00b894"}


def generar(carpeta: Path) -> list[Path]:
    carpeta.mkdir(parents=True, exist_ok=True)
    T = np.linspace(290.0, 565.0, 100) + K0
    t = T - K0
    z, b, j = C
    datos = [
        ("Densidad [kg/m³]", {z: [S.densidad(x) for x in T], b: 2106 - 0.66795 * t, j: 1000 * (2.2905 - 6.7242e-4 * T)}),
        ("Calor específico [J/(kg·K)]", {z: [S.cp(x) for x in T], b: 1540.4 + 0.030924 * t}),
        ("Viscosidad [mPa·s]", {z: [S.viscosidad(x) * 1e3 for x in T], j: 0.08720 * np.exp(16980.40 / (R * T))}),
        ("Conductividad térmica [W/(m·K)]", {z: [S.conductividad(x) for x in T], b: 0.3804 + 3.452e-4 * t}),
    ]
    # Incertidumbre declarada por cada fuente (Bauer et al. 2013). Janz no se informa aquí.
    incert = {("Densidad [kg/m³]", b): 1.5, ("Calor específico [J/(kg·K)]", b): 7.0,
              ("Conductividad térmica [W/(m·K)]", b): 1.5}
    fig, axs = plt.subplots(2, 2, figsize=(10.5, 7.2))
    for ax, (ylab, series) in zip(axs.flat, datos):
        y_z = np.asarray(series[z], dtype=float)
        for nombre, y in series.items():
            etiqueta = nombre
            if nombre != z:
                # La desviación máxima se escribe en la leyenda porque el eje Y se ajusta a los datos
                # y puede exagerar (o esconder) visualmente una diferencia: el número es lo que cuenta.
                d = float(np.max(np.abs(y_z / np.asarray(y, dtype=float) - 1.0))) * 100
                etiqueta += ": desv. máx. " + f"{d:.1f}".replace(".", ",") + " %"
                if (ylab, nombre) in incert:
                    etiqueta += " (incert. fuente ±" + f"{incert[(ylab, nombre)]:g}".replace(".", ",") + " %)"
            ax.plot(t, y, lw=2, color=C[nombre], ls="-" if nombre == z else "--", label=etiqueta)
        ax.axvspan(290, 300, color="#cccccc", alpha=0.5, lw=0)
        ax.set_xlabel("Temperatura [°C]")
        ax.set_ylabel(ylab)
        ax.grid(color="#e3e3e3", lw=0.8)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.legend(fontsize=8, frameon=False)
    axs[0, 0].text(291, axs[0, 0].get_ylim()[0] + 5, "extrapolado", fontsize=7.5, color="#555555", rotation=90)
    fig.suptitle("Sal solar 60/40: correlación adoptada y fuentes de contraste (rango de uso 290-565 °C)", fontsize=11)
    fig.tight_layout()
    ruta = carpeta / "h1_T1_1_sal_solar.png"
    guardar(fig, ruta, dpi=200)
    plt.close(fig)
    return [ruta]
