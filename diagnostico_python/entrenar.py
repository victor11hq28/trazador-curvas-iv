"""Entrena y evalúa clasificadores con curvas I-V simuladas en Simulink."""

import argparse
import json
import os
import platform
import time
from pathlib import Path

# Limita los hilos de cálculo antes de cargar NumPy.
for variable in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[variable] = '1'

import numpy as np
import pandas as pd
import joblib
import matplotlib

# Guarda las gráficas como imágenes sin abrir ventanas en la pantalla.
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.ensemble import RandomForestClassifier
from sklearn.neighbors import KNeighborsClassifier
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    classification_report,
    confusion_matrix,
    ConfusionMatrixDisplay,
)
from sklearn.model_selection import ParameterGrid
from threadpoolctl import threadpool_limits
import sklearn


ROOT = Path(__file__).resolve().parent
# Lote original para quienes llaman a load_inputs() sin indicar una ruta.
DATA = ROOT.parent / 'simulacion_tensite' / 'datos'

# Este orden también se utiliza en los informes y la matriz de confusión.
CLASSES = [
    'saludable',
    'sombreado_parcial',
    'aumento_Rs',
    'disminucion_Rsh',
]
SEED = 20261102  # Hace reproducible la aleatoriedad de Random Forest.
REPRESENTATIONS = ('descriptores', 'curva', 'rp', 'gadf')
# RP y GADF usan como máximo 50 puntos. Una malla menor se usa directamente.
TRANSFORM_POINTS = 50
RP_TAU = 1


def representations(v, current, gref, temperature, include_transforms=False):
    """Devuelve las entradas de los modelos, con una curva por fila."""
    v = np.asarray(v, float)
    current = np.asarray(current, float)

    # Cada curva debe empezar en V=0 y terminar en I=0.
    assert v.shape == current.shape and v.ndim == 2 and v.shape[1] >= 2
    assert np.all(np.isfinite(v)) and np.all(np.isfinite(current))
    assert np.all(np.diff(v, axis=1) > 0) and np.allclose(v[:, 0], 0)
    assert np.allclose(current[:, -1], 0) and np.all(current >= 0)
    gref, temperature = np.asarray(gref, float), np.asarray(temperature, float)
    assert gref.shape == temperature.shape == (len(v),)
    assert np.all(np.isfinite(gref)) and np.all(gref > 0)
    assert np.all(np.isfinite(temperature))

    # La malla de tensión debe ser uniforme hasta el Voc de cada curva.
    assert np.allclose(
        v,
        v[:, -1, None] * np.linspace(0, 1, v.shape[1]),
        rtol=1e-7,
        atol=1e-8,
    )

    potencia = v * current
    punto_maxima_potencia = potencia.argmax(axis=1)
    fila_curva = np.arange(len(v))

    isc = current[:, 0]
    voc = v[:, -1]
    vmp = v[fila_curva, punto_maxima_potencia]
    imp = current[fila_curva, punto_maxima_potencia]
    pmp = potencia[fila_curva, punto_maxima_potencia]
    assert np.all(isc > 0) and np.all(voc > 0)

    factor_forma = pmp / (isc * voc)
    descriptores = np.column_stack([
        isc, voc, vmp, imp, pmp, factor_forma, gref, temperature,
    ])
    # Voc conserva la escala de tensión de la curva remuestreada.
    curva_directa = np.column_stack([current, voc, gref, temperature])
    features = {'descriptores': descriptores, 'curva': curva_directa}
    if include_transforms:
        features.update(transformed_representations(
            current, isc, voc, gref, temperature,
        ))
    return features


def transformed_representations(current, isc, voc, gref, temperature):
    """Convierte cada perfil en RP continuo y GADF, sin aprender del conjunto.

    RP: distancias euclídeas entre estados de dos valores separados por tau.
    GADF: sin(phi_i - phi_j), donde phi = arccos(u).
    Las matrices se aplanan por filas y se acompañan de Isc, Voc, Gref y T.
    """
    # Definiciones: pyts.readthedocs.io/en/stable/generated/pyts.image.RecurrencePlot.html
    # y pyts.readthedocs.io/en/stable/_modules/pyts/image/_gaf.html.
    transform_points = min(TRANSFORM_POINTS, current.shape[1])
    assert 1 <= RP_TAU < transform_points
    rp_size = transform_points - RP_TAU
    rp = np.empty((len(current), rp_size ** 2 + 4))
    gadf = np.empty((len(current), transform_points ** 2 + 4))
    original_grid = np.linspace(0, 1, current.shape[1])
    image_grid = np.linspace(0, 1, transform_points)

    for k, curve in enumerate(current):
        # RP y GADF usan una malla auxiliar en V/Voc.
        sampled = np.interp(image_grid, original_grid, curve)
        span = np.ptp(sampled)
        if span <= 0:
            raise ValueError('La curva debe variar para generar RP y GADF.')

        # La escala [-1, 1] se calcula por curva.
        u = 2 * (sampled - sampled.min()) / span - 1
        u = np.clip(u, -1, 1)

        # RP continuo: estado_i = (u_i, u_{i+tau}). No aplica un umbral binario.
        first = u[:-RP_TAU]
        second = u[RP_TAU:]
        distances = np.hypot(
            first[:, None] - first[None, :],
            second[:, None] - second[None, :],
        )
        rp[k, :-4] = distances.ravel(order='C')

        # Identidad trigonométrica equivalente a sin(phi_i - phi_j).
        # Evita calcular todos los ángulos y protege la raíz frente al redondeo.
        sine = np.sqrt(np.clip(1 - u ** 2, 0, 1))
        angular = sine[:, None] * u[None, :] - u[:, None] * sine[None, :]
        gadf[k, :-4] = angular.ravel(order='C')

    # La normalización cambia la escala de la corriente. Isc y Voc conservan
    # sus magnitudes físicas; Gref y T aportan el contexto ambiental.
    context = np.column_stack([isc, voc, gref, temperature])
    rp[:, -4:] = context
    gadf[:, -4:] = context
    return {'rp': rp, 'gadf': gadf}


def load_inputs(data=DATA, include_transforms=False, puntos_curva=256):
    """Lee los CSV, comprueba su correspondencia y respeta las particiones."""
    data = Path(data)
    # Ambos archivos se ordenan por ID para relacionar cada curva con su escenario.
    meta = (
        pd.read_csv(data / 'escenarios.csv')
        .sort_values('id')
        .reset_index(drop=True)
    )
    pts = pd.read_csv(data / 'curvas_256_puntos.csv').sort_values(['id', 'punto'])

    # El tamaño se obtiene del CSV: admite los lotes de 1200 y 2400 curvas.
    n = len(meta)
    assert n > 0 and meta.id.is_unique and len(pts) == n * 256
    assert set(meta.clase) == set(CLASSES)
    assert np.array_equal(
        pts.id.to_numpy(),
        np.repeat(meta.id.to_numpy(), 256),
    )
    assert np.array_equal(
        pts.punto.to_numpy(),
        np.tile(np.arange(1, 257), n),
    )

    # Las cuatro curvas de un grupo deben compartir partición.
    grupos = meta.groupby('grupo')
    assert grupos.particion.nunique().eq(1).all()
    assert grupos.size().eq(4).all()
    assert grupos.clase.nunique().eq(4).all()

    # Convierte las columnas del CSV en matrices: una fila de 256 puntos por curva.
    v = pts.tension_V.to_numpy().reshape(n, 256)
    current = pts.corriente_A.to_numpy().reshape(n, 256)
    assert np.allclose(
        (v * current).ravel(),
        pts.potencia_W.to_numpy(),
        atol=1e-8,
    )

    # Singfo registra Gref directamente. Los lotes Tensite la recuperan
    # de la subcadena con más irradiancia, que sigue iluminada.
    subcadenas = [nombre for nombre in ('G1', 'G2', 'G3') if nombre in meta]
    assert len(subcadenas) >= 2
    gref = meta[subcadenas].max(axis=1).to_numpy()
    if 'Gref' in meta:
        assert np.allclose(meta.Gref.to_numpy(), gref, rtol=1e-10, atol=1e-8)
        gref = meta.Gref.to_numpy()
    ambiente = meta.assign(Gref=gref).groupby('grupo')[['Gref', 'Tmod']]
    assert ambiente.nunique().eq(1).all().all()
    if puntos_curva != 256:
        v, current = remuestrear_brutas(data, meta.id.to_numpy(), v, current, puntos_curva)
    features = representations(
        v, current, gref, meta.Tmod.to_numpy(),
        include_transforms=include_transforms,
    )

    # El CSV ya indica la partición de cada curva.
    masks = {
        name: meta.particion.eq(name).to_numpy()
        for name in ['entrenamiento', 'validacion', 'prueba']
    }
    assert set(meta.particion) == set(masks)
    assert [sum(masks[k]) for k in masks] == [n * .6, n * .2, n * .2]
    for name, mask in masks.items():
        assert set(meta.loc[mask, 'clase']) == set(CLASSES)
        assert meta.loc[mask, 'clase'].value_counts().nunique() == 1

    return meta, features, masks


def remuestrear_brutas(data, ids, v256, i256, puntos):
    """Deriva una malla directamente de las muestras originales de MATLAB."""
    import h5py
    from analizar_puntos import referencia_original

    assert 2 <= puntos < v256.shape[1]
    v = np.empty((len(ids), puntos))
    current = np.empty_like(v)
    with h5py.File(data / 'curvas.mat', 'r') as archivo:
        completadas = archivo['completadas'][()].ravel()
        refs = archivo['brutas'][()].ravel()
        assert np.array_equal(ids, np.arange(1, len(ids) + 1))
        assert len(refs) == len(completadas) == len(ids) and completadas.all()
        for k, ref in enumerate(refs):
            raw = archivo[ref][()].T
            voltajes, corrientes = referencia_original(raw[:, 1], raw[:, 2])
            assert np.isclose(voltajes[-1], v256[k, -1], rtol=1e-7)
            assert np.allclose(
                np.interp(v256[k], voltajes, corrientes), i256[k],
                rtol=1e-7, atol=1e-8,
            )
            v[k] = np.linspace(0, voltajes[-1], puntos)
            current[k] = np.interp(v[k], voltajes, corrientes)
    return v, current


def specifications(representations_to_use=REPRESENTATIONS):
    """Entrega las configuraciones de los tres clasificadores, sin PCA."""
    for rep in representations_to_use:
        for family, grid in [
            ('SVM', {
                'C': [.1, 1, 10, 30, 100, 300, 1000],
                'gamma': ['scale', .01, .03, .1, .3],
            }),
            ('RandomForest', {
                'max_depth': [None, 8, 16],
                'min_samples_leaf': [1, 3],
                'max_features': ['sqrt', .75, 1.0],
            }),
            # p=1 usa distancia Manhattan y p=2 usa distancia euclídea.
            ('kNN', {
                'n_neighbors': [1, 3, 5, 9, 15],
                'weights': ['uniform', 'distance'],
                'p': [1, 2],
            }),
        ]:
            for params in ParameterGrid(grid):
                yield rep, family, params


def pipeline(family, params):
    """Une escalado y clasificador en un único objeto, sin PCA."""
    if family == 'SVM':
        model = SVC(kernel='rbf', **params)
    elif family == 'RandomForest':
        model = RandomForestClassifier(
            n_estimators=300,
            random_state=SEED,
            n_jobs=1,
            **params,
        )
    else:
        model = KNeighborsClassifier(metric='minkowski', n_jobs=1, **params)

    return Pipeline([
        ('escala', StandardScaler()),
        ('clasificador', model),
    ])


def main():
    """Ajusta y evalúa cada familia y representación por separado."""
    parser = argparse.ArgumentParser()
    parser.add_argument('--datos', type=Path, default=DATA.parent / 'datos_2400')
    parser.add_argument('--puntos-curva', type=int, choices=(40, 50, 256), default=256)
    parser.add_argument('--solo-preparar', action='store_true',
                        help='Comprueba y describe las entradas sin ajustar clasificadores.')
    parser.add_argument(
        '--representaciones', nargs='+', choices=REPRESENTATIONS,
        default=list(REPRESENTATIONS),
    )
    parser.add_argument(
        '--salida', type=Path,
        default=ROOT / 'resultados' / 'dataset_2400_rp_gadf',
    )
    args = parser.parse_args()
    data = args.datos.resolve()
    dest = args.salida.resolve()
    puntos = args.puntos_curva
    puntos_transformacion = min(TRANSFORM_POINTS, puntos)
    origen_malla = ('CSV de 256 puntos' if puntos == 256
                   else 'interpolación directa del barrido bruto recortado a Voc')

    # Cada experimento utiliza una carpeta propia. Los resultados anteriores
    # quedan conservados y una ejecución existente no se sobrescribe.
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit('La carpeta de resultados ya contiene una ejecucion.')
    # Las transformaciones se calculan solo si forman parte de esta ejecución.
    selected_reps = list(dict.fromkeys(args.representaciones))
    include_transforms = any(rep in ('rp', 'gadf') for rep in selected_reps)
    meta, X, masks = load_inputs(
        data, include_transforms=include_transforms, puntos_curva=puntos,
    )
    train = masks['entrenamiento']
    val = masks['validacion']
    test = masks['prueba']
    y = meta.clase.to_numpy()
    counts = {name: int(mask.sum()) for name, mask in masks.items()}
    dest.mkdir(parents=True, exist_ok=True)

    descriptor_names = [
        'Isc_A', 'Voc_V', 'Vmp_V', 'Imp_A',
        'Pmp_W', 'FF', 'Gref_Wm2', 'Tmod_C',
    ]
    feature_names = {
        'descriptores': descriptor_names,
        'curva': (
            [f'I_{j:03d}_A' for j in range(puntos)]
            + ['Voc_V', 'Gref_Wm2', 'Tmod_C']
        ),
        'rp': [
            f'RP_{i:02d}_{j:02d}'
            for i in range(puntos_transformacion - RP_TAU)
            for j in range(puntos_transformacion - RP_TAU)
        ] + ['Isc_A', 'Voc_V', 'Gref_Wm2', 'Tmod_C'],
        'gadf': [
            f'GADF_{i:02d}_{j:02d}'
            for i in range(puntos_transformacion)
            for j in range(puntos_transformacion)
        ] + ['Isc_A', 'Voc_V', 'Gref_Wm2', 'Tmod_C'],
    }
    rep_labels = {
        'descriptores': '8 características', 'curva': f'Curva de {puntos} puntos',
        'rp': 'RP continuo', 'gadf': 'GADF',
    }
    transform_config = dict(
        puntos=puntos_transformacion,
        malla=(f'Uniforme en V/Voc, con origen en {origen_malla}. '
               f'Se usan {puntos_transformacion} puntos para la transformación.'),
        normalizacion='Min-max por curva a [-1, 1].',
        rp_dimension=2,
        rp_tau=RP_TAU,
        rp_umbral=None,
        gadf='sin(phi_i - phi_j), con phi_i = arccos(u_i).',
        aplanado='Por filas (orden C).',
        contexto=['Isc_A', 'Voc_V', 'Gref_Wm2', 'Tmod_C'],
        PCA=False,
    )
    for rep in selected_reps:
        assert len(feature_names[rep]) == X[rep].shape[1]
        assert np.isfinite(X[rep]).all()

    # Identificadores y etiquetas se exportan para inspección, pero no son entradas.
    desc = pd.DataFrame(X['descriptores'], columns=descriptor_names)
    pd.concat(
        [meta[['id', 'grupo', 'clase', 'particion']], desc], axis=1,
    ).to_csv(dest / 'caracteristicas.csv', index=False)

    from analizar_puntos import sha

    archivos_entrada = ['escenarios.csv', 'curvas_256_puntos.csv']
    if puntos != 256:
        archivos_entrada.append('curvas.mat')
    hashes = {name: sha(data / name) for name in archivos_entrada}
    if args.solo_preparar:
        resumen_entradas = dict(
            estado='entradas_verificadas',
            datos=str(data),
            curvas=len(meta),
            grupos=int(meta.grupo.nunique()),
            particiones=counts,
            puntos=puntos,
            origen_malla=origen_malla,
            dimensiones={rep: X[rep].shape[1] for rep in selected_reps},
            transformaciones=transform_config if include_transforms else None,
            PCA=False,
            sha256=hashes,
        )
        (dest / 'entradas.json').write_text(
            json.dumps(resumen_entradas, indent=2, ensure_ascii=False) + '\n',
            encoding='utf-8',
        )
        print('ENTRADAS_VERIFICADAS', resumen_entradas['dimensiones'], flush=True)
        return
    # El historial permite identificar que una partición ya se ha utilizado.
    # Añadir representaciones no convierte ese mismo conjunto en una prueba nueva.
    prior_test = False
    for previous_file in [
        ROOT / 'resultados' / 'metricas.json',
        ROOT / 'resultados' / 'dataset_2400' / 'metricas.json',
    ]:
        if previous_file.exists():
            previous = json.loads(previous_file.read_text(encoding='utf-8'))
            prior_test = prior_test or (
                previous.get('estado') == 'completado'
                and previous.get('sha256', {}).get('curvas_256_puntos.csv')
                == hashes['curvas_256_puntos.csv']
            )
    protocol = dict(
        estado='entrenando',
        datos=str(data),
        curvas=len(meta),
        grupos=int(meta.grupo.nunique()),
        particiones=counts,
        puntos=puntos,
        origen_malla=origen_malla,
        representaciones=selected_reps,
        transformaciones=transform_config if include_transforms else None,
        prueba_previamente_observada=prior_test,
        PCA=False,
        semilla_modelos=SEED,
        criterio_seleccion=(
            'Por familia y representacion: mayor F1 macro de validacion, '
            'mayor exactitud y orden de candidato. Sin ganador global.'
        ),
        ajuste='Escalador y clasificador ajustados solo con entrenamiento.',
        limites=(
            'Curvas ideales del mismo simulador, sin ruido ni mediciones reales. '
            'La prueba queda observada al terminar esta ejecucion.'
        ),
        versiones={
            'python': platform.python_version(),
            'sklearn': sklearn.__version__,
            'numpy': np.__version__,
            'pandas': pd.__version__,
        },
        sha256=hashes,
        sha256_entrenar_py=sha(Path(__file__)),
    )
    (dest / 'metricas.json').write_text(
        json.dumps(protocol, indent=2, ensure_ascii=False), encoding='utf-8',
    )

    rows = []
    seleccionados = {}
    candidates = list(specifications(selected_reps))
    print(
        f'ENTRENAMIENTO: {len(candidates)} configuraciones; '
        f'{counts["entrenamiento"]} entrenamiento, '
        f'{counts["validacion"]} validacion y '
        f'{counts["prueba"]} prueba reservada.',
        flush=True,
    )

    clases_validacion = y[val]

    # La selección de parámetros usa el conjunto de validación.
    with threadpool_limits(limits=1):
        for num, (rep, family, params) in enumerate(candidates, 1):
            model = pipeline(family, params)
            inicio_ajuste = time.perf_counter()
            entradas_entrenamiento = X[rep][train]
            clases_entrenamiento = y[train]
            model.fit(entradas_entrenamiento, clases_entrenamiento)
            tiempo_ajuste = time.perf_counter() - inicio_ajuste

            entradas_validacion = X[rep][val]
            prediccion_validacion = model.predict(entradas_validacion)
            f1_validacion = f1_score(
                clases_validacion, prediccion_validacion, labels=CLASSES, average='macro',
            )
            exactitud_validacion = accuracy_score(clases_validacion, prediccion_validacion)
            row = dict(
                candidato=num,
                modelo=family,
                representacion=rep,
                PCA=False,
                parametros=json.dumps(params, sort_keys=True),
                dimensiones=int(X[rep].shape[1]),
                F1_macro_validacion=float(f1_validacion),
                exactitud_validacion=float(exactitud_validacion),
                aciertos_validacion=int(np.sum(clases_validacion == prediccion_validacion)),
                tiempo_ajuste_s=tiempo_ajuste,
            )
            rows.append(row)
            group = (family, rep)
            key = (-f1_validacion, -exactitud_validacion, num)
            mejor = seleccionados.get(group)
            if mejor is None or key < mejor['orden']:
                seleccionados[group] = {
                    'orden': key,
                    'ajuste': row,
                    'modelo': model,
                    'validacion': prediccion_validacion,
                }
            if num % 10 == 0 or num == len(candidates):
                print(
                    f'AJUSTE {num}/{len(candidates)}: {family}, {rep}',
                    flush=True,
                )

        pd.DataFrame(rows).to_csv(dest / 'ajuste_validacion.csv', index=False)

        # Guarda el mejor ajuste de cada clasificador y entrada antes de la prueba.
        bundles = {}
        for (family, rep), elegido in seleccionados.items():
            model = elegido['modelo']
            assert np.allclose(
                model.named_steps['escala'].mean_, X[rep][train].mean(axis=0),
            )
            name = family + '_' + rep
            bundles[name] = dict(
                pipeline=model,
                representacion=rep,
                features=feature_names[rep],
                clases=CLASSES,
                puntos=puntos,
                origen_malla=origen_malla,
                transformacion=transform_config if rep in ('rp', 'gadf') else None,
                seleccion=elegido['ajuste'],
                semilla=SEED,
                sklearn=sklearn.__version__,
                datos=str(data),
                sha256=hashes,
                dominio='Curvas I-V simuladas. Validación experimental pendiente.',
            )
        protocol['estado'] = 'seleccion_cerrada'
        protocol['selecciones_validacion'] = [
            elegido['ajuste'] for elegido in seleccionados.values()
        ]
        (dest / 'metricas.json').write_text(
            json.dumps(protocol, indent=2, ensure_ascii=False), encoding='utf-8',
        )
        joblib.dump(bundles, dest / 'modelos.joblib', compress=3)

        # Comprueba que los modelos guardados dan las mismas predicciones.
        restored = joblib.load(dest / 'modelos.joblib')
        for bundle in restored.values():
            rep = bundle['representacion']
            family = bundle['seleccion']['modelo']
            assert np.array_equal(
                bundle['pipeline'].predict(X[rep][val]),
                seleccionados[family, rep]['validacion'],
            )

        results = []
        predictions = []
        matrices = []
        truth = y[test]
        curvas_prueba = meta.loc[test, ['id', 'grupo']]
        for name, bundle in restored.items():
            rep = bundle['representacion']
            selection = bundle['seleccion']
            family = selection['modelo']
            t = time.perf_counter()
            pred = bundle['pipeline'].predict(X[rep][test])
            predict_time = time.perf_counter() - t
            cm = confusion_matrix(truth, pred, labels=CLASSES)
            result = dict(
                modelo=family,
                representacion=rep,
                parametros=selection['parametros'],
                F1_macro_validacion=selection['F1_macro_validacion'],
                exactitud_validacion=selection['exactitud_validacion'],
                exactitud_prueba=float(accuracy_score(truth, pred)),
                F1_macro_prueba=float(f1_score(
                    truth, pred, labels=CLASSES, average='macro',
                )),
                aciertos_prueba=int(np.sum(truth == pred)),
                total_prueba=counts['prueba'],
                falsas_alarmas_saludable=int(np.sum(
                    (truth == 'saludable') & (pred != 'saludable')
                )),
                tiempo_prediccion_s=predict_time,
                orden_clases=CLASSES,
                matriz_confusion=cm.tolist(),
                clasificacion=classification_report(
                    truth, pred, labels=CLASSES, output_dict=True, zero_division=0,
                ),
            )
            results.append(result)
            matrices.append((family, rep, cm))
            predictions.append(pd.DataFrame({
                'modelo': family,
                'representacion': rep,
                'id': curvas_prueba.id.to_numpy(),
                'grupo': curvas_prueba.grupo.to_numpy(),
                'real': truth,
                'predicha': pred,
                'correcta': truth == pred,
            }))
            print(
                f'PRUEBA {name}: {result["aciertos_prueba"]}/'
                f'{counts["prueba"]}; F1 macro={result["F1_macro_prueba"]:.6f}',
                flush=True,
            )

    # Guarda resultados individuales sin ordenarlos por rendimiento.
    summary_columns = [
        'modelo', 'representacion', 'parametros',
        'F1_macro_validacion', 'exactitud_validacion',
        'exactitud_prueba', 'F1_macro_prueba',
        'aciertos_prueba', 'total_prueba', 'falsas_alarmas_saludable',
    ]
    summary = pd.DataFrame(results, columns=summary_columns)
    summary.to_csv(dest / 'resumen.csv', index=False)
    pd.concat(predictions, ignore_index=True).to_csv(
        dest / 'predicciones_prueba.csv', index=False,
    )

    # Una matriz por configuración permite revisar los errores de cada modelo.
    fig, axes = plt.subplots(
        len(selected_reps), 3, figsize=(17, 5 * len(selected_reps)),
        layout='constrained', squeeze=False,
    )
    labels = ['Saludable', 'Sombreado', 'Aumento Rs', 'Disminución Rsh']
    for ax, (family, rep, cm) in zip(axes.ravel(), matrices):
        ConfusionMatrixDisplay(cm, display_labels=labels).plot(
            ax=ax, colorbar=False, cmap='Blues', xticks_rotation=25,
            values_format='d',
        )
        ax.set_title(f'{family} | {rep_labels[rep]}')
        ax.set_xlabel('Predicción')
        ax.set_ylabel('Condición real')
    fig.suptitle(f'Prueba final: {counts["prueba"]} curvas simuladas | sin PCA')
    fig.savefig(dest / 'evaluacion.png', dpi=160)
    plt.close(fig)

    # Verifica que los CSV de entrada permanecen intactos durante el experimento.
    assert hashes == {name: sha(data / name) for name in hashes}
    protocol['estado'] = 'completado'
    protocol['resultados'] = results
    (dest / 'metricas.json').write_text(
        json.dumps(protocol, indent=2, ensure_ascii=False), encoding='utf-8',
    )

    text = [
        f'# Evaluación con {len(meta)} curvas simuladas', '',
        f'El lote de {data} aporta {counts["entrenamiento"]} curvas de '
        f'entrenamiento, {counts["validacion"]} de validación y {counts["prueba"]} de prueba.', '',
        'La configuración se elige por F1 macro de validación para cada '
        'clasificador y representación. La prueba se hace con modelos ya fijados.', '',
        '| Modelo | Entrada | Exactitud en prueba | F1 macro en prueba | Aciertos |',
        '|---|---|---:|---:|---:|',
    ]
    for result in results:
        text.append(
            f'| {result["modelo"]} | {rep_labels[result["representacion"]]} | '
            f'{100 * result["exactitud_prueba"]:.4f}% | '
            f'{100 * result["F1_macro_prueba"]:.4f}% | '
            f'{result["aciertos_prueba"]}/{counts["prueba"]} |'
        )
    text += [
        '', 'Los parámetros y el protocolo están en `metricas.json`. '
        'Los clasificadores entrenados están en `modelos.joblib`.', '',
        'Las métricas corresponden a curvas ideales simuladas. '
        'Al finalizar, esta partición de prueba queda observada. '
        'Repetir la ejecución reproduce el mismo ensayo.', '',
        'Para repetir el ensayo en otra carpeta, ejecuta el siguiente comando.', '',
        f'    python entrenar.py --datos "{data}" --puntos-curva {puntos} '
        f'--representaciones {" ".join(selected_reps)} '
        '--salida resultados/reproduccion_2400_rp_gadf',
    ]
    if prior_test:
        text += ['', 'La partición de prueba se reutilizó de una ejecución anterior.']
    (dest / 'README.md').write_text('\n'.join(text) + '\n', encoding='utf-8')
    print('DIAGNOSTICO_COMPLETO', str(dest), flush=True)

if __name__ == '__main__':
    main()
