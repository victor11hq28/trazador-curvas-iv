# Robustez de los cuatro SVM sin PCA: lote de 2400 curvas

Se evalúan exclusivamente las 480 curvas de prueba (120 por clase). Se mantienen los cuatro modelos y escaladores originales, sin entrenamiento ni modificaciones después de ver los errores.

Se añade ruido antes del primer cruce I=0 y del remuestreo. Una realización se comparte entre las cuatro representaciones; las curvas inválidas cuentan como errores, sin reducir el denominador.

## Perturbaciones

| Nivel | Sigma I (mA) | Sigma ganancia V | Sigma G | Sigma T (C) |
|---|---:|---:|---:|---:|
| nominal | 0.00 | 0.00% | 0.0% | 0 |
| I_0p1pct | 5.81 | 0.00% | 0.0% | 0 |
| I_0p5pct | 29.05 | 0.00% | 0.0% | 0 |
| I_1pct | 58.10 | 0.00% | 0.0% | 0 |
| ambiente | 0.00 | 0.00% | 3.0% | 1 |
| combinado_bajo | 5.81 | 0.20% | 1.0% | 0.5 |
| combinado_medio | 29.05 | 0.50% | 3.0% | 1 |
| combinado_alto | 58.10 | 1.00% | 5.0% | 2 |

I: error normal independiente en cada muestra. V: una ganancia normal por curva. G: error relativo normal por curva. T: error normal por curva en grados Celsius. Las desviaciones estándar no son errores máximos ni tolerancias medidas del trazador.

Semilla base: 20261104. Nominal: una evaluación. Cada nivel con perturbación: 30 réplicas. Las semillas completas y las huellas de modelos, código y datos están en protocolo.json.

## Exactitud media en prueba

| Nivel | 8 parámetros | Curva completa | RP | GADF |
|---|---:|---:|---:|---:|
| nominal | 98.54% | 99.79% | 100.00% | 100.00% |
| I_0p1pct | 94.70% | 99.40% | 76.29% | 76.22% |
| I_0p5pct | 83.57% | 94.59% | 36.87% | 25.01% |
| I_1pct | 76.92% | 88.57% | 24.99% | 25.00% |
| ambiente | 93.89% | 98.29% | 100.00% | 100.00% |
| combinado_bajo | 94.38% | 99.10% | 76.38% | 75.98% |
| combinado_medio | 83.01% | 92.89% | 36.76% | 25.01% |
| combinado_alto | 76.51% | 86.74% | 25.01% | 25.00% |

resumen.csv contiene F1 macro, sensibilidad por clase, detección sano/anómalo, rechazos y falsas alarmas, con medias y percentiles 5/95. ruido_replicas.csv conserva cada repetición. predicciones_ruido.csv permite recalcular las métricas. ruido.json contiene las matrices de confusión acumuladas.

## Interpretación y límites

Los percentiles describen variación por ruido sobre las mismas curvas; no son intervalos de confianza sobre paneles reales. Las réplicas no aumentan el número de curvas independientes. La prueba ya fue observada en estudios anteriores.

Las amplitudes son supuestos exploratorios. Se perturban muestras adaptativas del solver, no una adquisición ADC caracterizada. No se modelan offsets, cuantización ni correlación temporal. G y T pueden salir del rango de entrenamiento por el error añadido.

Se clasifica una de cuatro condiciones; la detección saludable/anómalo se informa como complemento. Los rechazos cuentan como errores en ambas exactitudes. Una curva saludable rechazada se cuenta aparte de una falsa alarma que asigna explícitamente una falla.

La fase anterior de 400 simulaciones de parámetros queda fuera del flujo activo. Los resultados históricos y su código se conservan en resultados/robustez. No se utilizan para entrenar estos SVM.

Una versión reentrenada o filtrada a partir de estos errores necesitaría evaluación final independiente. La validación con curvas reales, sensores calibrados y sesiones separadas sigue pendiente.

Reproducción en una carpeta nueva:

    python -B robustez.py --salida resultados/reproduccion_robustez_2400
