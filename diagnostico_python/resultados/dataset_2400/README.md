# Evaluación individual con el lote de 2400 curvas

Datos utilizados: simulacion_tensite\datos_2400

Entrenamiento: 1440; validación: 480; prueba: 480.

Se ajustan los parámetros por separado para cada clasificador y representación mediante F1 macro de validación. Los desempates utilizan exactitud y orden de candidato. El escalador se ajusta solo con entrenamiento. Los cuatro casos de cada grupo ambiental permanecen en una misma partición. No se utiliza PCA.

Las seis configuraciones quedan cerradas antes de evaluar prueba. Los modelos no se reajustan con validación ni se modifican después de observar prueba. No se selecciona un ganador entre algoritmos.

| Modelo | Entrada | Exactitud en prueba | F1 macro en prueba | Aciertos |
|---|---|---:|---:|---:|
| SVM | 8 características | 98.5417% | 98.5404% | 473/480 |
| RandomForest | 8 características | 91.0417% | 90.9927% | 437/480 |
| kNN | 8 características | 82.2917% | 82.3067% | 395/480 |
| SVM | Curva completa | 99.7917% | 99.7917% | 479/480 |
| RandomForest | Curva completa | 86.0417% | 85.9014% | 413/480 |
| kNN | Curva completa | 82.0833% | 82.2120% | 394/480 |

## Parámetros seleccionados en validación

- SVM / 8 características: `{"C": 100, "gamma": "scale"}`.
- RandomForest / 8 características: `{"max_depth": null, "max_features": 1.0, "min_samples_leaf": 1}`.
- kNN / 8 características: `{"n_neighbors": 3, "p": 2, "weights": "distance"}`.
- SVM / Curva completa: `{"C": 1000, "gamma": "scale"}`.
- RandomForest / Curva completa: `{"max_depth": null, "max_features": 1.0, "min_samples_leaf": 1}`.
- kNN / Curva completa: `{"n_neighbors": 1, "p": 2, "weights": "uniform"}`.

## Alcance

Resultados sobre simulaciones ideales del mismo modelo generador. No incluyen ruido, curvas reales ni validación experimental. El lote y sus particiones son distintos de la primera ejecución: las diferencias de puntuación no aíslan el efecto de duplicar los datos.

La prueba de este lote ya fue observada. No ajustar modelos a sus errores y presentar después las mismas curvas como una nueva prueba independiente.

modelos.joblib contiene seis modelos, identificados por familia y representación. Los resultados de las ejecuciones anteriores se conservan en sus carpetas originales.

Para reproducir la ejecución en otra carpeta:

    python entrenar.py --salida resultados/reproduccion_2400

Repetir la ejecución reproduce el mismo ensayo; no crea una prueba nueva.
