"""Evalúa SVM con PCA y compara sus tiempos con los SVM anteriores.

Reutiliza los datos y las funciones de entrenar.py. No modifica sus resultados.
PCA conserva el 95 % de varianza por defecto: no es un porcentaje de exactitud.
"""

# Importar primero entrenar configura Matplotlib y los límites de hilos.
import entrenar as base

import argparse
import hashlib
import json
import platform
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.decomposition import PCA
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from threadpoolctl import threadpool_info, threadpool_limits


REPRESENTACIONES = ('curva', 'rp', 'gadf')
ETIQUETAS = {'curva': 'Curva completa', 'rp': 'RP', 'gadf': 'GADF'}


def huella(path):
    """Calcula una huella sin cargar todo el archivo en memoria."""
    digest = hashlib.sha256()
    with Path(path).open('rb') as archivo:
        for bloque in iter(lambda: archivo.read(1024 * 1024), b''):
            digest.update(bloque)
    return digest.hexdigest()


def preprocesamiento(varianza):
    """Escala las entradas y conserva componentes según la varianza indicada."""
    return Pipeline([
        ('escala', StandardScaler()),
        ('pca', PCA(n_components=varianza, svd_solver='full', whiten=False)),
    ])


def buscar_svm(x_train, y_train, x_val, y_val, varianza):
    """Ajusta PCA una vez y busca C y gamma utilizando solo validación."""
    inicio = time.perf_counter()
    previo = preprocesamiento(varianza)
    z_train = previo.fit_transform(x_train)
    tiempo_previo = time.perf_counter() - inicio
    z_val = previo.transform(x_val)

    # Las medias aprendidas deben corresponder únicamente a entrenamiento.
    escala = previo.named_steps['escala']
    pca = previo.named_steps['pca']
    assert np.allclose(escala.mean_, x_train.mean(axis=0))
    assert np.allclose(pca.mean_, escala.transform(x_train).mean(axis=0))
    assert pca.n_samples_ == len(x_train)
    acumulada = float(pca.explained_variance_ratio_.sum())
    assert acumulada >= varianza
    assert acumulada - pca.explained_variance_ratio_[-1] < varianza

    filas = []
    mejor_clave = None
    mejor = None
    # Se conserva exactamente la cuadrícula SVM utilizada sin PCA (35 casos).
    candidatos = [
        params for _, familia, params in base.specifications(('curva',))
        if familia == 'SVM'
    ]
    for numero, params in enumerate(candidatos, 1):
        svm = SVC(kernel='rbf', **params)
        t = time.perf_counter()
        svm.fit(z_train, y_train)
        ajuste_s = time.perf_counter() - t
        pred = svm.predict(z_val)
        f1 = float(base.f1_score(
            y_val, pred, labels=base.CLASSES, average='macro',
        ))
        exactitud = float(base.accuracy_score(y_val, pred))
        fila = dict(
            candidato=numero,
            parametros=json.dumps(params, sort_keys=True),
            F1_macro_validacion=f1,
            exactitud_validacion=exactitud,
            # Este tiempo es solo SVM sobre componentes ya calculados.
            tiempo_svm_s=ajuste_s,
        )
        filas.append(fila)
        clave = (-f1, -exactitud, numero)
        if mejor_clave is None or clave < mejor_clave:
            mejor_clave = clave
            mejor = (svm, fila.copy(), pred.copy())
        if numero % 5 == 0:
            print(f'  SVM {numero}/{len(candidatos)}', flush=True)

    svm, seleccion, pred_val = mejor
    # Se reúnen las etapas ya ajustadas. Aquí no se vuelve a llamar a fit.
    modelo = Pipeline(previo.steps + [('clasificador', svm)])
    assert np.array_equal(modelo.predict(x_val), pred_val)
    return modelo, seleccion, filas, dict(
        dimensiones_originales=x_train.shape[1],
        componentes=int(pca.n_components_),
        varianza_conservada=acumulada,
        tiempo_preprocesamiento_entrenamiento_s=tiempo_previo,
        tiempo_busqueda_s=time.perf_counter() - inicio,
    )


def medir_ajustes(modelos, x_train, y_train, x_val, pred_val, repeticiones):
    """Repite el ajuste completo, incluyendo escalado y PCA cuando corresponde."""
    tiempos = {nombre: [] for nombre in modelos}
    # Alterna el orden para que el mismo método no sea siempre el primero.
    for repeticion in range(repeticiones):
        orden = list(modelos)
        if repeticion % 2:
            orden.reverse()
        for nombre in orden:
            modelo = clone(modelos[nombre])
            inicio = time.perf_counter()
            modelo.fit(x_train, y_train)
            tiempos[nombre].append(time.perf_counter() - inicio)
            # La repetición es una medición de tiempo, no una selección nueva.
            assert np.array_equal(modelo.predict(x_val), pred_val[nombre])
    return tiempos


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--datos', type=Path, default=base.DATA.parent / 'datos_2400',
    )
    parser.add_argument(
        '--salida', type=Path,
        default=base.ROOT / 'resultados' / 'dataset_2400_svm_pca',
    )
    parser.add_argument('--varianza', type=float, default=0.95)
    parser.add_argument('--repeticiones', type=int, default=3)
    args = parser.parse_args()
    if not 0 < args.varianza < 1:
        parser.error('--varianza debe estar entre 0 y 1, sin incluir los extremos.')
    if args.repeticiones < 3:
        parser.error('Utilice al menos tres repeticiones para medir los tiempos.')
    data = args.datos.resolve()
    dest = args.salida.resolve()
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit('La carpeta de resultados ya contiene una ejecucion.')

    # Solo se admiten referencias que usaron estos mismos archivos de datos.
    hashes = {
        nombre: huella(data / nombre)
        for nombre in ('escenarios.csv', 'curvas_256_puntos.csv')
    }
    referencias = {}
    archivos_protegidos = {}
    for carpeta in ('dataset_2400', 'dataset_2400_rp_gadf'):
        ruta = base.ROOT / 'resultados' / carpeta
        anterior = json.loads((ruta / 'metricas.json').read_text('utf-8'))
        assert anterior['estado'] == 'completado'
        assert anterior['sha256'] == hashes
        # Todas las salidas anteriores se conservan, incluidos sus modelos.
        for archivo in ruta.rglob('*'):
            if archivo.is_file():
                archivos_protegidos[archivo] = huella(archivo)
        predicciones = pd.read_csv(ruta / 'predicciones_prueba.csv')
        for resultado in anterior['resultados']:
            rep = resultado['representacion']
            if resultado['modelo'] == 'SVM' and rep in REPRESENTACIONES:
                referencias[rep] = (
                    resultado, predicciones.query(
                        'modelo == "SVM" and representacion == @rep',
                    ).sort_values('id'),
                )
    assert set(referencias) == set(REPRESENTACIONES)

    meta, entradas, mascaras = base.load_inputs(data, include_transforms=True)
    train, val, test = [
        mascaras[nombre] for nombre in ('entrenamiento', 'validacion', 'prueba')
    ]
    y = meta.clase.to_numpy()
    counts = {nombre: int(mask.sum()) for nombre, mask in mascaras.items()}
    dest.mkdir(parents=True, exist_ok=True)
    protocolo = dict(
        estado='entrenando',
        datos=str(data),
        sha256=hashes,
        particiones=counts,
        representaciones=list(REPRESENTACIONES),
        modelo='SVM',
        PCA=dict(varianza_objetivo=args.varianza, solver='full', whiten=False),
        criterio=(
            'Umbral de varianza fijado antes de evaluar prueba. '
            'C y gamma por F1 macro de validacion, exactitud y orden.'
        ),
        ajuste='Escalador, PCA y SVM ajustados solo con entrenamiento.',
        prueba_previamente_observada=True,
        repeticiones_tiempos=args.repeticiones,
        alcance_tiempos=(
            'Medianas del ajuste completo y de predict sobre el lote de prueba. '
            'Incluyen escalado y PCA cuando corresponde; excluyen leer CSV, '
            'generar representaciones y guardar resultados. Un hilo. '
            'Busqueda reutiliza un unico PCA por representacion.'
        ),
        equipo=dict(
            sistema=platform.platform(), procesador=platform.processor(),
        ),
        versiones=dict(
            python=platform.python_version(), sklearn=base.sklearn.__version__,
            numpy=np.__version__, pandas=pd.__version__,
        ),
        fuentes_sha256={
            'entrenar.py': huella(base.ROOT / 'entrenar.py'),
            'entrenar_pca.py': huella(__file__),
        },
    )

    def guardar_estado():
        (dest / 'metricas.json').write_text(
            json.dumps(protocolo, indent=2, ensure_ascii=False), encoding='utf-8',
        )

    guardar_estado()
    modelos = {}
    ajustes = []
    detalles = {}
    tiempos = {}
    selecciones = {}
    with threadpool_limits(limits=1):
        protocolo['bibliotecas_numericas'] = threadpool_info()
        for rep in REPRESENTACIONES:
            print(f'PCA + SVM: {rep}', flush=True)
            x_train = entradas[rep][train]
            x_val = entradas[rep][val]
            modelo, seleccion, filas, detalle = buscar_svm(
                x_train, y[train], x_val, y[val], args.varianza,
            )
            seleccion['representacion'] = rep
            for fila in filas:
                fila['representacion'] = rep
            ajustes.extend(filas)
            pd.DataFrame(ajustes).to_csv(dest / 'ajuste_validacion.csv', index=False)
            selecciones[rep] = seleccion
            detalles[rep] = detalle

            # El SVM de referencia conserva los parámetros de la ejecución previa.
            referencia = referencias[rep][0]
            sin_pca = base.pipeline('SVM', json.loads(referencia['parametros']))
            sin_pca.fit(x_train, y[train])
            pred_val = {
                'sin_PCA': sin_pca.predict(x_val),
                'con_PCA': modelo.predict(x_val),
            }
            assert base.accuracy_score(y[val], pred_val['sin_PCA']) == (
                referencia['exactitud_validacion']
            )
            modelos[rep] = {'sin_PCA': sin_pca, 'con_PCA': modelo}
            tiempos[rep] = medir_ajustes(
                modelos[rep], x_train, y[train], x_val,
                pred_val, args.repeticiones,
            )
            print(
                f'  {detalle["dimensiones_originales"]} -> '
                f'{detalle["componentes"]} componentes; '
                f'validacion={seleccion["exactitud_validacion"]:.6f}',
                flush=True,
            )

        # Los tres modelos quedan cerrados antes de cualquier evaluación en prueba.
        protocolo.update(
            estado='seleccion_cerrada',
            selecciones_validacion=selecciones,
            reduccion=detalles,
            tiempos_ajuste_s=tiempos,
        )
        guardar_estado()
        bundles = {
            'SVM_' + rep: dict(
                pipeline=modelos[rep]['con_PCA'],
                representacion=rep,
                clases=base.CLASSES,
                seleccion=selecciones[rep],
                PCA=protocolo['PCA'],
                reduccion=detalles[rep],
                datos=str(data), sha256=hashes,
            ) for rep in REPRESENTACIONES
        }
        joblib.dump(bundles, dest / 'modelos.joblib', compress=3)
        restored = joblib.load(dest / 'modelos.joblib')
        for rep in REPRESENTACIONES:
            original = modelos[rep]['con_PCA']
            recargado = restored['SVM_' + rep]['pipeline']
            assert np.array_equal(
                original.predict(entradas[rep][val]),
                recargado.predict(entradas[rep][val]),
            )
            modelos[rep]['con_PCA'] = recargado

        resultados = []
        predicciones = []
        matrices = []
        for rep in REPRESENTACIONES:
            x_test = entradas[rep][test]
            mediciones = {'sin_PCA': [], 'con_PCA': []}
            pred = {}
            for repeticion in range(args.repeticiones):
                orden = ['sin_PCA', 'con_PCA']
                if repeticion % 2:
                    orden.reverse()
                for nombre in orden:
                    inicio = time.perf_counter()
                    actual = modelos[rep][nombre].predict(x_test)
                    mediciones[nombre].append(time.perf_counter() - inicio)
                    if nombre in pred:
                        assert np.array_equal(actual, pred[nombre])
                    pred[nombre] = actual

            # La referencia debe reproducir exactamente la prueba anterior.
            anterior = referencias[rep][1]
            assert np.array_equal(meta.loc[test, 'id'], anterior.id)
            assert np.array_equal(pred['sin_PCA'], anterior.predicha)
            for nombre, modelo in modelos[rep].items():
                usa_pca = nombre == 'con_PCA'
                cm = base.confusion_matrix(y[test], pred[nombre], labels=base.CLASSES)
                resultado = dict(
                    modelo='SVM', representacion=rep, PCA=usa_pca,
                    parametros=json.dumps(
                        modelo.named_steps['clasificador'].get_params(),
                        sort_keys=True,
                    ),
                    dimensiones_originales=entradas[rep].shape[1],
                    dimensiones_svm=(
                        detalles[rep]['componentes'] if usa_pca
                        else entradas[rep].shape[1]
                    ),
                    exactitud_validacion=float(base.accuracy_score(
                        y[val], modelo.predict(entradas[rep][val]),
                    )),
                    exactitud_prueba=float(base.accuracy_score(y[test], pred[nombre])),
                    F1_macro_prueba=float(base.f1_score(
                        y[test], pred[nombre], labels=base.CLASSES, average='macro',
                    )),
                    aciertos_prueba=int(np.sum(y[test] == pred[nombre])),
                    total_prueba=counts['prueba'],
                    tiempo_ajuste_mediana_s=float(np.median(tiempos[rep][nombre])),
                    tiempo_prediccion_mediana_s=float(np.median(mediciones[nombre])),
                )
                resultados.append(resultado)
                matrices.append((rep, nombre, cm))
                predicciones.append(pd.DataFrame(dict(
                    representacion=rep, PCA=usa_pca,
                    id=meta.loc[test, 'id'].to_numpy(),
                    grupo=meta.loc[test, 'grupo'].to_numpy(),
                    real=y[test], predicha=pred[nombre],
                )))
                print(
                    f'PRUEBA {rep} {nombre}: '
                    f'{resultado["aciertos_prueba"]}/{counts["prueba"]}; '
                    f'ajuste={resultado["tiempo_ajuste_mediana_s"]:.4f}s',
                    flush=True,
                )
            protocolo.setdefault('tiempos_prediccion_s', {})[rep] = mediciones

    pd.DataFrame(resultados).to_csv(dest / 'resumen.csv', index=False)
    pd.concat(predicciones, ignore_index=True).to_csv(
        dest / 'predicciones_prueba.csv', index=False,
    )
    fig, axes = base.plt.subplots(
        3, 2, figsize=(12, 14), layout='constrained',
    )
    labels = ['Saludable', 'Sombreado', 'Aumento Rs', 'Disminucion Rsh']
    for ax, (rep, nombre, cm) in zip(axes.ravel(), matrices):
        base.ConfusionMatrixDisplay(cm, display_labels=labels).plot(
            ax=ax, colorbar=False, cmap='Blues', xticks_rotation=25,
            values_format='d',
        )
        ax.set_title(f'SVM | {ETIQUETAS[rep]} | {nombre}')
        ax.set_xlabel('Predicción')
        ax.set_ylabel('Condición real')
    fig.suptitle('PCA y SVM: prueba reutilizada de 480 curvas simuladas')
    fig.savefig(dest / 'evaluacion.png', dpi=150)
    base.plt.close(fig)

    # Comprobaciones finales de integridad: no se escriben datos ni salidas previas.
    assert hashes == {nombre: huella(data / nombre) for nombre in hashes}
    assert all(huella(path) == digest for path, digest in archivos_protegidos.items())
    protocolo.update(estado='completado', resultados=resultados)
    guardar_estado()

    texto = [
        '# SVM con PCA: comparación con los SVM sin PCA', '',
        f'Entrenamiento: {counts["entrenamiento"]}; validación: '
        f'{counts["validacion"]}; prueba: {counts["prueba"]}.', '',
        f'PCA conserva al menos {100 * args.varianza:g}% de la varianza de las '
        'entradas estandarizadas. El umbral se fijó antes de evaluar prueba; '
        'no representa un porcentaje de exactitud. Se reducen todas las columnas '
        'de cada entrada, incluidas sus variables de contexto.', '',
        'Escalador y PCA se ajustan solo con entrenamiento. Cada SVM con PCA '
        'selecciona C y gamma entre las mismas 35 configuraciones del estudio '
        'anterior, mediante F1 macro de validación, exactitud y orden. '
        'No hay reajuste con validación. Los SVM sin PCA conservan sus parámetros '
        'anteriores y reproducen sus predicciones de prueba.', '',
        '| Entrada | PCA | Entradas SVM | Exactitud prueba | F1 macro | '
        'Ajuste completo (s) | Predicción de 480 curvas (s) |',
        '|---|---|---:|---:|---:|---:|---:|',
    ]
    for r in resultados:
        texto.append(
            f'| {ETIQUETAS[r["representacion"]]} | {"Sí" if r["PCA"] else "No"} | '
            f'{r["dimensiones_svm"]} | {100 * r["exactitud_prueba"]:.4f}% | '
            f'{100 * r["F1_macro_prueba"]:.4f}% | '
            f'{r["tiempo_ajuste_mediana_s"]:.6f} | '
            f'{r["tiempo_prediccion_mediana_s"]:.6f} |'
        )
    texto += [
        '', '## Tiempos y alcance', '',
        f'Tiempos: medianas de {args.repeticiones} repeticiones en el mismo '
        'proceso, con un hilo y orden alternado. El ajuste medido incluye '
        'StandardScaler, PCA (si corresponde) y SVM. La predicción incluye '
        'sus transformaciones. Excluyen lectura, generación de las '
        'representaciones y guardado. Son mediciones de esta máquina, '
        'no un rendimiento garantizado para otros equipos.', '',
        'La búsqueda reutiliza un único escalador y PCA por representación '
        'porque no cambian entre candidatos. ajuste_validacion.csv mide solo '
        'SVM sobre componentes ya calculados. metricas.json registra por '
        'separado el preprocesamiento, la búsqueda y cada repetición de tiempo. '
        'No comparar la suma de esos ajustes SVM con el ajuste completo de '
        'las búsquedas históricas.', '',
        'Se conservaron las cuatro clases, los grupos y la partición 60/20/20. '
        'Los ocho parámetros conservan sus resultados originales como referencia. '
        'No se entrenaron Random Forest ni kNN en esta ejecución.', '',
        'La prueba ya fue observada en ejecuciones anteriores. Esto es una '
        'evaluación adicional sobre la misma partición, no una prueba independiente '
        'nueva. Son simulaciones ideales, sin ruido ni validación experimental.', '',
        'modelos.joblib contiene tres pipelines PCA + SVM completos. '
        'Los modelos y archivos anteriores permanecen intactos.', '',
        'Reproducción en una carpeta distinta:', '',
        '    python -B entrenar_pca.py --salida resultados/reproduccion_svm_pca', '',
        'Referencia de PCA: '
        'https://scikit-learn.org/stable/modules/generated/sklearn.decomposition.PCA.html',
    ]
    (dest / 'README.md').write_text('\n'.join(texto) + '\n', encoding='utf-8')
    print('PCA_SVM_COMPLETO', dest, flush=True)


if __name__ == '__main__':
    main()
