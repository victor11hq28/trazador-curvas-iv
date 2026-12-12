# Estudio de puntos y error de área en 1200 curvas

Conjunto simulado: simulacion_singfo_sfm85w\datos_1200

Referencia: señales brutas de Simulink, desde V=0 hasta el primer cruce I=0 interpolado. Se usa la poligonal lineal de esas muestras, no la versión de 256 puntos como referencia original.

## Métricas

E_area = 100 * integral(|I_original(V) - I_N(V)| dV) / integral(I_original(V) dV).

La integración es exacta para las dos poligonales: se incluyen todos sus nodos y los cambios de signo de la diferencia dentro de cada segmento. No se resta únicamente el área total de ambas curvas, porque eso permitiría cancelar errores de signo opuesto.

También se guarda el cambio firmado del área: 100 * (A_N - A_original) / A_original. Un signo negativo indica menor área total; uno positivo, mayor. El error geométrico es siempre no negativo. Estos porcentajes no son pérdidas de energía medidas ni cambios de exactitud del clasificador.

## Resumen del remuestreo directo

| N | Media (%) | Desviación (%) | P95 (%) | Máximo (%) | ID del máximo |
|---:|---:|---:|---:|---:|---:|
| 10 | 1.581019 | 1.166192 | 4.533259 | 5.259807 | 846 |
| 20 | 0.361800 | 0.271204 | 0.844069 | 1.705586 | 1170 |
| 30 | 0.166594 | 0.134982 | 0.504014 | 0.820832 | 1170 |
| 40 | 0.095212 | 0.081747 | 0.297051 | 0.441432 | 1170 |
| 50 | 0.062013 | 0.055318 | 0.189793 | 0.283644 | 66 |
| 60 | 0.043511 | 0.039737 | 0.141582 | 0.207271 | 898 |
| 70 | 0.031884 | 0.029264 | 0.100388 | 0.153618 | 898 |
| 80 | 0.024418 | 0.022393 | 0.079101 | 0.126285 | 638 |
| 90 | 0.019293 | 0.017638 | 0.059232 | 0.099013 | 638 |
| 100 | 0.015646 | 0.014379 | 0.050063 | 0.079365 | 74 |
| 128 | 0.009672 | 0.009007 | 0.030529 | 0.052966 | 1170 |
| 160 | 0.006207 | 0.005827 | 0.019773 | 0.032711 | 638 |
| 200 | 0.003918 | 0.003614 | 0.012093 | 0.020502 | 74 |
| 256 | 0.002447 | 0.002336 | 0.008038 | 0.013601 | 1170 |

## Detalle a 50 puntos

| Clase | Curvas | Media (%) | P95 (%) | Máximo (%) | ID peor |
|---|---:|---:|---:|---:|---:|
| aumento_Rs | 300 | 0.027010 | 0.038677 | 0.048069 | 139 |
| disminucion_Rsh | 300 | 0.036977 | 0.047854 | 0.054026 | 1172 |
| saludable | 300 | 0.039365 | 0.049961 | 0.054662 | 925 |
| sombreado_parcial | 300 | 0.144699 | 0.244670 | 0.283644 | 66 |

## Archivos y alcance

- `error_por_curva.csv`: cada curva y cada N; áreas original y remuestreada, error absoluto, cambio firmado y camino por 256 puntos.
- `resumen.csv`: distribución global y cantidades bajo umbrales descriptivos.
- `resumen_por_clase.csv`: resultados separados por las cuatro clases.
- `resumen_por_particion.csv`: entrenamiento, validación y prueba separados.
- `protocolo.json`: método, versiones, conteos y huellas de integridad.

Se comparan dos caminos con la misma referencia bruta: original -> N y original -> 256 -> N. Los resultados de la segunda ruta permiten cuantificar la interpolación auxiliar usada actualmente por RP/GADF. No se suman porcentajes de ambas etapas.

Las muestras originales fuera de 0..Voc, incluidas las corrientes negativas posteriores al cruce, no forman parte del área fotovoltaica analizada. El original es una simulación discretizada, no una curva física exacta. No se añade ruido ni se generan nuevos escenarios.

El artículo base de Li et al. (2021), sección 4.1, ecuación 4 y figura 5, usa error de área para elegir N. Su remuestreo usa vecino más cercano en un rango de tensión común tras corrección a STC. Aquí se usa interpolación lineal entre 0 y el Voc de cada curva, sin corrección a STC. Los porcentajes no son una reproducción numérica directamente comparable con los del artículo.

Se describen las 1200 curvas, con cuatro condiciones por grupo ambiental. La desviación estándar y los percentiles son descriptivos, no intervalos de confianza poblacional. Una curva particular puede mostrar variaciones no monótonas al cambiar la posición de los nodos.

Comparar el diagnóstico con 50 y 256 puntos requiere entrenar ambas versiones y seleccionar la configuración con los resultados de validación. El error de área caracteriza la aproximación geométrica de la curva.

Reproducción en otra carpeta, desde la raíz del proyecto:

    python -B diagnostico_python/analizar_puntos.py --datos "simulacion_singfo_sfm85w\datos_1200" --salida diagnostico_python/resultados/reproduccion_estudio_puntos
