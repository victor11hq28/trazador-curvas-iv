"""Evalúa ruido en las 480 curvas de prueba con los cuatro SVM congelados.

No reentrena modelos, no aplica PCA y no genera simulaciones adicionales.
Las perturbaciones se aplican antes de reconstruir las representaciones.
"""

import entrenar as base

import argparse
import json
import time
from pathlib import Path

import h5py
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, recall_score, confusion_matrix
from threadpoolctl import threadpool_limits

from diagnosticar import (
    REPRESENTACIONES, INVALIDA, cargar_modelos, preparar_entradas, predecir,
    remuestrear as resample, sha,
)


DEST = base.ROOT / 'resultados' / 'robustez_2400_svm'
DATA = base.DATA.parent / 'datos_2400'
CLASSES = base.CLASSES

# Nombre, sigma de I/5.81 A, sigma de ganancia V, sigma relativa G y sigma T.
# Se mantienen los ocho niveles exploratorios del análisis anterior.
# Sigma indica desviación estándar, no un error máximo ni tolerancia del equipo.
LEVELS = [
    ('nominal', 0, 0, 0, 0),
    ('I_0p1pct', .001, 0, 0, 0),
    ('I_0p5pct', .005, 0, 0, 0),
    ('I_1pct', .01, 0, 0, 0),
    ('ambiente', 0, 0, .03, 1),
    ('combinado_bajo', .001, .002, .01, .5),
    ('combinado_medio', .005, .005, .03, 1),
    ('combinado_alto', .01, .01, .05, 2),
]


def score(y, pred):
    """Cuenta los rechazos como errores e incluye el diagnóstico sano/anómalo."""
    valida = pred != INVALIDA
    saludable = y == 'saludable'
    recall = recall_score(y, pred, labels=CLASSES, average=None, zero_division=0)
    resultado = dict(
        exactitud=float(accuracy_score(y, pred)),
        F1_macro=float(f1_score(
            y, pred, labels=CLASSES, average='macro', zero_division=0,
        )),
        aciertos=int(np.sum(y == pred)),
        invalidas=int(np.sum(~valida)),
        # Un rechazo saludable se informa por separado de una alarma de falla.
        falsas_alarmas=int(np.sum(saludable & valida & (pred != 'saludable'))),
        saludables_rechazadas=int(np.sum(saludable & ~valida)),
        exactitud_sano_anomalo=float(np.mean(
            ((pred == 'saludable') == saludable) & valida,
        )),
        sensibilidad_anomalia=float(np.sum(
            ~saludable & valida & (pred != 'saludable'),
        ) / np.sum(~saludable)),
    )
    resultado.update({f'recall_{c}': float(v) for c, v in zip(CLASSES, recall)})
    return resultado


def cargar_prueba(data, cantidad=480):
    """Lee exclusivamente las curvas brutas de prueba; no usa entrenamiento."""
    meta = pd.read_csv(data / 'escenarios.csv').sort_values('id')
    assert meta.groupby('grupo').particion.nunique().eq(1).all()
    prueba = meta[meta.particion == 'prueba'].reset_index(drop=True)
    assert len(prueba) == cantidad and prueba.clase.value_counts().eq(cantidad // len(CLASSES)).all()
    assert set(prueba.clase) == set(CLASSES)
    with h5py.File(data / 'curvas.mat', 'r') as archivo:
        assert archivo['completadas'][()].all()
        refs = archivo['brutas'][()].ravel()
        raw = [archivo[refs[k - 1]][()].T for k in prueba.id]
    assert all(a.ndim == 2 and a.shape[1] == 4 for a in raw)
    return prueba, raw


def protocolo(data, modelos, huellas, replicas, semilla):
    """Fija modelos, datos, errores y semillas antes de observar los resultados."""
    hashes = {nombre: sha(data / nombre) for nombre in (
        'escenarios.csv', 'curvas_256_puntos.csv', 'curvas.mat',
    )}
    for bundle in modelos.values():
        assert bundle['sha256'] == {
            nombre: hashes[nombre]
            for nombre in ('escenarios.csv', 'curvas_256_puntos.csv')
        }
    return dict(
        datos=str(data),
        modelos_sha256={str(path): digest for path, digest in huellas.items()},
        datos_sha256=hashes,
        codigo_sha256={nombre: sha(base.ROOT / nombre) for nombre in (
            'entrenar.py', 'diagnosticar.py', 'robustez.py',
        )},
        semilla=semilla,
        generador='numpy.default_rng(SeedSequence([semilla, indice_nivel, replica]))',
        replicas_ruido=replicas,
        poblacion='480 curvas de prueba; 120 por clase y 120 grupos ambientales.',
        representaciones=list(REPRESENTACIONES),
        modelos='Cuatro SVM y escaladores congelados, sin PCA ni reajuste.',
        niveles=[dict(
            nombre=n, sigma_I_fraccion_5p81A=i, sigma_ganancia_V=v,
            sigma_G_relativa=g, sigma_T_C=t,
        ) for n, i, v, g, t in LEVELS],
        perturbaciones=(
            'I: normal independiente por muestra cruda, sigma=fraccion*5.81 A. '
            'V: ganancia normal comun por curva, no ruido independiente de tension. '
            'G: error relativo normal por curva. T: error normal por curva en C. '
            'Se aplica la misma realizacion a las cuatro representaciones.'
        ),
        reconstruccion=(
            'Primer cruce I=0 e interpolacion lineal a 256 puntos, sin suavizado. '
            'Despues se calculan las cuatro entradas como en entrenamiento. '
            'Las curvas rechazadas cuentan como errores sobre las 480 originales.'
        ),
        limites=(
            'Amplitudes exploratorias, no tolerancias medidas. Se perturban '
            'muestras adaptativas de Simulink, no una adquisicion ADC caracterizada. '
            'Replicas correlacionadas de las mismas curvas; percentiles no son '
            'intervalos de confianza poblacional. Prueba previamente observada. '
            'No incluye offsets, cuantizacion ni correlacion temporal del ruido.'
        ),
        versiones=dict(
            python=base.platform.python_version(), numpy=np.__version__,
            sklearn=base.sklearn.__version__, pandas=pd.__version__,
            h5py=h5py.__version__,
        ),
    )


def evaluar(data, dest, modelos, protocolo_fijo):
    """Ejecuta las réplicas emparejadas y guarda predicciones y métricas."""
    if (dest / 'ruido_replicas.csv').exists():
        raise SystemExit('Ya hay una evaluación en esa carpeta; use otra salida.')
    meta, raw = cargar_prueba(data)
    n = len(meta)
    g = meta[['G1', 'G2', 'G3']].max(axis=1).to_numpy()
    t = meta.Tmod.to_numpy()
    y = meta.clase.to_numpy()
    orden = CLASSES + [INVALIDA]
    cms = {}
    filas = []
    primera_prediccion = True
    inicio = time.perf_counter()
    with threadpool_limits(limits=1):
        for indice, (nombre, si, sv, sg, st) in enumerate(LEVELS):
            acumuladas = {rep: np.zeros((5, 5), dtype=int) for rep in modelos}
            cantidad = 1 if nombre == 'nominal' else protocolo_fijo['replicas_ruido']
            for replica in range(1, cantidad + 1):
                # La semilla depende del nivel y réplica, no del orden de los SVM.
                rng = np.random.default_rng(np.random.SeedSequence([
                    protocolo_fijo['semilla'], indice, replica,
                ]))
                V, I, G, T = [], [], [], []
                for j, curva in enumerate(raw):
                    V.append(curva[:, 1] * (1 + rng.normal(0, sv)))
                    I.append(curva[:, 2] + rng.normal(0, si * 5.81, len(curva)))
                    G.append(g[j] * (1 + rng.normal(0, sg)))
                    T.append(t[j] + rng.normal(0, st))
                entradas, validas, errores = preparar_entradas(V, I, G, T)
                predicciones = predecir(entradas, validas, n, modelos)

                if nombre == 'nominal':
                    # Prueba de regresión: reconstruir no debe cambiar el resultado.
                    for carpeta in ('dataset_2400', 'dataset_2400_rp_gadf'):
                        previas = pd.read_csv(
                            base.ROOT / 'resultados' / carpeta / 'predicciones_prueba.csv',
                        )
                        for rep in previas.representacion.unique():
                            esperadas = previas[
                                (previas.modelo == 'SVM') & (previas.representacion == rep)
                            ].sort_values('id')
                            assert np.array_equal(esperadas.id, meta.id)
                            assert np.array_equal(esperadas.predicha, predicciones[rep])
                    assert not errores

                for rep, pred in predicciones.items():
                    filas.append(dict(
                        nivel=nombre, replica=replica, representacion=rep,
                        curvas=n, **score(y, pred),
                    ))
                    acumuladas[rep] += confusion_matrix(y, pred, labels=orden)
                    # Guarda todas las predicciones para poder auditar los resúmenes.
                    salida = pd.DataFrame(dict(
                        nivel=nombre, replica=replica, representacion=rep,
                        id=meta.id.to_numpy(), grupo=meta.grupo.to_numpy(),
                        real=y, predicha=pred,
                        motivo_rechazo=[errores.get(j, '') for j in range(n)],
                    ))
                    salida.to_csv(
                        dest / 'predicciones_ruido.csv', index=False,
                        mode='w' if primera_prediccion else 'a',
                        header=primera_prediccion,
                    )
                    primera_prediccion = False
                pd.DataFrame(filas).to_csv(dest / 'ruido_replicas.csv', index=False)
                estado = dict(
                    estado='evaluando', nivel=nombre, replica=replica,
                    replicas_nivel=cantidad, segundos=time.perf_counter() - inicio,
                )
                (dest / 'estado.json').write_text(json.dumps(estado), encoding='utf-8')
                if replica % 5 == 0 or replica == cantidad:
                    print(f'RUIDO {nombre}: {replica}/{cantidad}', flush=True)
            cms[nombre] = {rep: cm.tolist() for rep, cm in acumuladas.items()}

    frame = pd.DataFrame(filas)
    metricas = [c for c in frame.columns if c not in (
        'nivel', 'replica', 'representacion', 'curvas',
    )]
    resumen = []
    for nombre, *_ in LEVELS:
        for rep in REPRESENTACIONES:
            grupo = frame[(frame.nivel == nombre) & (frame.representacion == rep)]
            fila = dict(nivel=nombre, representacion=rep, replicas=len(grupo), curvas=n)
            for metrica in metricas:
                fila[metrica + '_media'] = float(grupo[metrica].mean())
                fila[metrica + '_p05'] = float(grupo[metrica].quantile(.05))
                fila[metrica + '_p95'] = float(grupo[metrica].quantile(.95))
            resumen.append(fila)
    pd.DataFrame(resumen).to_csv(dest / 'resumen.csv', index=False)
    resultado = dict(
        estado='completado', resumen=resumen,
        orden_clases=orden, confusiones_acumuladas=cms,
        tiempo_total_s=time.perf_counter() - inicio,
    )
    (dest / 'ruido.json').write_text(
        json.dumps(resultado, indent=2, ensure_ascii=False), encoding='utf-8',
    )
    dibujar(resumen, dest)
    return resultado


def dibujar(resumen, dest):
    """Grafica exactitud y F1 por representación con bandas entre réplicas."""
    fig, axes = base.plt.subplots(2, 2, figsize=(15, 10), layout='constrained')
    for ax, rep in zip(axes.ravel(), REPRESENTACIONES):
        filas = [r for r in resumen if r['representacion'] == rep]
        for metrica, etiqueta in (('exactitud', 'Exactitud'), ('F1_macro', 'F1 macro')):
            ax.plot(
                range(len(LEVELS)), [100 * r[metrica + '_media'] for r in filas],
                'o-', label=etiqueta,
            )
            ax.fill_between(
                range(len(LEVELS)), [100 * r[metrica + '_p05'] for r in filas],
                [100 * r[metrica + '_p95'] for r in filas], alpha=.15,
            )
        ax.set_xticks(range(len(LEVELS)), [r[0] for r in LEVELS], rotation=35, ha='right')
        ax.set_title('SVM | ' + rep)
        ax.set_ylim(0, 102)
        ax.set_ylabel('Porcentaje')
        ax.grid(alpha=.25)
        ax.legend()
    fig.suptitle('Errores simulados de medición | modelos sin reajustar')
    fig.savefig(dest / 'ruido.png', dpi=150)
    base.plt.close(fig)


def reportar(dest, protocolo_fijo, resultado=None):
    texto = [
        '# Robustez de los cuatro SVM sin PCA: lote de 2400 curvas', '',
        'Se evalúan exclusivamente las 480 curvas de prueba (120 por clase). '
        'Se mantienen los cuatro modelos y escaladores originales, sin '
        'entrenamiento ni modificaciones después de ver los errores.', '',
        'Se añade ruido antes del primer cruce I=0 y del remuestreo. '
        'Una realización se comparte entre las cuatro representaciones; '
        'las curvas inválidas cuentan como errores, sin reducir el denominador.', '',
        '## Perturbaciones', '',
        '| Nivel | Sigma I (mA) | Sigma ganancia V | Sigma G | Sigma T (C) |',
        '|---|---:|---:|---:|---:|',
    ]
    for nombre, si, sv, sg, st in LEVELS:
        texto.append(
            f'| {nombre} | {si * 5810:.2f} | {100 * sv:.2f}% | '
            f'{100 * sg:.1f}% | {st:g} |'
        )
    texto += [
        '', 'I: error normal independiente en cada muestra. V: una ganancia '
        'normal por curva. G: error relativo normal por curva. T: error normal '
        'por curva en grados Celsius. Las desviaciones estándar no son errores '
        'máximos ni tolerancias medidas del trazador.', '',
        f'Semilla base: {protocolo_fijo["semilla"]}. Nominal: una evaluación. '
        f'Cada nivel con perturbación: {protocolo_fijo["replicas_ruido"]} réplicas. '
        'Las semillas completas y las huellas de modelos, código y datos están '
        'en protocolo.json.', '',
    ]
    if resultado:
        texto += [
            '## Exactitud media en prueba', '',
            '| Nivel | 8 parámetros | Curva completa | RP | GADF |',
            '|---|---:|---:|---:|---:|',
        ]
        for nombre, *_ in LEVELS:
            filas = [r for r in resultado['resumen'] if r['nivel'] == nombre]
            texto.append('| ' + nombre + ' | ' + ' | '.join(
                f'{100 * r["exactitud_media"]:.2f}%' for r in filas
            ) + ' |')
        texto += [
            '', 'resumen.csv contiene F1 macro, sensibilidad por clase, '
            'detección sano/anómalo, rechazos y falsas alarmas, con medias '
            'y percentiles 5/95. ruido_replicas.csv conserva cada repetición. '
            'predicciones_ruido.csv permite recalcular las métricas. '
            'ruido.json contiene las matrices de confusión acumuladas.', '',
        ]
    texto += [
        '## Interpretación y límites', '',
        'Los percentiles describen variación por ruido sobre las mismas curvas; '
        'no son intervalos de confianza sobre paneles reales. Las réplicas '
        'no aumentan el número de curvas independientes. La prueba ya fue '
        'observada en estudios anteriores.', '',
        'Las amplitudes son supuestos exploratorios. Se perturban muestras '
        'adaptativas del solver, no una adquisición ADC caracterizada. '
        'No se modelan offsets, cuantización ni correlación temporal. '
        'G y T pueden salir del rango de entrenamiento por el error añadido.', '',
        'Se clasifica una de cuatro condiciones; la detección saludable/anómalo '
        'se informa como complemento. Los rechazos cuentan como errores en ambas '
        'exactitudes. Una curva saludable rechazada se cuenta aparte de una '
        'falsa alarma que asigna explícitamente una falla.', '',
        'La fase anterior de 400 simulaciones de parámetros queda fuera del '
        'flujo activo. Los resultados históricos y su código se conservan '
        'en resultados/robustez. No se utilizan para entrenar estos SVM.', '',
        'Una versión reentrenada o filtrada a partir de estos errores necesitaría '
        'evaluación final independiente. La validación con curvas reales, '
        'sensores calibrados y sesiones separadas sigue pendiente.', '',
        'Reproducción en una carpeta nueva:', '',
        '    python -B robustez.py --salida resultados/reproduccion_robustez_2400',
    ]
    (dest / 'README.md').write_text('\n'.join(texto) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fase', choices=('preparar', 'ruido'), default='ruido')
    parser.add_argument('--datos', type=Path, default=DATA)
    parser.add_argument('--salida', type=Path, default=DEST)
    parser.add_argument('--replicas', type=int, default=30)
    parser.add_argument('--semilla', type=int, default=20261104)
    args = parser.parse_args()
    if args.replicas < 1 or args.semilla < 0:
        parser.error('Se requieren réplicas positivas y semilla no negativa.')
    dest, data = args.salida.resolve(), args.datos.resolve()
    # Se comprueba antes de escribir el protocolo o el informe para no truncarlos.
    if (dest / 'ruido_replicas.csv').exists():
        raise SystemExit('Ya hay una evaluación en esa carpeta; use otra salida.')
    modelos, huellas = cargar_modelos()
    fijo = protocolo(data, modelos, huellas, args.replicas, args.semilla)
    path = dest / 'protocolo.json'
    if path.exists():
        if json.loads(path.read_text('utf-8')) != fijo:
            raise SystemExit('Cambió el protocolo; utilice una carpeta de salida nueva.')
    elif dest.exists() and any(dest.iterdir()):
        raise SystemExit('La salida contiene otros archivos; use una carpeta nueva.')
    dest.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(fijo, indent=2, ensure_ascii=False), encoding='utf-8')
    resultado = None
    reportar(dest, fijo)
    if args.fase == 'ruido':
        resultado = evaluar(data, dest, modelos, fijo)
        # Las huellas comprueban que no se alteraron ni modelos ni datos.
        assert all(sha(p) == digest for p, digest in huellas.items())
        assert all(sha(data / n) == digest for n, digest in fijo['datos_sha256'].items())
        reportar(dest, fijo, resultado)
        (dest / 'estado.json').write_text(
            json.dumps(dict(estado='completado', integridad_verificada=True)),
            encoding='utf-8',
        )
    print('ROBUSTEZ_' + args.fase.upper() + '_COMPLETA', dest, flush=True)


if __name__ == '__main__':
    main()
