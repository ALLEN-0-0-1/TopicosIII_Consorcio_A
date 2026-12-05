# Tópicos III — Repotenciamiento de una unidad a carbón como batería de Carnot (Consorcio A)

Modelo termodinámico, de integración energética y exergoeconómico de la conversión de una unidad
subcrítica de 350 MW en almacenamiento electrotérmico con sal solar, reutilizando la isla de turbina.

## Instalación y ejecución

**Usa Python 3.12.** El CI corre con 3.12. En Windows, CoolProp 8.x (que trae todos los fluidos de
C6, p. ej. R1336mzz(Z)) solo tiene instalador listo hasta Python 3.12. Con 3.13 o 3.14, pip tiene que
compilarlo desde el código fuente, lo que solo funciona si hay un compilador de C++ (Visual Studio
Build Tools); si no lo hay, la instalación falla, y si ya había un CoolProp 7.x se queda con ese y una
prueba de C6 se omite. Revisa tu versión con `python -c "import CoolProp; print(CoolProp.__version__)"`. Para ver qué versiones tienes: `py -0` (Windows). Si falta 3.12:
`pymanager install 3.12` o el instalador de python.org (3.12.10, "Windows installer (64-bit)").

Todos los comandos se escriben en una terminal abierta en la carpeta raíz del repositorio (la que
tiene este README). El entorno virtual (`.venv`) es una carpeta con su propio Python y sus propias
librerías, solo para este proyecto: así las versiones no chocan con otros proyectos y todos usan lo
mismo que el CI. Se crea una vez; después, en cada terminal nueva, solo se activa (aparece `(.venv)`
al inicio de la línea). No aísla tus archivos: si se daña, se borra y se crea de nuevo sin perder nada.

### Windows (PowerShell, la terminal por defecto de VS Code)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python --version                   # debe decir 3.12.x
```

Si PowerShell dice que "la ejecución de scripts está deshabilitada", corre una sola vez
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` y repite el `activate`. Para borrar un
entorno mal creado: `Remove-Item -Recurse -Force .venv`.

### Mac o Linux

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Correr pruebas y figuras (cualquier sistema, con `(.venv)` activo)

```bash
python -m pytest -q                         # todas las pruebas deben pasar
python scripts/generar_figuras.py --hito 1  # figuras en figuras/ (PDF + PNG), tablas en datos/procesados/
python scripts/generar_figuras.py           # todos los hitos
```

## Hito 1: qué hay y dónde

| Tarea | Módulo | Pruebas | Salidas (`generar_figuras.py`) |
|---|---|---|---|
| T1.1a-c agua, vapor y agua de mar | `propiedades/agua.py`, `agua_mar.py` | `test_agua.py`, `test_validacion_propiedades.py` | — |
| T1.1c aire húmedo (C2) | `propiedades/aire_humedo.py` | `test_aire_humedo.py` | — |
| T1.1d sal solar (C5) | `propiedades/sal_solar.py` | `test_sal_solar.py` | `h1_T1_1_sal_solar.png` |
| T1.1e fluido de la bomba de calor (C6) | `propiedades/fluido_bc.py`, `scripts/c6_comparacion_fluidos.py` | `test_fluido_bc.py` | `C6_comparacion_fluidos.csv` |
| T1.1f exergía (C7) | `propiedades/exergia.py` | `test_exergia.py` | — |
| T1.2 balance de diseño | `ciclo/balance_diseno.py` | `test_balance_diseno.py` | `h1_T1_2*.png` |
| T1.3 condensador | `ciclo/condensador.py`, `scripts/t13_consistencia_condensador.py` | `test_condensador.py` | salida de texto |
| T1.4 turbina fuera de diseño | `ciclo/turbina.py`, `ciclo/fuera_diseno.py` | `test_turbina_fuera_diseno.py` | `h1_T1_4*.png` |
| T1.5 condensador acoplado al mar | `ciclo/condensador_planta.py` | `test_condensador_planta.py`, `test_supuestos_condensador.py` | `h1_T1_5*.png` |
| T1.6 curvas de carga 40-105 % | `ciclo/curvas_carga.py` | `test_curvas_carga.py` | `h1_T1_6*.png`, `T1_6_curva_carga.csv` |

Decisiones del grupo registradas en `parametros/supuestos.toml`: hipótesis A del condensador (3/12/2026),
cierre A del balance (η caldera desde Spliethoff, 5/12/2026), BP de un cuerpo doble flujo con álabe de
1,0 m (5/12/2026), consumos propios 50 % fijos + 50 % proporcionales (5/12/2026). El fluido de la bomba
de calor NO se elige en el Hito 1: C6 presenta alternativas (decisión del grupo 5/12/2026).

`generar_figuras.py --hito 1` tarda ~1,5 min (T1.5 y T1.6 resuelven ~300 balances acoplados).

## Estructura

| Carpeta | Contenido | Tareas |
|---|---|---|
| `propiedades/` | Propiedades: agua y vapor, agua de mar, aire húmedo, sal solar, fluido de la bomba de calor, exergía | T1.1a–f |
| `ciclo/` | Balance térmico de diseño, calentadores, turbina fuera de diseño, condensador | T1.2–T1.6, T2.1 |
| `almacenamiento/` | Bomba de calor, resistencias, tanques de sal, generador de vapor de descarga | T2.0, T2.2 |
| `integracion/` | Pinch: tabla de problema, curvas compuestas, red de intercambiadores, pinch exergético | T3.0–T3.7 |
| `economia/` | CAPEX, SPECO, despacho y costos nivelados | T4.1–T4.3, T4.5 |
| `ambiente/` | Huella de carbono, descarga al mar | T4.4 |
| `parametros/` | Datos del enunciado (`unidad.toml`, `consorcio_a.toml`) y supuestos declarados (`supuestos.toml`) | Todas |
| `datos/crudos/` | Datos externos sin modificar (p. ej. serie del CEN), con su fuente y fecha de descarga | T4.3a |
| `datos/procesados/` | Datos limpios generados por script (no se suben) | — |
| `salidas/` | Formato de las tablas CSV para personas (`;`, coma decimal, unidades en el encabezado) | Todas |
| `scripts/` | `generar_figuras.py`: único punto de entrada para figuras y tablas | Todas |
| `figuras/` | Salida de `generar_figuras.py` (no se sube) | — |
| `informes/` | Fuentes LaTeX de los informes de hito y final | T1.7, T2.7, T3.8, T4.7 |
| `tests/` | Pruebas automáticas y validación contra fuentes externas | T1.1g |

## Convenciones

1. **SI estricto en el código**: Pa, K, J/kg. Las conversiones solo al presentar resultados.
2. **Ningún número mágico**: los datos del enunciado se leen desde `parametros/`. Un supuesto nuevo
   se declara en `supuestos.toml` con su fuente y la tarea que lo fijó; sin eso, el código falla.
3. **Errores explícitos**: ninguna función devuelve NaN. Fuera de rango se lanza una excepción con contexto.
4. **Toda figura del informe sale de `scripts/generar_figuras.py`**: ejes rotulados, unidades y nombre
   con prefijo de hito (`h1_`, `h2_`, ...).
5. **Cada función nueva lleva al menos un test.**

## Flujo de trabajo con Git

- `main` siempre funciona: las pruebas pasan y las figuras se regeneran.
- Cada tarea se trabaja en una rama con su ID: `T1.2-balance-diseno`, `T1.1c-agua-mar`.
- Los cambios entran a `main` por *pull request*, revisado por otro integrante.
- El revisor ejecuta las pruebas y verifica que entiende el cambio (Sección 7.5: lo que nadie puede
  defender se invalida).
- Mensajes de commit con el ID de la tarea: `T1.3: verificación de consistencia del condensador`.
- GitHub Actions ejecuta las pruebas y `generar_figuras.py` en cada push (`.github/workflows/tests.yml`).

## Integrantes y roles

| Código | Rol | Integrante |
|---|---|---|
| P1 | Ciclo de vapor y turbina; herramienta interactiva | |
| P2 | Sal, almacenamiento y generador de vapor; exergía | |
| P3 | Condensador y agua de mar; validación; pinch | |
| P4 | Bomba de calor, mercado y despacho; sensibilidad | |
