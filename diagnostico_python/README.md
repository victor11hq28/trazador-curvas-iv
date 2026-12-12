# Diagnóstico de curvas I-V

Esta carpeta contiene el estudio con simulaciones del módulo de referencia
Tensite EM200-PH de 200 W. Hay cuatro condiciones: saludable, sombreado parcial,
aumento de Rs y disminución de Rsh. La validación con el trazador físico está
pendiente.

El [visor Singfo](../app_trazador) usa un SVM de 50 puntos. La comparación histórica y las demostraciones de Arduino usan 40. Para comprobar el visor con 240 curvas simuladas, ejecuta `python diagnostico_python/verificar_entrega_singfo.py` desde la raíz con Node.js instalado. Los [resultados de referencia](../pruebas/resultados/auditoria_singfo) se conservan por separado.

## Estado y archivos

- `entrenar.py`: estudio de SVM, Random Forest y kNN sobre ocho parámetros,
  curva completa, RP y GADF. Los resultados y modelos ya están guardados;
  no hace falta entrenar para usarlos.
- `robustez.py`: pruebas de perturbaciones en las 480 curvas de prueba del
  lote de 2400, con los cuatro SVM congelados. No usa PCA ni reentrena.
- `diagnosticar.py`: lectura de curvas desde un CSV y clasificación con los
  mismos cuatro SVM. Comparte su reconstrucción con las pruebas de robustez.
- `analizar_puntos.py`: error de área de cada curva al remuestrear a distintas
  cantidades de puntos, usando como referencia las señales brutas de MATLAB.
  No entrena modelos ni cambia el firmware.
- `ejemplo_entrada.csv`: cuatro curvas **simuladas**, una por clase, tomadas
  del conjunto de prueba (identificadores 1, 2, 3 y 4). Sirve para comprobar
  el formato; no contiene mediciones del trazador.
- `entrenar_pca.py`: ensayo adicional de PCA al 95 % de varianza, conservado
  como antecedente. PCA queda fuera del procedimiento actual.
- `requirements.txt`: versiones de las bibliotecas utilizadas. No contiene
  las bibliotecas, sino la lista para instalarlas.

Los datos están en la carpeta hermana `simulacion_tensite/datos_2400`.
Contienen 1440 curvas de entrenamiento, 480 de validación y 480 de prueba.
Los cuatro casos de cada grupo ambiental permanecen en la misma partición.

## Preparación del lote Singfo SFM85W

El lote de `simulacion_singfo_sfm85w/datos_1200` contiene 720 curvas de
entrenamiento, 240 de validación y 240 de prueba. Python usa la irradiancia
`Gref` del escenario y conserva la partición de cada grupo ambiental.

La versión de 256 puntos usa el CSV de MATLAB. La de 50 puntos interpola
directamente el barrido bruto entre 0 V y Voc. Ambas ofrecen ocho descriptores,
la curva, RP y GADF. RP y GADF se construyen con 50 puntos auxiliares.

Desde la raíz del proyecto, este comando verifica la versión de 50 puntos
y guarda el resumen de entradas sin entrenar:

```powershell
python -B diagnostico_python/entrenar.py --datos simulacion_singfo_sfm85w/datos_1200 --puntos-curva 50 --solo-preparar --salida diagnostico_python/resultados/revision_singfo_50
```

El estudio geométrico de las 1.200 curvas se encuentra en
`resultados/estudio_puntos_singfo_1200`. La comparación entre clasificadores
debe decidir la resolución mediante validación antes de usar la prueba.

## Resultados del Singfo para el informe

El lote del SFM85W incluye 1.200 curvas simuladas, 300 por condición. La
partición por grupos ambientales contiene 720 curvas de entrenamiento, 240
de validación y 240 de prueba. Las dos subcadenas de 18 celdas y los
coeficientes térmicos de referencia son hipótesis documentadas del modelo.

- [Estudio de remuestreo](resultados/estudio_puntos_singfo_1200/README.md).
  El error de área medio fue 0,0952 % con 40 puntos y 0,0620 % con 50.
  Los errores máximos fueron 0,4414 % y 0,2836 %, respectivamente.
- [Comparación de 40 y 50 puntos](resultados/singfo_comparacion_40_50/resumen_validacion.csv).
  El SVM con curva directa acertó 240 de 240 curvas de validación en ambas
  resoluciones, por lo que se adoptaron 40 puntos para la curva directa.
  Random Forest conservó 300 árboles y seis configuraciones por entrada
  y resolución. Con curva directa acertó 201/240 a 40 y 204/240 a 50.
- [Red neuronal de 40 puntos](resultados/singfo_mlp_40/resultados.json).
  La MLP con una capa de 8 neuronas y 388 parámetros acertó 240/240 en
  validación con cada una de las tres inicializaciones de su configuración.
  El protocolo conserva los tiempos de ajuste y predicción en el PC.

La [prueba final](resultados/singfo_prueba_final_40/protocolo.json) empleó
las 240 curvas reservadas y las versiones guardadas del SVM y la MLP. Ambos
usaron la curva directa de 40 puntos, Voc, irradiancia y temperatura,
sin PCA ni reajuste. Las filas del
[CSV de predicciones](resultados/singfo_prueba_final_40/predicciones_prueba.csv)
se pueden rastrear hasta sus escenarios mediante el identificador.

| Modelo | Aciertos en prueba | Exactitud | F1 macro |
|---|---:|---:|---:|
| SVM | 238/240 | 99,17 % | 99,17 % |
| MLP | 239/240 | 99,58 % | 99,58 % |

Ambos acertaron los 60 casos de sombreado parcial. Confundieron con una
curva saludable el mismo caso de aumento de Rs (ID 583). El SVM confundió
además un caso de disminución de Rsh (ID 276). La diferencia global es una
curva de las 240.

La [evaluación de robustez](resultados/singfo_robustez_40/resumen.csv) aplicó
las mismas perturbaciones a ambos modelos en las 240 curvas de prueba.
Incluyó un caso nominal y 30 réplicas de cada uno de siete escenarios de ruido.
Cada barrido se perturbó antes de recortarlo a Voc y remuestrearlo a 40 puntos.
Los porcentajes son estimaciones obtenidas con ruido simulado.

| Escenario | Exactitud SVM | Exactitud MLP | Alarmas falsas SVM | Alarmas falsas MLP |
|---|---:|---:|---:|---:|
| Nominal | 99,17 % | 99,58 % | 0 % | 0 % |
| Combinado bajo | 98,93 % | 99,40 % | 0 % | 0,50 % |
| Combinado medio | 97,38 % | 94,44 % | 1,28 % | 16,67 % |
| Combinado alto | 93,01 % | 89,25 % | 10,28 % | 28,61 % |

En el escenario combinado medio, las desviaciones estándar fueron 26,65 mA
en corriente, 0,5 % en tensión, 3 % en irradiancia y 1 °C en temperatura.
Las alarmas falsas se calculan sobre las curvas saludables. El SVM es la
primera opción para el prototipo porque genera menos alarmas falsas bajo
ruido y conserva mayor exactitud en los dos escenarios combinados más
intensos. La MLP conserva mayor sensibilidad a la disminución de Rsh en
esos escenarios. El [protocolo](resultados/singfo_robustez_40/protocolo.json)
y la [figura](resultados/singfo_robustez_40/exactitud_ruido.png) acompañan el
registro de las 50.640 realizaciones emparejadas.

La [prueba por USB del SVM](../firmware/prueba_singfo_esp32/README.md)
verificó el modelo de 40 puntos en el ESP32. Las 240 entradas preparadas
y los cuatro barridos simulados reprodujeron los diagnósticos de Python.
La inferencia en la placa promedió 3,08 ms.

La [interfaz web local](../firmware/trazador_singfo_wifi/README.md) reutiliza
el mismo SVM y muestra la curva y el diagnóstico de cuatro barridos simulados
por la red Wi-Fi del propio ESP32.

La [variante Bluetooth](../firmware/trazador_singfo_ble/README.md) comunica
el mismo trazador con una página HTTPS en Chrome para Android. La prueba
desde la laptop verificó los cuatro casos, sus 40 puntos y la recuperación
del último barrido al volver a conectarse.

## Bibliotecas

Los modelos actuales se generaron con Python 3.11.9. Las versiones directas
se registran en `requirements.txt`; se corrigieron para coincidir con el
entorno que realmente produjo estos modelos, sin instalar ni cambiar el
entorno existente.

Desde esta carpeta, si se prepara otro entorno:

```powershell
python -m pip install -r requirements.txt
```

## Clasificar un archivo

El CSV debe contener:

| Columna | Significado |
|---|---|
| `id` | Identificador de la curva; se repite en todas sus muestras |
| `tension_V` | Tensión en voltios, ordenada en sentido creciente |
| `corriente_A` | Corriente en amperios |
| `Gref_Wm2` | Irradiancia de referencia en W/m², constante por curva |
| `Tmod_C` | Temperatura del módulo en °C, constante por curva |

Se admite una o varias curvas y una cantidad variable de muestras por curva.
Cada barrido debe empezar en V=0, tener Isc positiva y alcanzar I=0 o cruzarla.
Se interpola el primer cruce por cero y se reconstruyen 256 puntos. El código
no extrapola Isc, no suaviza señales ni corrige automáticamente offsets.
Los rechazos conservan su identificador y explican el motivo. Una curva
rechazada no impide procesar las demás.

```powershell
python -B diagnosticar.py --entrada ejemplo_entrada.csv --salida resultados/mi_diagnostico.csv
```

La salida contiene cuatro filas por curva: un diagnóstico por representación.
No se votan ni combinan las cuatro clases. No se informa una probabilidad
calibrada. Las condiciones ambientales fuera de 400–1000 W/m² o 15–55 °C
se marcan como advertencia; la predicción no constituye validación en ese rango.

La comprobación ya ejecutada está en `resultados/ejemplo_diagnostico.csv`.
Sus 16 predicciones coinciden con las guardadas en el estudio original.

## Evaluar perturbaciones

La ejecución actual escribe en `resultados/robustez_2400_svm`:

```powershell
python -B robustez.py
```

Una evaluación existente se protege contra sobrescritura. Para reproducirla
se debe elegir otra salida:

```powershell
python -B robustez.py --salida resultados/reproduccion_robustez_2400
```

El protocolo guarda los ocho niveles, las semillas y las huellas de datos,
código y modelos. El nivel nominal se evalúa una vez y los otros siete
utilizan 30 réplicas. Una misma realización de error se aplica a las cuatro
representaciones. Las curvas inválidas cuentan como errores.

La corriente recibe ruido normal independiente por muestra, referido a
5.81 A. La tensión recibe un error de ganancia común por curva. Irradiancia
y temperatura reciben errores por curva. Son supuestos exploratorios,
no tolerancias medidas del equipo. Los percentiles entre réplicas describen
variación por ruido, no intervalos de confianza sobre paneles reales.

La evaluación completa ya se ejecutó y se verificó desde sus 405120
predicciones guardadas: 844 evaluaciones sobre las mismas 480 curvas,
agrupadas en 120 condiciones ambientales. Los datos y modelos permanecieron
intactos. `verificacion.json` registra estas comprobaciones.

El hallazgo principal es la pérdida de exactitud de RP y GADF frente al ruido
de corriente. Con sigma I = 29.05 mA (0.5 % de 5.81 A), las medias son:
94.59 % con curva completa, 83.57 % con ocho parámetros, 36.87 % con RP y
25.01 % con GADF. El 100 % nominal de RP/GADF no se conserva ante esos errores.
Esto describe el protocolo simulado; no demuestra todavía el rendimiento
con el trazador. La tabla de los ocho niveles está en el informe de robustez.

## Resultados conservados

| Carpeta en `resultados` | Contenido |
|---|---|
| `dataset_2400` | Clasificadores con ocho parámetros y curva completa |
| `dataset_2400_rp_gadf` | Clasificadores con RP y GADF |
| `dataset_2400_svm_pca` | Ensayo PCA y mediciones de tiempo con y sin PCA |
| `robustez_2400_svm` | Robustez de los cuatro SVM actuales |
| `estudio_puntos_2400` | Error de área de las 2400 curvas para 14 cantidades de puntos |
| `robustez` | Análisis histórico del lote original y código archivado |

La fase histórica de 400 simulaciones de parámetros se retiró del código
activo. Sus archivos permanecen archivados y no forman parte del estudio
actual de ruido. El lote original de 1200 curvas también permanece separado.

El [informe integrado en PDF](../docs/informe/diagnostico_simulado_2400.pdf)
reúne el procedimiento ejecutado, las matrices nominales, las pruebas de ruido,
el antecedente PCA y los límites del estudio. Las fuentes de la sección de
diagnóstico de la metodología también se actualizaron; el contenido de los
demás responsables se conservó.

El estudio posterior de puntos se conserva en
[`resultados/estudio_puntos_2400`](resultados/estudio_puntos_2400/README.md),
separado de ese PDF. Contiene 33600 comparaciones y sus gráficas. A 50 puntos,
el error de área directo medio es 0.052430 % y el máximo 0.223184 %. Son
resultados geométricos sobre simulaciones ideales; falta evaluar una nueva
versión del clasificador si se cambia su cantidad de entradas.

## Interpretación y cierre de esta etapa

Los datos de entrenamiento son simulaciones ideales, sin aumento artificial
por ruido. Las pruebas de robustez no cambian modelos ni escaladores. El
conjunto de prueba ya se observó en ejecuciones anteriores: los nuevos
ensayos son evaluaciones adicionales sobre la misma partición, no una
prueba independiente nueva.

El rendimiento ideal y la resistencia al ruido deben presentarse por separado.
Una exactitud alta sin ruido no garantiza un diagnóstico fiable con mediciones.
Reentrenar, filtrar o elegir parámetros a partir de estos errores definiría una
nueva versión que necesitaría evaluación final independiente.

Para la integración física quedan pendientes el acuerdo con adquisición,
la caracterización y calibración de sensores, curvas con condiciones conocidas
y la separación de sesiones o módulos de adaptación y evaluación. El lector CSV
y su ejemplo dejan preparada la interfaz; no prueban aún el sistema físico.
