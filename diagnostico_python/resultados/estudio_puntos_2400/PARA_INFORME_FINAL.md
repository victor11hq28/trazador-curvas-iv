# Información conservada para el informe final

Fecha de registro: 15 de noviembre de 2026. El usuario pidió conservar expresamente este estudio para utilizarlo en el informe final.

## Qué se estudió

- 2400 curvas ideales de Simulink, cuatro condiciones y 600 grupos ambientales.
- 14 cantidades de puntos: 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 128, 160, 200, 256. Total: 33600 comparaciones individuales.
- Referencia: señales brutas de MATLAB hasta el primer cruce I=0 interpolado; no se utiliza la curva de 256 puntos como original.
- Las muestras brutas tienen entre 1051 y 1404 puntos; después del corte, la referencia tiene entre 844 y 1305.
- Métrica: 100 × integral de |I_original - I_remuestreada| respecto de V, dividida por el área original. Se integra exactamente entre las poligonales, incluyendo los cruces de su diferencia.
- Se conserva también el cambio de área firmado para distinguir aumento y disminución; no sustituye al error absoluto.

## Cifras que pueden citarse

| N | Error de área medio (%) | P95 (%) | Máximo (%) |
|---:|---:|---:|---:|
| 10 | 1.288681 | 2.357428 | 2.949400 |
| 20 | 0.336494 | 0.914941 | 1.271135 |
| 30 | 0.146885 | 0.398620 | 0.496192 |
| 40 | 0.083589 | 0.227013 | 0.326373 |
| 50 | 0.052430 | 0.140827 | 0.223184 |
| 100 | 0.013378 | 0.037295 | 0.054592 |
| 256 | 0.002053 | 0.005764 | 0.009023 |

A 50 puntos, el mayor error corresponde a sombreado parcial, ID 438. Las 2400 curvas tienen error inferior a 0.224 %.
La ruta original → 256 → 50 produce un error medio de 0.054218 %, frente a 0.052430 % en la ruta directa original → 50.

| Condición, a 50 puntos | Error medio (%) | Error máximo (%) |
|---|---:|---:|
| aumento_Rs | 0.024360 | 0.042988 |
| disminucion_Rsh | 0.036804 | 0.051673 |
| saludable | 0.036995 | 0.051983 |
| sombreado_parcial | 0.111560 | 0.223184 |

## Límites que deben mantenerse en el informe

- Resultados propios de simulación, sin ruido; no son mediciones experimentales.
- El porcentaje es error geométrico del área I–V; no significa energía perdida ni pérdida de exactitud del clasificador.
- No afirmar reproducción exacta de Li et al.: el artículo usa vecino más cercano en un rango común tras corrección a STC; aquí se usa interpolación lineal en 0..Voc de cada curva, sin corrección a STC.
- Los percentiles y la desviación son descriptivos. Las cuatro curvas de cada grupo ambiental no son cuatro condiciones ambientales independientes.
- 50 puntos parecen conservar bien el área, pero todavía falta entrenar y evaluar una versión del clasificador con esas entradas. El SVM de curva completa y el firmware siguen usando 256 corrientes + Voc + G + T (259 entradas). No se cambiaron ni reentrenaron en este estudio.
- Las diferencias geométricas no demuestran por sí solas que se preserven las características de las fallas. La evaluación de una nueva versión debe respetar entrenamiento/validación; la prueba actual ya fue observada.

## Evidencia y reproducción

- Código: diagnostico_python/analizar_puntos.py.
- Cada curva: error_por_curva.csv, identificada por id, clase, grupo, partición y N.
- Resúmenes: resumen.csv, resumen_por_clase.csv y resumen_por_particion.csv.
- Cuatro gráficas PNG: tendencia, clases, distribución a 50 puntos y peor caso por clase.
- protocolo.json y verificacion.json registran método, conteos, versiones, pruebas e integridad de datos, modelos y firmware.
- El respaldo ZIP del estudio incluye código y resultados, no el dataset MAT original. Este permanece en simulacion_tensite/datos_2400 y sus huellas están en el protocolo.
