"""Evalúa en la partición de prueba los dos modelos Singfo ya ajustados."""

import argparse
import json
from pathlib import Path

import entrenar as base
from analizar_puntos import sha
from comparar_resoluciones import DATOS, SALIDA as CARPETA_SVM, medir_prediccion
from evaluar_mlp_singfo import SALIDA as CARPETA_MLP, evaluar
import joblib
import numpy as np
from sklearn.metrics import classification_report
from threadpoolctl import threadpool_limits


SALIDA = base.ROOT / 'resultados' / 'singfo_prueba_final_40'


def escribir_json(ruta, contenido):
    ruta.write_text(json.dumps(contenido, indent=2, ensure_ascii=False) + '\n',
                    encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--datos', type=Path, default=DATOS)
    parser.add_argument('--salida', type=Path, default=SALIDA)
    args = parser.parse_args()
    data, dest = args.datos.resolve(), args.salida.resolve()
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit('La carpeta de salida ya contiene resultados.')

    protocolo_mlp = json.loads((CARPETA_MLP / 'resultados.json').read_text(encoding='utf-8'))
    protocolo_svm = json.loads((CARPETA_SVM / 'protocolo.json').read_text(encoding='utf-8'))
    origenes = {
        'SVM': CARPETA_SVM / 'modelos_seleccionados_validacion.joblib',
        'MLP': CARPETA_MLP / 'modelo_mlp.joblib',
    }
    datos_sha = {n: sha(data / n) for n in protocolo_mlp['sha256']}
    modelos_sha = {nombre: sha(ruta) for nombre, ruta in origenes.items()}
    assert datos_sha == protocolo_mlp['sha256'] == protocolo_svm['sha256']
    assert modelos_sha['SVM'] == protocolo_mlp['svm_sha256'] == protocolo_svm['modelos_sha256']
    assert modelos_sha['MLP'] == protocolo_mlp['mlp_sha256']

    guardados = {
        'SVM': joblib.load(origenes['SVM'])['curva'],
        'MLP': joblib.load(origenes['MLP']),
    }
    for bundle in guardados.values():
        assert bundle['puntos'] == 40 and bundle['representacion'] == 'curva'
        assert bundle['clases'] == base.CLASSES and bundle['sha256'] == datos_sha

    meta, entradas, mascaras = base.load_inputs(data, puntos_curva=40)
    test = mascaras['prueba']
    assert (mascaras['entrenamiento'].sum(), mascaras['validacion'].sum(), test.sum()) == (720, 240, 240)
    predicciones = meta.loc[test, ['id', 'grupo', 'clase']].copy()
    assert predicciones.grupo.nunique() == 60 and predicciones.clase.value_counts().eq(60).all()
    x, y = entradas['curva'][test], predicciones.clase.to_numpy()
    assert x.shape == (240, 43)

    # Registrar ambos finalistas y sus archivos antes de predecir en prueba.
    protocolo = dict(
        estado='modelos_fijados', panel='Singfo Solar SFM85W',
        entrada='40 corrientes remuestreadas de las señales brutas más Voc, Gref y Tmod.',
        PCA=False, datos=str(data), datos_sha256=datos_sha,
        modelos={k: dict(archivo=str(v), sha256=modelos_sha[k]) for k, v in origenes.items()},
        justificacion='SVM de curva directa como referencia y MLP de 8 neuronas '
                      'como alternativa compacta. Ambos obtuvieron 240/240 en validación.',
        particiones={k: int(v.sum()) for k, v in mascaras.items()},
        grupos_prueba=60, clases=base.CLASSES,
        ids_prueba=predicciones.id.tolist(),
        versiones=dict(sklearn=base.sklearn.__version__, numpy=np.__version__),
    )
    dest.mkdir(parents=True, exist_ok=True)
    escribir_json(dest / 'protocolo.json', protocolo)
    resultados = {}
    with threadpool_limits(limits=1):
        for nombre, bundle in guardados.items():
            modelo = bundle['pipeline']
            pred = modelo.predict(x)
            predicciones[nombre] = pred
            lote_s, curva_ms = medir_prediccion(modelo, x)
            resultados[nombre] = dict(
                evaluar(y, pred, nombre),
                por_clase=classification_report(
                    y, pred, labels=base.CLASSES, output_dict=True, zero_division=0,
                ),
                lote_240_s=lote_s, ms_por_curva=curva_ms,
            )
    predicciones.to_csv(dest / 'predicciones_prueba.csv', index=False)
    acierta_svm = predicciones.SVM.eq(predicciones.clase)
    acierta_mlp = predicciones.MLP.eq(predicciones.clase)
    resultados_pareados = dict(
        solo_svm=int((acierta_svm & ~acierta_mlp).sum()),
        solo_mlp=int((acierta_mlp & ~acierta_svm).sum()),
        ambos_aciertan=int((acierta_mlp & acierta_svm).sum()),
    )
    assert all(sha(data / n) == h for n, h in datos_sha.items())
    assert all(sha(origenes[n]) == h for n, h in modelos_sha.items())
    protocolo.update(
        estado='prueba_completada',
        alcance='Curvas ideales simuladas. Los modelos conservan el ajuste de entrenamiento.',
        tiempos='PC con un hilo y entradas preparadas.',
        resultados=resultados, comparacion_pareada=resultados_pareados,
        predicciones_sha256=sha(dest / 'predicciones_prueba.csv'),
    )
    escribir_json(dest / 'protocolo.json', protocolo)
    for nombre, r in resultados.items():
        print(f'{nombre}: {r["aciertos"]}/240, F1 macro {r["F1_macro"]:.6f}', flush=True)


if __name__ == '__main__':
    main()
