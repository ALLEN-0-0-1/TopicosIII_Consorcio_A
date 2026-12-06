# Tópicos III — Repotenciamiento de una unidad a carbón como batería de Carnot (Consorcio A)

Modelo termodinámico, de integración energética y exergoeconómico de la conversión de una unidad
subcrítica de 350 MW en almacenamiento electrotérmico con sal solar, reutilizando la isla de turbina.

## Instalación y ejecución (paso a paso)

Esta guía es para **Windows con VS Code**, que es lo que usa el grupo. Cada comando está en su propio
recuadro: pasa el mouse sobre él, haz clic en el ícono de copiar (arriba a la derecha del recuadro),
pégalo en la terminal con clic derecho o `Ctrl + V` y presiona Enter. Ejecuta **uno a la vez** y
espera a que termine antes de pasar al siguiente.

Todos usamos **Python 3.12**, la misma versión del CI, para que el código corra igual en todos los
computadores. Con 3.13 o superior, CoolProp 8 no tiene instalador listo en Windows y la instalación
puede fallar.

### 1. Descargar el repositorio

1. En la página del repositorio en GitHub, haz clic en el botón verde **Code** y luego en
   **Download ZIP**.
2. Ve a tu carpeta de Descargas, haz clic derecho en `TopicosIII_Consorcio_A-main.zip` y elige
   **Extraer todo**. Mueve la carpeta extraída a donde quieras trabajar (por ejemplo, Documentos).
3. Abre VS Code, ve a **File → Open Folder** y elige la carpeta `TopicosIII_Consorcio_A-main`
   (la que tiene este README adentro, no una carpeta que la contenga).
4. Abre una terminal: **Terminal → New Terminal**. Aparece abajo, y la línea debe terminar en
   `TopicosIII_Consorcio_A-main>`.

> Si ya tienes Git instalado, en vez del .zip puedes clonar el repositorio; los pasos siguientes son iguales.

### 2. Instalar Python 3.12 (solo la primera vez)

Revisa qué versiones de Python tienes:

```powershell
py -0
```

Si en la lista aparece **`-V:3.12`**, salta al paso 3. Si no aparece (o el comando no existe),
instala Python 3.12 con:

```powershell
pymanager install 3.12
```

La primera vez, `pymanager` puede hacer algunas preguntas de configuración: responde `n` a todas
(en particular a "Install CPython now?", que instalaría la versión más nueva y no la 3.12). Si
`pymanager` no existe, descarga el instalador desde
<https://www.python.org/downloads/release/python-31210/> (al final de la página, **Windows installer
(64-bit)**), ábrelo, **no** marques "Add python.exe to PATH" y haz clic en **Install Now**.

Cierra la terminal (ícono de basurero), abre una nueva (**Terminal → New Terminal**) y comprueba de
nuevo con `py -0` que aparezca `-V:3.12`.

### 3. Permitir que PowerShell active entornos (solo la primera vez)

PowerShell bloquea los scripts por defecto, incluido el que activa el entorno virtual. Este comando
los permite solo para tu usuario (no necesita ser administrador). Si pregunta, responde `S` y Enter.

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### 4. Crear el entorno virtual e instalar las librerías (solo la primera vez)

El entorno virtual (`.venv`) es una carpeta con su propio Python y sus propias librerías, solo para
este proyecto: así las versiones no chocan con otros proyectos y todos usan lo mismo que el CI. No
aísla tus archivos: si se daña, se borra y se crea de nuevo sin perder nada.

Crea el entorno con Python 3.12:

```powershell
py -3.12 -m venv .venv
```

Actívalo:

```powershell
.venv\Scripts\activate
```

Ahora la línea de la terminal empieza con **`(.venv)`**. Instala las librerías (tarda un par de minutos):

```powershell
pip install -r requirements.txt
```

Comprueba la versión de Python (debe decir `Python 3.12.x`):

```powershell
python --version
```

Y la de CoolProp (debe decir `8.1.0` o superior):

```powershell
python -c "import CoolProp; print(CoolProp.__version__)"
```

### 5. Correr las pruebas

```powershell
python -m pytest -q
```

Debe terminar con **`passed`** en verde y sin `failed`. Una `F` en la línea de puntos es una prueba
que falló: pytest muestra cuál y por qué al final.

### 6. Generar las figuras y tablas

```powershell
python scripts/generar_figuras.py --hito 1
```

Tarda cerca de un minuto. Todo lo del informe queda en la carpeta `resultados/hito1/`:

- `resultados/hito1/figuras/`: cada figura en `.pdf` (para el informe) y `.png` (para mirar rápido).
- `resultados/hito1/tablas/`: cada tabla en `.csv` (se abre directo en Excel) y `.tex` (para el informe).
- `resultados/hito1/memoria/`: **memoria de cálculo** paso a paso (`.html`, se abre con doble clic; y `.md`).
  Recorre todo el cálculo en orden lógico (datos → propiedades → T1.2 → T1.3 → T1.4 → T1.5 → T1.6) y en
  cada paso muestra por qué se hace, los supuestos con su fuente, la fórmula, las entradas, el resultado,
  la verificación y la función del código. Para generarla sola: `python scripts/memoria_calculo.py` (~25 s).

La lista completa de figuras y tablas está más abajo, en "Resultados del Hito 1".

### Las próximas veces

Abre la carpeta en VS Code y una terminal nueva. Si la línea no empieza con `(.venv)`, actívalo:

```powershell
.venv\Scripts\activate
```

Y luego corre el paso 5 o el 6.

### Si algo falla

| Mensaje | Qué pasó | Solución |
|---|---|---|
| `la ejecución de scripts está deshabilitada` | Falta el paso 3 | Haz el paso 3 y repite el `activate` |
| `No module named 'CoolProp'` (u otra librería) | El entorno no está activo | Activa `.venv` (no aparece `(.venv)`) |
| `python --version` dice 3.13 o 3.14 | El entorno se creó con otro Python | Borra el entorno con `Remove-Item -Recurse -Force .venv` y repite el paso 4 |
| `No module named 'parametros'` | La terminal no está en la carpeta del repositorio | Abre la carpeta correcta (paso 1.3) |

### Mac o Linux

Mismos pasos, con estos comandos: `python3.12 -m venv .venv`, luego `source .venv/bin/activate`, luego
`pip install -r requirements.txt`. Los pasos 5 y 6 son iguales.

## Hito 1: qué hay y dónde

| Tarea | Módulo | Pruebas | Salidas (`generar_figuras.py`) |
|---|---|---|---|
| T1.1a-c agua, vapor y agua de mar | `propiedades/agua.py`, `agua_mar.py` | `test_agua.py`, `test_validacion_propiedades.py` | tabla de validación |
| T1.1c aire húmedo (C2) | `propiedades/aire_humedo.py` | `test_aire_humedo.py` | tabla de validación |
| T1.1d sal solar (C5) | `propiedades/sal_solar.py`, `propiedades/sal_solar_fuentes.py` | `test_sal_solar.py` | `h1_T1_1_sal_solar.png` |
| T1.1e fluido de la bomba de calor (C6) | `propiedades/fluido_bc.py`, `scripts/c6_comparacion_fluidos.py` | `test_fluido_bc.py` | `h1_C6_comparacion_fluidos` |
| T1.1f exergía (C7) | `propiedades/exergia.py` | `test_exergia.py` | `h1_T1_1_exergia_estados` |
| T1.2 balance de diseño | `ciclo/balance_diseno.py` | `test_balance_diseno.py` | `h1_T1_2*` (4 figuras, 2 tablas) |
| T1.3 condensador | `ciclo/condensador.py`, `scripts/t13_consistencia_condensador.py` | `test_condensador.py` | `h1_T1_3_hipotesis_condensador` |
| T1.4 turbina fuera de diseño | `ciclo/turbina.py`, `ciclo/fuera_diseno.py` | `test_turbina_fuera_diseno.py` | `h1_T1_4*` |
| T1.5 condensador acoplado al mar | `ciclo/condensador_planta.py` | `test_condensador_planta.py`, `test_supuestos_condensador.py` | `h1_T1_5*` |
| T1.6 curvas de carga 40-105 % | `ciclo/curvas_carga.py` | `test_curvas_carga.py` | `h1_T1_6*` (figura y tabla) |

Decisiones del grupo registradas en `parametros/supuestos.toml`: hipótesis A del condensador (3/12/2026),
cierre A del balance (η caldera desde Spliethoff, 5/12/2026), BP de un cuerpo doble flujo con álabe de
1,0 m (5/12/2026), consumos propios 50 % fijos + 50 % proporcionales (5/12/2026). El fluido de la bomba
de calor NO se elige en el Hito 1: C6 presenta alternativas (decisión del grupo 5/12/2026).

`generar_figuras.py --hito 1` tarda ~1 min (T1.5 y T1.6 resuelven ~300 balances acoplados).

## Resultados del Hito 1

Todo sale de `python scripts/generar_figuras.py --hito 1` a `resultados/hito1/`. En LaTeX, una figura se
incluye con `\includegraphics{resultados/hito1/figuras/<nombre>.pdf}` y una tabla con
`\input{resultados/hito1/tablas/<nombre>.tex}` (preámbulo: `booktabs` y `graphicx`; el registro de supuestos usa además `longtable` y `array`).

| Archivo | Qué muestra | Dónde va |
|---|---|---|
| `tablas/h1_T1_1_validacion_resumen` | Peor desviación por capacidad (C1-C7) y sus fuentes | Cuerpo |
| `tablas/h1_T1_1_validacion_completa` | Cada contraste: modelo, referencia, desviación, tolerancia, fuente | Anexo |
| `figuras/h1_T1_1_sal_solar` | Propiedades de la sal: Zavoico contra Frantz, Bauer y Janz, cada una en su rango | Cuerpo |
| `tablas/h1_C6_comparacion_fluidos` | Alternativas de fluido de la bomba de calor (el CSV trae también los descartados) | Cuerpo o anexo |
| `tablas/h1_T1_1_exergia_estados` | Exergía física de los estados principales del ciclo | Cuerpo |
| `tablas/h1_T1_2_punto_diseno` | Potencias, calores, heat rate, rendimientos, humedad de escape | Cuerpo |
| `tablas/h1_T1_2_extracciones` | Presión, caudal y calor de cada extracción y calentador | Cuerpo o anexo |
| `figuras/h1_T1_2_esquema_planta`, `h1_T1_2_diagrama_Ts` | Esquema de la planta y ciclo en T-s | Cuerpo |
| `figuras/h1_T1_2a_reparto`, `h1_T1_2b_tornado` | Reparto de entalpía y sensibilidad del balance | Anexo |
| `tablas/h1_T1_3_hipotesis_condensador` | Hipótesis A, B y C frente a las restricciones | Cuerpo |
| `figuras/h1_T1_4a_tragado`, `h1_T1_4b_perdida_escape` | Stodola y pérdida de escape del BP | Cuerpo |
| `figuras/h1_T1_5a_presion_condensacion`, `h1_T1_5b_restricciones` | p de condensación y restricciones vs carga y mar | Cuerpo |
| `figuras/h1_T1_6_heat_rate_potencia`, `tablas/h1_T1_6_curva_carga` | Heat rate y potencia 40-105 % (la tabla es insumo del Hito 2) | Cuerpo |
| `tablas/h1_anexo_supuestos` | Todos los supuestos de `parametros/supuestos.toml` con valor, unidad, tarea y fuente (el CSV marca los "por verificar") | Anexo C |

La columna "Dónde va" es una propuesta para respetar las 6 páginas: la decide el grupo.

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
| `datos/procesados/` | Datos limpios intermedios generados por script (no se suben) | — |
| `salidas/` | Formato de tablas (CSV para Excel y LaTeX) y figuras (PDF + PNG); tablas del Hito 1 y su validación | Todas |
| `scripts/` | `generar_figuras.py`: único punto de entrada para figuras y tablas | Todas |
| `resultados/hitoN/` | Salida de `generar_figuras.py`: `figuras/` (PDF + PNG) y `tablas/` (CSV + .tex). No se sube | — |
| `informes/` | Fuentes LaTeX de los informes de hito y final | T1.7, T2.7, T3.8, T4.7 |
| `tests/` | Pruebas automáticas y validación contra fuentes externas | T1.1g |

## Convenciones

1. **SI estricto en el código**: Pa, K, J/kg. Las conversiones solo al presentar resultados.
2. **Ningún número mágico**: los datos del enunciado se leen desde `parametros/`. Un supuesto nuevo
   se declara en `supuestos.toml` con su fuente y la tarea que lo fijó; sin eso, el código falla.
3. **Errores explícitos**: ninguna función devuelve NaN. Fuera de rango se lanza una excepción con contexto.
4. **Toda figura y tabla del informe sale de `scripts/generar_figuras.py`** (a `resultados/hitoN/`): ejes rotulados, unidades y nombre
   con prefijo de hito (`h1_`, `h2_`, ...).
   Las leyendas se ponen SIEMPRE con `salidas.figuras.leyenda(ax)` (nunca `ax.legend`): quedan centradas bajo el
   eje X, fuera del área de las curvas, en el mismo lugar en todas las figuras. Ningún rótulo puede tocar una curva.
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
