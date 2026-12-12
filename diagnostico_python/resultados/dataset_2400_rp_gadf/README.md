# Evaluación individual con el lote de 2400 curvas

Datos utilizados: simulacion_tensite\datos_2400

Entrenamiento: 1440; validación: 480; prueba: 480.

Se ajustan los parámetros por separado para cada clasificador y representación mediante F1 macro de validación. Los desempates utilizan exactitud y orden de candidato. El escalador se ajusta solo con entrenamiento. Los cuatro casos de cada grupo ambiental permanecen en una misma partición. No se utiliza PCA.

Las 6 configuraciones quedan cerradas antes de evaluar prueba. Los modelos no se reajustan con validación ni se modifican después de observar prueba. No se selecciona un ganador entre algoritmos.

| Modelo | Entrada | Exactitud en prueba | F1 macro en prueba | Aciertos |
|---|---|---:|---:|---:|
| SVM | RP continuo | 100.0000% | 100.0000% | 480/480 |
| RandomForest | RP continuo | 97.5000% | 97.4957% | 468/480 |
| kNN | RP continuo | 97.9167% | 97.9076% | 470/480 |
| SVM | GADF | 100.0000% | 100.0000% | 480/480 |
| RandomForest | GADF | 96.8750% | 96.8864% | 465/480 |
| kNN | GADF | 95.4167% | 95.3939% | 458/480 |

## Parámetros seleccionados en validación

- SVM / RP continuo: `{"C": 30, "gamma": "scale"}`.
- RandomForest / RP continuo: `{"max_depth": null, "max_features": 1.0, "min_samples_leaf": 1}`.
- kNN / RP continuo: `{"n_neighbors": 3, "p": 2, "weights": "uniform"}`.
- SVM / GADF: `{"C": 30, "gamma": "scale"}`.
- RandomForest / GADF: `{"max_depth": 8, "max_features": 1.0, "min_samples_leaf": 1}`.
- kNN / GADF: `{"n_neighbors": 3, "p": 2, "weights": "uniform"}`.

## Alcance

Resultados sobre simulaciones ideales del mismo modelo generador. No incluyen ruido, curvas reales ni validación experimental. El lote y sus particiones son distintos de la primera ejecución: las diferencias de puntuación no aíslan el efecto de duplicar los datos.

La prueba de este lote ya fue observada. No ajustar modelos a sus errores y presentar después las mismas curvas como una nueva prueba independiente.

modelos.joblib contiene 6 modelos, identificados por familia y representación. Los resultados de las ejecuciones anteriores se conservan en sus carpetas originales.

Para reproducir la ejecución en otra carpeta:

    python entrenar.py --representaciones rp gadf --salida resultados/reproduccion_2400_rp_gadf

Repetir la ejecución reproduce el mismo ensayo; no crea una prueba nueva.

## Construcción de RP y GADF

Se interpolan 50 corrientes uniformes en V/Voc a partir de la curva almacenada de 256 puntos. Cada perfil se normaliza por separado a [-1, 1], sin aprender de otras curvas.

RP continuo: distancias euclídeas entre estados de dimensión 2 con tau=1; matriz 49 x 49, sin umbral binario. GADF: sin(phi_i - phi_j), con phi=arccos(u); matriz 50 x 50.

Las matrices se aplanan por filas y se añaden Isc, Voc, Gref y temperatura para conservar información de escala y ambiente. Es una adaptación al proyecto; no incluye la corrección a STC del artículo. No se utiliza PCA.

La prueba de este lote ya fue utilizada en una ejecución anterior. Los resultados actuales son una evaluación adicional sobre una partición reutilizada, no una prueba independiente nueva.
