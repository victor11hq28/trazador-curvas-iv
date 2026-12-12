# SVM con PCA: comparación con los SVM sin PCA

Entrenamiento: 1440; validación: 480; prueba: 480.

PCA conserva al menos 95% de la varianza de las entradas estandarizadas. El umbral se fijó antes de evaluar prueba; no representa un porcentaje de exactitud. Se reducen todas las columnas de cada entrada, incluidas sus variables de contexto.

Escalador y PCA se ajustan solo con entrenamiento. Cada SVM con PCA selecciona C y gamma entre las mismas 35 configuraciones del estudio anterior, mediante F1 macro de validación, exactitud y orden. No hay reajuste con validación. Los SVM sin PCA conservan sus parámetros anteriores y reproducen sus predicciones de prueba.

| Entrada | PCA | Entradas SVM | Exactitud prueba | F1 macro | Ajuste completo (s) | Predicción de 480 curvas (s) |
|---|---|---:|---:|---:|---:|---:|
| Curva completa | No | 259 | 99.7917% | 99.7917% | 0.672078 | 0.023098 |
| Curva completa | Sí | 3 | 95.2083% | 95.2298% | 0.579291 | 0.013917 |
| RP | No | 2405 | 100.0000% | 100.0000% | 0.464135 | 0.075388 |
| RP | Sí | 4 | 98.9583% | 98.9583% | 4.146756 | 0.017516 |
| GADF | No | 2504 | 100.0000% | 100.0000% | 0.450040 | 0.085317 |
| GADF | Sí | 4 | 95.2083% | 95.1781% | 3.970238 | 0.013676 |

## Tiempos y alcance

Tiempos: medianas de 3 repeticiones en el mismo proceso, con un hilo y orden alternado. El ajuste medido incluye StandardScaler, PCA (si corresponde) y SVM. La predicción incluye sus transformaciones. Excluyen lectura, generación de las representaciones y guardado. Son mediciones de esta máquina, no un rendimiento garantizado para otros equipos.

La búsqueda reutiliza un único escalador y PCA por representación porque no cambian entre candidatos. ajuste_validacion.csv mide solo SVM sobre componentes ya calculados. metricas.json registra por separado el preprocesamiento, la búsqueda y cada repetición de tiempo. No comparar la suma de esos ajustes SVM con el ajuste completo de las búsquedas históricas.

Se conservaron las cuatro clases, los grupos y la partición 60/20/20. Los ocho parámetros conservan sus resultados originales como referencia. No se entrenaron Random Forest ni kNN en esta ejecución.

La prueba ya fue observada en ejecuciones anteriores. Esto es una evaluación adicional sobre la misma partición, no una prueba independiente nueva. Son simulaciones ideales, sin ruido ni validación experimental.

modelos.joblib contiene tres pipelines PCA + SVM completos. Los modelos y archivos anteriores permanecen intactos.

Reproducción en una carpeta distinta:

    python -B entrenar_pca.py --salida resultados/reproduccion_svm_pca

Referencia de PCA: https://scikit-learn.org/stable/modules/generated/sklearn.decomposition.PCA.html
