"""Compara 40 y 50 puntos usando entrenamiento y validación del Singfo."""

from pathlib import Path
import argparse
from itertools import groupby
import json
from statistics import median
from time import perf_counter

import entrenar as base
from analizar_puntos import sha
import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score
from threadpoolctl import threadpool_limits


PUNTOS = (40, 50)
DATOS = base.ROOT.parent / 'simulacion_singfo_sfm85w' / 'datos_1200'
SALIDA = base.ROOT / 'resultados' / 'singfo_comparacion_40_50'


def medir_prediccion(modelo, x):
    """Cronometra predict, incluido StandardScaler, con entradas preparadas."""
    modelo.predict(x[:1])
    modelo.predict(x)
    lotes = []
    individuales = []
    # Las primeras 60 filas de validación abarcan 15 grupos completos.
    muestras = x[:60]
    for _ in range(3):
        inicio = perf_counter()
        modelo.predict(x)
        lotes.append(perf_counter() - inicio)

        inicio = perf_counter()
        for k in range(len(muestras)):
            modelo.predict(muestras[k:k + 1])
        individuales.append(1000 * (perf_counter() - inicio) / len(muestras))
    return median(lotes), median(individuales)


def evaluar_resolucion(data, puntos, candidatos, dest):
    inicio = perf_counter()
    meta, entradas, mascaras = base.load_inputs(
        data, include_transforms=True, puntos_curva=puntos,
    )
    segundos_preparacion = perf_counter() - inicio
    train, val = mascaras['entrenamiento'], mascaras['validacion']
    assert (train.sum(), val.sum(), mascaras['prueba'].sum()) == (720, 240, 240)
    etiquetas = meta.clase.to_numpy()
    y_train, y_val = etiquetas[train], etiquetas[val]
    sombra = y_val == 'sombreado_parcial'
    assert sombra.sum() == 60

    detalle, resumen, predicciones, elegidos = [], [], [], {}
    for (rep, familia), opciones in groupby(candidatos, key=lambda x: x[:2]):
        x_train, x_val = entradas[rep][train], entradas[rep][val]
        assert np.isfinite(x_train).all() and np.isfinite(x_val).all()
        inicio_grupo = perf_counter()
        mejor_clave = None
        for numero, (_, _, params) in enumerate(opciones, 1):
            modelo = base.pipeline(familia, params)
            inicio = perf_counter()
            modelo.fit(x_train, y_train)
            ajuste_s = perf_counter() - inicio
            inicio = perf_counter()
            pred = modelo.predict(x_val)
            pred_s = perf_counter() - inicio
            f1 = f1_score(y_val, pred, labels=base.CLASSES, average='macro')
            acc = accuracy_score(y_val, pred)
            fila = dict(
                puntos=puntos, representacion=rep, modelo=familia,
                dimensiones=x_train.shape[1], candidato=numero,
                parametros=json.dumps(params, sort_keys=True),
                F1_macro_validacion=f1, exactitud_validacion=acc,
                aciertos_validacion=int(np.sum(y_val == pred)),
                aciertos_sombra=int(np.sum(y_val[sombra] == pred[sombra])),
                tiempo_ajuste_s=ajuste_s, tiempo_predict_lote_s=pred_s,
            )
            detalle.append(fila)
            clave = (-f1, -acc, numero)
            if mejor_clave is None or clave < mejor_clave:
                mejor_clave = clave
                mejor_fila, mejor_modelo, mejor_pred = fila, modelo, pred

        busqueda = perf_counter() - inicio_grupo
        assert np.allclose(mejor_modelo.named_steps['escala'].mean_, x_train.mean(axis=0))
        lote_s, ms_curva = medir_prediccion(mejor_modelo, x_val)
        resumen.append(dict(
            mejor_fila, candidatos_probados=numero, tiempo_busqueda_s=busqueda,
            mediana_predict_240_s=lote_s, media_por_curva_ms=ms_curva,
        ))
        ids = meta.loc[val, ['id', 'grupo']].reset_index(drop=True)
        predicciones.append(ids.assign(
            puntos=puntos, representacion=rep, modelo=familia,
            real=y_val, predicha=mejor_pred, correcta=y_val == mejor_pred,
        ))
        # Guardar en memoria solo el mejor modelo de esta representación.
        clave_rep = mejor_clave[:2] + (familia,)
        if rep not in elegidos or clave_rep < elegidos[rep][0]:
            elegidos[rep] = (clave_rep, mejor_modelo, resumen[-1])

        print(
            f'{puntos} puntos | {rep:<12} | {familia:<12} | '
            f'{mejor_fila["aciertos_validacion"]}/240 | {busqueda:.2f} s de búsqueda',
            flush=True,
        )

    pd.DataFrame(detalle).to_csv(dest / f'candidatos_{puntos}.csv', index=False)
    return pd.DataFrame(resumen), pd.concat(predicciones), elegidos, segundos_preparacion


def comparar_aciertos(resumen, predicciones):
    """Relaciona predicciones por curva para comparar ambas resoluciones."""
    keys = ['representacion', 'modelo']
    a = resumen[resumen.puntos == 40].set_index(keys)
    b = resumen[resumen.puntos == 50].set_index(keys)
    tabla = a.join(b, lsuffix='_40', rsuffix='_50', validate='one_to_one')
    tabla['delta_f1_50_menos_40_pp'] = 100 * (
        tabla.F1_macro_validacion_50 - tabla.F1_macro_validacion_40
    )
    tabla['delta_aciertos_50_menos_40'] = (
        tabla.aciertos_validacion_50 - tabla.aciertos_validacion_40
    )
    tabla['delta_aciertos_sombra_50_menos_40'] = (
        tabla.aciertos_sombra_50 - tabla.aciertos_sombra_40
    )
    pareadas = predicciones.pivot(
        index=keys + ['id'], columns='puntos', values='correcta',
    )
    tabla['solo_acierta_40'] = (pareadas[40] & ~pareadas[50]).groupby(level=keys).sum()
    tabla['solo_acierta_50'] = (pareadas[50] & ~pareadas[40]).groupby(level=keys).sum()
    assert (tabla.solo_acierta_50 - tabla.solo_acierta_40).equals(
        tabla.delta_aciertos_50_menos_40,
    )
    return tabla.reset_index()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--datos', type=Path, default=DATOS)
    parser.add_argument('--salida', type=Path, default=SALIDA)
    args = parser.parse_args()
    data, dest = args.datos.resolve(), args.salida.resolve()
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit('La carpeta de salida ya contiene resultados.')
    dest.mkdir(parents=True, exist_ok=True)
    hashes = {n: sha(data / n) for n in (
        'curvas.mat', 'curvas_256_puntos.csv', 'escenarios.csv',
    )}

    # Mantener las búsquedas de SVM y kNN. RF conserva 300 árboles y solo
    # evalúa max_features=sqrt. Se aplica la misma búsqueda a 40 y 50.
    candidatos = [
        (rep, familia, params)
        for rep, familia, params in base.specifications()
        if familia != 'RandomForest' or params['max_features'] == 'sqrt'
    ]
    resultados, predicciones, mejores, preparacion = [], [], {}, {}
    with threadpool_limits(limits=1):
        for puntos in PUNTOS:
            resumen, pred, ganado, segundos = evaluar_resolucion(data, puntos, candidatos, dest)
            resultados.append(resumen)
            predicciones.append(pred)
            mejores[puntos] = ganado
            preparacion[puntos] = segundos

    resumen = pd.concat(resultados, ignore_index=True)
    pred = pd.concat(predicciones, ignore_index=True)
    assert len(resumen) == 24 and len(pred) == 24 * 240
    for puntos in PUNTOS:
        assert set(pred.loc[pred.puntos == puntos, 'id']) == set(
            pd.read_csv(data / 'escenarios.csv').query("particion == 'validacion'").id,
        )
    tabla = comparar_aciertos(resumen, pred)
    resumen.to_csv(dest / 'resumen_validacion.csv', index=False)
    pred.to_csv(dest / 'predicciones_validacion.csv', index=False)
    tabla.to_csv(dest / 'comparacion_pareada.csv', index=False)

    # Fijar una selección por representación usando F1 macro, exactitud y
    # resolución menor en caso de empate entre las dos versiones.
    seleccion = {}
    for rep in base.REPRESENTATIONS:
        opciones = [mejores[n][rep] for n in PUNTOS]
        _, modelo, fila = min(
            opciones, key=lambda o: (o[0][0], o[0][1], o[2]['puntos'], o[0][2]),
        )
        seleccion[rep] = dict(
            pipeline=modelo, seleccion=fila, clases=base.CLASSES,
            representacion=rep, puntos=fila['puntos'], sha256=hashes,
        )
    archivo_modelos = dest / 'modelos_seleccionados_validacion.joblib'
    joblib.dump(seleccion, archivo_modelos, compress=3)
    assert sha(data / 'curvas.mat') == hashes['curvas.mat']
    assert all(sha(data / n) == hashes[n] for n in hashes if n != 'curvas.mat')

    protocolo = dict(
        estado='validacion_completada', datos=str(data), puntos=list(PUNTOS),
        curvas_entrenamiento=720, curvas_validacion=240, curvas_prueba_reservada=240,
        PCA=False, remuestreo='Directo del barrido bruto entre 0 V y Voc.',
        rp=dict(dimension=2, tau=base.RP_TAU, lado='N-1'),
        gadf=dict(lado='N'),
        candidatos_por_resolucion=len(candidatos),
        bosque=dict(arboles=300, max_features='sqrt', candidatos_por_representacion=6),
        criterio_seleccion='F1 macro de validación, exactitud, menor N cuando hay empate.',
        tiempos='Un hilo en PC. Mediana de tres tandas de predict con entradas '
                'preparadas. Latencia individual media por tanda de 60 curvas.',
        preparacion_completa_s=preparacion,
        seleccion={rep: item['seleccion'] for rep, item in seleccion.items()},
        sha256=hashes,
        modelos_sha256=sha(archivo_modelos),
    )
    (dest / 'protocolo.json').write_text(
        json.dumps(protocolo, indent=2, ensure_ascii=False) + '\n', encoding='utf-8',
    )
    print('COMPARACION_VALIDACION_COMPLETA', dest, flush=True)


if __name__ == '__main__':
    main()
