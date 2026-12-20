"""Descarga el costo marginal real horario del CEN para las barras cercanas a Bocamina II (insumo de T2.6).

Qué hace
--------
El Coordinador Eléctrico Nacional publica un ZIP por día ("Antecedentes Costo Marginal Real
Definitivo") en la sección Mercados → Costo Marginal Real. Cada ZIP (~13 MB) trae, entre otros,
PromediosBarras_AAAAMMDD_AAAAMMDD_R.csv con el costo marginal cada 15 minutos de TODAS las barras.
Este script baja cada día del año, lee solo las barras pedidas, promedia los 4 cuartos de hora de
cada hora y escribe un CSV pequeño (8760 filas por barra). Los ZIP no se guardan.

Patrón del enlace (verificado con el 1/12/2025):
    https://www.coordinador.cl/wp-content/uploads/AAAA/MM/Antecedentes_CMG_Real_def_AAMMDD.zip
donde AAAA/MM es el mes de PUBLICACIÓN (WordPress), que puede ser el mismo mes del dato o uno o
dos meses después. Por eso se prueban esas carpetas en orden.

Uso (en una máquina con acceso a coordinador.cl, Python 3.11+, sin dependencias extra):
    python scripts/descargar_cmg.py --anio 2025
Es reanudable: si se corta, al volver a correrlo salta los días ya escritos.
Salida: datos/crudos/cmg_real_2025.csv  (';', punto decimal, UTF-8)

Barras que se guardan (nombres exactos del CEN, verificados en el archivo del 1/12/2025):
- LAGUNILLAS____220: barra de 220 kV más cercana a la central (verificada con el modelo de red en
  DIgSILENT PowerFactory); es la que usa T2.6.
- BOCAMINA_II___220: barra propia de la unidad; el 1/12/2025 tuvo el mismo costo marginal que
  Lagunillas 220 hora a hora (mismo nodo de precio), se guarda como control.
- BOCAMINA______154: barra de 154 kV usada en la primera versión de T2.6, se guarda para comparar.
Con --barras se puede pedir otra lista.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import sys
import time
import urllib.error
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

# En Windows, Python trae su propio almacén de certificados y no completa la cadena del sitio del CEN
# (CERTIFICATE_VERIFY_FAILED). truststore hace que Python use los certificados del sistema operativo,
# igual que el navegador, sin desactivar la verificación. Instalar con: pip install truststore
try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    truststore = None

URL = "https://www.coordinador.cl/wp-content/uploads/{carpeta}/Antecedentes_CMG_Real_def_{aammdd}.zip"
BARRAS = ("LAGUNILLAS____220", "BOCAMINA_II___220", "BOCAMINA______154")
RAIZ = Path(__file__).resolve().parents[1]
ENCABEZADO = ["fecha", "hora", "barra", "cmg_usd_mwh", "cmg_clp_kwh"]


def carpetas(dia: dt.date, meses_despues: int = 3) -> list[str]:
    """Carpetas AAAA/MM donde puede estar el ZIP de ese día (mes del dato y los siguientes)."""
    out = []
    a, m = dia.year, dia.month
    for _ in range(meses_despues + 1):
        out.append(f"{a:04d}/{m:02d}")
        m += 1
        if m > 12:
            a, m = a + 1, 1
    return out


def _buscar(nombres: list[str], prefijo: str) -> str | None:
    return next((n for n in nombres if Path(n).name.lower().startswith(prefijo) and n.lower().endswith(".csv")), None)


def leer_promedios(zip_bytes: bytes, barras=BARRAS) -> dict[tuple[str, int], tuple[float, float]]:
    """{(barra, hora): (USD/MWh, CLP/kWh)} promediando los cuartos de hora del día.

    Usa PromediosBarras_*_R.csv; si el ZIP de ese día no lo trae (pasa en algunos días), usa
    CmgBarrasComparativo_*.csv, columna CMG_REAL_DEF (sin CLP: se deja NaN). Busca también dentro de
    carpetas del ZIP y sin distinguir mayúsculas.
    """
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        nombres = z.namelist()
        acum: dict[tuple[str, int], list[tuple[float, float]]] = defaultdict(list)
        n_prom = _buscar(nombres, "promediosbarras")
        n_comp = _buscar(nombres, "cmgbarrascomparativo")
        if n_prom is not None:
            texto = io.TextIOWrapper(z.open(n_prom), encoding="latin-1")
            for r in csv.DictReader(texto, delimiter=";"):
                if r["BARRA"] in barras:
                    acum[(r["BARRA"], int(r["HORA"]))].append((float(r["CMg[USD/MWh]"]), float(r["CMg[CLP/KWh]"])))
        elif n_comp is not None:
            texto = io.TextIOWrapper(z.open(n_comp), encoding="latin-1")
            for r in csv.DictReader(texto, delimiter=";"):
                if r["BARRA"] in barras:
                    acum[(r["BARRA"], int(r["HORA"]))].append((float(r["CMG_REAL_DEF[USD/MWh]"]), float("nan")))
        else:
            raise ValueError(f"El ZIP no trae PromediosBarras ni CmgBarrasComparativo: {nombres}")
    out = {}
    for k, v in acum.items():
        out[k] = (sum(x[0] for x in v) / len(v), sum(x[1] for x in v) / len(v))
    return out


UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120.0 Safari/537.36")


def bajar(dia: dt.date, reintentos: int = 3, detalle: bool = False) -> bytes | None:
    aammdd = dia.strftime("%y%m%d")
    for carpeta in carpetas(dia):
        url = URL.format(carpeta=carpeta, aammdd=aammdd)
        for intento in range(reintentos):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
                with urllib.request.urlopen(req, timeout=120) as resp:
                    datos = resp.read()
                if not datos.startswith(b"PK"):
                    if detalle:
                        print(f"    {url}: la respuesta no es un ZIP ({datos[:60]!r})", flush=True)
                    break
                return datos
            except urllib.error.HTTPError as e:
                if detalle:
                    print(f"    {url}: HTTP {e.code}", flush=True)
                if e.code == 404:
                    break               # no está en esta carpeta: probar la siguiente
                time.sleep(2 ** intento)
            except (urllib.error.URLError, TimeoutError) as e:
                if detalle:
                    print(f"    {url}: {e}", flush=True)
                time.sleep(2 ** intento)
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--anio", type=int, default=2025)
    ap.add_argument("--salida", type=Path, default=None)
    ap.add_argument("--desde", type=dt.date.fromisoformat, default=None, help="AAAA-MM-DD (por omisión 1 de enero)")
    ap.add_argument("--hasta", type=dt.date.fromisoformat, default=None, help="AAAA-MM-DD (por omisión 31 de diciembre)")
    ap.add_argument("--barras", nargs="+", default=list(BARRAS), help="nombres exactos de barra del CEN")
    ap.add_argument("--detalle", action="store_true", help="muestra cada URL probada y su error")
    args = ap.parse_args()
    desde = args.desde or dt.date(args.anio, 1, 1)
    hasta = args.hasta or dt.date(args.anio, 12, 31)
    salida = args.salida or RAIZ / "datos" / "crudos" / f"cmg_real_{args.anio}.csv"
    salida.parent.mkdir(parents=True, exist_ok=True)
    hechos = set()
    if salida.exists():
        with salida.open(encoding="utf-8") as f:
            hechos = {r["fecha"] for r in csv.DictReader(f, delimiter=";")}
    nuevo = not salida.exists()
    faltan = []
    with salida.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        if nuevo:
            w.writerow(ENCABEZADO)
        dia = desde
        while dia <= hasta:
            fecha = dia.isoformat()
            if fecha not in hechos:
                datos = bajar(dia, detalle=args.detalle)
                if datos is None:
                    faltan.append(fecha)
                    print(f"{fecha}: NO encontrado", flush=True)
                else:
                    try:
                        filas = leer_promedios(datos, barras=tuple(args.barras))
                    except (ValueError, KeyError, zipfile.BadZipFile) as e:
                        faltan.append(fecha)
                        print(f"{fecha}: ZIP sin datos útiles, se salta ({e})", flush=True)
                        dia += dt.timedelta(days=1)
                        continue
                    for (barra, hora), (usd, clp) in sorted(filas.items()):
                        w.writerow([fecha, hora, barra, f"{usd:.5f}", f"{clp:.5f}"])
                    f.flush()
                    print(f"{fecha}: {len(filas)} horas-barra", flush=True)
            dia += dt.timedelta(days=1)
    if faltan:
        print(f"Faltan {len(faltan)} días: {', '.join(faltan)}", file=sys.stderr)


if __name__ == "__main__":
    main()
