# Revision individual de clasificadores sin PCA

Se utilizaron 720 curvas de entrenamiento y 240 de validacion. La particion de prueba no se utilizo para entrenar, elegir parametros ni evaluar predicciones. Los archivos originales permanecen intactos.

Las configuraciones anteriores se reprodujeron dentro de la busqueda ampliada, en el mismo entorno. No se elige un ganador entre familias.

| Clasificador | Entradas | F1 anterior reproducido | F1 ampliado | Cambio (puntos porcentuales) | Aciertos antes | Aciertos despues |
|---|---|---:|---:|---:|---:|---:|
| SVM | descriptores | 99.5833% | 100.0000% | +0.4167 | 239/240 | 240/240 |
| RandomForest | descriptores | 89.9508% | 91.6759% | +1.7251 | 216/240 | 220/240 |
| kNN | descriptores | 84.5045% | 84.7848% | +0.2803 | 203/240 | 203/240 |
| SVM | curva | 97.0815% | 100.0000% | +2.9185 | 233/240 | 240/240 |
| RandomForest | curva | 80.8370% | 81.8376% | +1.0007 | 194/240 | 196/240 |
| kNN | curva | 79.3278% | 79.7402% | +0.4124 | 190/240 | 191/240 |

## Parametros seleccionados por familia y representacion

- SVM / descriptores: `{"C": 1000, "gamma": 0.01}`.
- RandomForest / descriptores: `{"max_depth": null, "max_features": 0.75, "min_samples_leaf": 3}`.
- kNN / descriptores: `{"n_neighbors": 1, "p": 1, "weights": "uniform"}`.
- SVM / curva: `{"C": 1000, "gamma": "scale"}`.
- RandomForest / curva: `{"max_depth": 16, "max_features": 1.0, "min_samples_leaf": 3}`.
- kNN / curva: `{"n_neighbors": 1, "p": 2, "weights": "uniform"}`.

## Alcance

Los resultados describen mejoras observadas en la validacion reutilizada para seleccionar parametros. No acreditan mejora en una nueva prueba independiente ni en paneles reales. Esta ejecucion no incluye ruido. Los modelos nuevos se guardan separados en modelos_validacion.joblib; no reemplazan modelo_seleccionado.joblib.

Versiones: {"python": "3.11.9", "sklearn": "1.9.0", "numpy": "2.4.6", "pandas": "3.0.3"}.

informe.json contiene huellas de entrada, resultados historicos y reproducidos, matrices de confusion y metricas por clase. configuraciones_validacion.csv registra los 146 candidatos. predicciones_validacion.csv contiene las predicciones de las seis configuraciones seleccionadas.
