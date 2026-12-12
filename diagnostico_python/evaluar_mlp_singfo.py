"""Compara una red neuronal pequeña y el SVM con curvas Singfo de 40 puntos."""

import argparse
import json
from pathlib import Path
from time import perf_counter
import warnings

import entrenar as base
from analizar_puntos import sha
from comparar_resoluciones import DATOS, SALIDA as COMPARACION, medir_prediccion
import joblib
import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.neural_network import MLPClassifier
from threadpoolctl import threadpool_limits


CAPAS = [(8,), (16,), (32,), (16, 8)]
REGULARIZACION = (0.0001, 0.01)
SEMILLAS = (20261102, 20261103, 20261104)
MAX_ITER = 1000
SALIDA = base.ROOT / 'resultados' / 'singfo_mlp_40'


def evaluar(y, pred, modelo):
    sombra = y == 'sombreado_parcial'
    return dict(
        modelo=modelo, aciertos=int(np.sum(y == pred)),
        exactitud=accuracy_score(y, pred),
        F1_macro=f1_score(y, pred, labels=base.CLASSES, average='macro'),
        aciertos_sombra=int(np.sum(y[sombra] == pred[sombra])),
        matriz_confusion=confusion_matrix(y, pred, labels=base.CLASSES).tolist(),
    )


def ajustar_mlp(x_train, y_train, x_val, y_val):
    """Usa tres inicializaciones por arquitectura y conserva la primera semilla."""
    candidatos, grupos = [], []
    for capas in CAPAS:
        for alpha in REGULARIZACION:
            filas = []
            for semilla in SEMILLAS:
                clasificador = MLPClassifier(
                    hidden_layer_sizes=capas, activation='relu', solver='lbfgs',
                    alpha=alpha, max_iter=MAX_ITER, random_state=semilla,
                )
                pipeline = base.Pipeline([
                    ('escala', base.StandardScaler()), ('clasificador', clasificador),
                ])
                inicio = perf_counter()
                with warnings.catch_warnings(record=True) as avisos:
                    warnings.simplefilter('always', ConvergenceWarning)
                    pipeline.fit(x_train, y_train)
                ajuste_s = perf_counter() - inicio
                convergio = not any(issubclass(a.category, ConvergenceWarning) for a in avisos)
                n_param = sum(a.size for a in clasificador.coefs_ + clasificador.intercepts_)
                fila = evaluar(y_val, pipeline.predict(x_val), 'MLP')
                fila.pop('matriz_confusion')
                fila.update(
                    capas=json.dumps(capas), alpha=alpha, semilla=semilla,
                    parametros=n_param, ajuste_s=ajuste_s, iteraciones=clasificador.n_iter_,
                    convergio=convergio,
                )
                filas.append(fila)
                if semilla == SEMILLAS[0]:
                    modelo_fijo = pipeline
            candidatos.extend(filas)
            grupo = dict(
                capas=json.dumps(capas), alpha=alpha, parametros=n_param,
                F1_macro_medio=float(np.mean([r['F1_macro'] for r in filas])),
                exactitud_media=float(np.mean([r['exactitud'] for r in filas])),
                aciertos_min=min(r['aciertos'] for r in filas),
                aciertos_max=max(r['aciertos'] for r in filas),
                convergencias=sum(r['convergio'] for r in filas),
            )
            grupos.append((grupo, modelo_fijo, filas[0]))
            print(f'MLP {capas}, alpha={alpha}: '
                  f'{grupo["aciertos_min"]}–{grupo["aciertos_max"]}/240', flush=True)

    clave = lambda g: (-g[0]['F1_macro_medio'], -g[0]['exactitud_media'], g[0]['parametros'])
    mejor, modelo, fija = min(grupos, key=clave)
    return candidatos, [g[0] for g in grupos], mejor, modelo, fija


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--datos', type=Path, default=DATOS)
    parser.add_argument('--referencia', type=Path, default=COMPARACION)
    parser.add_argument('--salida', type=Path, default=SALIDA)
    args = parser.parse_args()
    data, ref, dest = args.datos.resolve(), args.referencia.resolve(), args.salida.resolve()
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit('La carpeta de salida ya contiene resultados.')
    protocolo_svm = json.loads((ref / 'protocolo.json').read_text(encoding='utf-8'))
    hashes = {n: sha(data / n) for n in protocolo_svm['sha256']}
    assert hashes == protocolo_svm['sha256']
    archivo_svm = ref / 'modelos_seleccionados_validacion.joblib'
    assert sha(archivo_svm) == protocolo_svm['modelos_sha256']
    svm = joblib.load(archivo_svm)['curva']
    assert svm['puntos'] == 40 and svm['seleccion']['modelo'] == 'SVM'

    with threadpool_limits(limits=1):
        meta, entradas, particiones = base.load_inputs(data, puntos_curva=40)
        train, val = particiones['entrenamiento'], particiones['validacion']
        assert (train.sum(), val.sum(), particiones['prueba'].sum()) == (720, 240, 240)
        x_train, x_val = entradas['curva'][train], entradas['curva'][val]
        y_train, y_val = meta.loc[train, 'clase'].to_numpy(), meta.loc[val, 'clase'].to_numpy()
        pred_svm = svm['pipeline'].predict(x_val)
        ref_pred = pd.read_csv(ref / 'predicciones_validacion.csv').query(
            "modelo == 'SVM' and representacion == 'curva' and puntos == 40",
        )
        assert np.array_equal(ref_pred.id, meta.loc[val, 'id'])
        assert np.array_equal(ref_pred.predicha, pred_svm)
        inicio = perf_counter()
        candidatos, grupos, elegido, mlp, semilla_fija = ajustar_mlp(x_train, y_train, x_val, y_val)
        busqueda_s = perf_counter() - inicio
        assert np.allclose(mlp.named_steps['escala'].mean_, x_train.mean(axis=0))
        pred_mlp = mlp.predict(x_val)
        modelos = (('SVM', svm['pipeline'], pred_svm), ('MLP', mlp, pred_mlp))
        resultados = {}
        for nombre, modelo, pred in modelos:
            lote_s, curva_ms = medir_prediccion(modelo, x_val)
            resultados[nombre] = dict(
                evaluar(y_val, pred, nombre), lote_240_s=lote_s, ms_por_curva=curva_ms,
            )

    dest.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(candidatos).to_csv(dest / 'candidatos.csv', index=False)
    pd.DataFrame(grupos).to_csv(dest / 'resumen_arquitecturas.csv', index=False)
    meta.loc[val, ['id', 'grupo', 'clase']].assign(
        pred_svm=pred_svm, pred_mlp=pred_mlp,
    ).to_csv(dest / 'predicciones_validacion.csv', index=False)
    archivo_mlp = dest / 'modelo_mlp.joblib'
    joblib.dump(dict(
        pipeline=mlp, representacion='curva', puntos=40,
        seleccion=elegido, semilla=semilla_fija, clases=base.CLASSES, sha256=hashes,
    ), archivo_mlp, compress=3)
    assert np.array_equal(joblib.load(archivo_mlp)['pipeline'].predict(x_val), pred_mlp)
    assert all(sha(data / n) == h for n, h in hashes.items())

    informe = dict(
        estado='validacion_completada', puntos=40, dimensiones=43, PCA=False,
        datos=str(data), particiones={k: int(v.sum()) for k, v in particiones.items()},
        prueba_reservada=True, orden_clases=base.CLASSES,
        red=dict(
            activacion='ReLU', optimizador='L-BFGS', iteraciones_maximas=MAX_ITER,
            semillas=SEMILLAS, candidatos=len(candidatos), busqueda_s=busqueda_s,
            criterio='Mayor F1 macro medio, mayor exactitud media y menos parámetros. '
                     'La red conservada usa la primera semilla de cada arquitectura.',
            arquitectura=elegido, red_guardada=semilla_fija,
        ),
        registro_svm=svm['seleccion'], resultados=resultados,
        tiempos='PC con un hilo y entradas preparadas. Mediana de tres repeticiones.',
        sha256=hashes, svm_sha256=sha(archivo_svm), mlp_sha256=sha(archivo_mlp),
    )
    (dest / 'resultados.json').write_text(
        json.dumps(informe, ensure_ascii=False, indent=2) + '\n', encoding='utf-8',
    )
    print('MLP_SINGFO_COMPLETADA', dest, flush=True)


if __name__ == '__main__':
    main()
