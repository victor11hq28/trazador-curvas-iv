# Estudio de puntos y error de área: 2400 curvas

Referencia: señales brutas de Simulink, desde V=0 hasta el primer cruce I=0 interpolado. Se usa la poligonal lineal de esas muestras, no la versión de 256 puntos como referencia original.

## Métricas

E_area = 100 * integral(|I_original(V) - I_N(V)| dV) / integral(I_original(V) dV).

La integración es exacta para las dos poligonales: se incluyen todos sus nodos y los cambios de signo de la diferencia dentro de cada segmento. No se resta únicamente el área total de ambas curvas, porque eso permitiría cancelar errores de signo opuesto.

También se guarda el cambio firmado del área: 100 * (A_N - A_original) / A_original. Un signo negativo indica menor área total; uno positivo, mayor. El error geométrico es siempre no negativo. Estos porcentajes no son pérdidas de energía medidas ni cambios de exactitud del clasificador.

## Resumen del remuestreo directo

| N | Media (%) | Desviación (%) | P95 (%) | Máximo (%) | ID del máximo |
|---:|---:|---:|---:|---:|---:|
| 10 | 1.288681 | 0.589547 | 2.357428 | 2.949400 | 438 |
| 20 | 0.336494 | 0.237836 | 0.914941 | 1.271135 | 2126 |
| 30 | 0.146885 | 0.103204 | 0.398620 | 0.496192 | 438 |
| 40 | 0.083589 | 0.062925 | 0.227013 | 0.326373 | 1442 |
| 50 | 0.052430 | 0.038356 | 0.140827 | 0.223184 | 438 |
| 60 | 0.037002 | 0.028192 | 0.101838 | 0.147435 | 1442 |
| 70 | 0.027138 | 0.020630 | 0.074605 | 0.120509 | 438 |
| 80 | 0.020791 | 0.015880 | 0.058006 | 0.082810 | 1442 |
| 90 | 0.016445 | 0.012612 | 0.044910 | 0.071789 | 2126 |
| 100 | 0.013378 | 0.010333 | 0.037295 | 0.054592 | 438 |
| 128 | 0.008163 | 0.006395 | 0.022668 | 0.035386 | 2126 |
| 160 | 0.005211 | 0.004056 | 0.014549 | 0.022793 | 2126 |
| 200 | 0.003334 | 0.002594 | 0.009222 | 0.013708 | 2126 |
| 256 | 0.002053 | 0.001630 | 0.005764 | 0.009023 | 2126 |

## Detalle a 50 puntos

| Clase | Curvas | Media (%) | P95 (%) | Máximo (%) | ID peor |
|---|---:|---:|---:|---:|---:|
| aumento_Rs | 600 | 0.024360 | 0.035504 | 0.042988 | 47 |
| disminucion_Rsh | 600 | 0.036804 | 0.046036 | 0.051673 | 552 |
| saludable | 600 | 0.036995 | 0.046398 | 0.051983 | 481 |
| sombreado_parcial | 600 | 0.111560 | 0.170838 | 0.223184 | 438 |

## Archivos y alcance

- `error_por_curva.csv`: cada curva y cada N; áreas original y remuestreada, error absoluto, cambio firmado y camino por 256 puntos.
- `resumen.csv`: distribución global y cantidades bajo umbrales descriptivos.
- `resumen_por_clase.csv`: resultados separados por las cuatro clases.
- `resumen_por_particion.csv`: entrenamiento, validación y prueba separados.
- `protocolo.json`: método, versiones, conteos y huellas de integridad.

Se comparan dos caminos con la misma referencia bruta: original -> N y original -> 256 -> N. Los resultados de la segunda ruta permiten cuantificar la interpolación auxiliar usada actualmente por RP/GADF. No se suman porcentajes de ambas etapas.

Las muestras originales fuera de 0..Voc, incluidas las corrientes negativas posteriores al cruce, no forman parte del área fotovoltaica analizada. El original es una simulación discretizada, no una curva física exacta. No se añade ruido ni se generan nuevos escenarios.

El artículo base de Li et al. (2021), sección 4.1, ecuación 4 y figura 5, usa error de área para elegir N. Su remuestreo usa vecino más cercano en un rango de tensión común tras corrección a STC. Aquí se usa interpolación lineal entre 0 y el Voc de cada curva, sin corrección a STC. Los porcentajes no son una reproducción numérica directamente comparable con los del artículo.

Se describen las 2400 curvas, con cuatro condiciones por grupo ambiental. La desviación estándar y los percentiles son descriptivos, no intervalos de confianza poblacional. Una curva particular puede mostrar variaciones no monótonas al cambiar la posición de los nodos.

Este estudio no cambia el SVM ni su firmware. Reducir el error geométrico no garantiza conservar las características que separan las fallas. Una versión del clasificador con 50 puntos debe entrenarse y evaluarse como una versión nueva; esta prueba ya fue observada.

Reproducción en otra carpeta, desde la raíz del proyecto:

    python -B diagnostico_python/analizar_puntos.py --salida diagnostico_python/resultados/reproduccion_estudio_puntos

El inventario original corresponde al estudio de noviembre. El actual refleja las rutas relativas y la versión incluida de `analizar_puntos.py`.
