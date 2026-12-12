"""Aplica ruido a los mismos barridos antes de compararlos con SVM y MLP."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import entrenar as base
from analizar_puntos import sha
from comparar_resoluciones import DATOS
from diagnosticar import INVALIDA, preparar_entradas
from evaluar_prueba_singfo import SALIDA as PRUEBA, escribir_json
from robustez import LEVELS, cargar_prueba, score
import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix
from threadpoolctl import threadpool_limits


SALIDA = base.ROOT / 'resultados' / 'singfo_robustez_40'
SEMILLA = 20261129
REPLICAS = 30
ORDEN = base.CLASSES + [INVALIDA]


def cargar_finalistas(data):
    prueba = json.loads((PRUEBA / 'protocolo.json').read_text(encoding='utf-8'))
    assert prueba['estado'] == 'prueba_completada'
    datos_sha = {n: sha(data / n) for n in prueba['datos_sha256']}
    assert datos_sha == prueba['datos_sha256']
    ruta_pred = PRUEBA / 'predicciones_prueba.csv'
    assert sha(ruta_pred) == prueba['predicciones_sha256']

    modelos = {}
    for nombre, info in prueba['modelos'].items():
        archivo = Path(info['archivo'])
        assert sha(archivo) == info['sha256']
        bundle = joblib.load(archivo)
        if nombre == 'SVM':
            bundle = bundle['curva']
        assert bundle['puntos'] == 40 and bundle['representacion'] == 'curva'
        assert bundle['clases'] == base.CLASSES and bundle['sha256'] == datos_sha
        modelo = bundle['pipeline']
        assert modelo.n_features_in_ == 43 and 'pca' not in modelo.named_steps
        modelos[nombre] = modelo
    assert set(modelos) == {'SVM', 'MLP'}
    return prueba, modelos, pd.read_csv(ruta_pred)


def perturbar(raw, g, t, isc, nivel, replica, indice):
    _, si, sv, sg, st = nivel
    if indice == 0:
        return [x[:, 1] for x in raw], [x[:, 2] for x in raw], g, t
    rng = np.random.default_rng(np.random.SeedSequence([SEMILLA, indice, replica]))
    v, i, g_n, t_n = [], [], [], []
    for j, curva in enumerate(raw):
        v.append(curva[:, 1] * (1 + rng.normal(0, sv)))
        i.append(curva[:, 2] + rng.normal(0, si * isc, len(curva)))
        g_n.append(g[j] * (1 + rng.normal(0, sg)))
        t_n.append(t[j] + rng.normal(0, st))
    return v, i, g_n, t_n


def evaluar_niveles(meta, raw, modelos, previas, isc, dest):
    g, t, y = meta.Gref.to_numpy(), meta.Tmod.to_numpy(), meta.clase.to_numpy()
    filas, parejas, predicciones = [], [], []
    confusiones = {}
    with threadpool_limits(limits=1):
        for indice, nivel in enumerate(LEVELS):
            nombre = nivel[0]
            acumuladas = {m: np.zeros((len(ORDEN), len(ORDEN)), dtype=int) for m in modelos}
            replicas = 1 if indice == 0 else REPLICAS
            for replica in range(1, replicas + 1):
                senales = perturbar(raw, g, t, isc, nivel, replica, indice)
                entradas, validas, errores = preparar_entradas(
                    *senales, puntos=40, incluir_transformaciones=False,
                )
                salida = {}
                for m, modelo in modelos.items():
                    pred = np.full(len(y), INVALIDA, dtype='U32')
                    if validas:
                        pred[validas] = modelo.predict(entradas['curva'])
                    if indice == 0:
                        assert not errores and np.array_equal(pred, previas[m])
                    salida[m] = pred
                    met = score(y, pred)
                    filas.append(dict(
                        nivel=nombre, replica=replica, modelo=m, curvas=len(y),
                        falsas_alarmas_pct=100 * met['falsas_alarmas'] / np.sum(y == 'saludable'),
                        **met,
                    ))
                    acumuladas[m] += confusion_matrix(y, pred, labels=ORDEN)

                svm, mlp = salida['SVM'] == y, salida['MLP'] == y
                parejas.append(dict(
                    nivel=nombre, replica=replica,
                    diferencia_exactitud_MLP_menos_SVM_pp=100 * (mlp.mean() - svm.mean()),
                    solo_svm=int(np.sum(svm & ~mlp)), solo_mlp=int(np.sum(mlp & ~svm)),
                    ambos=int(np.sum(svm & mlp)),
                ))
                predicciones.append(meta[['id', 'grupo', 'clase']].assign(
                    nivel=nombre, replica=replica, SVM=salida['SVM'], MLP=salida['MLP'],
                    motivo_rechazo=[errores.get(j, '') for j in range(len(y))],
                ))
            confusiones[nombre] = {m: cm.tolist() for m, cm in acumuladas.items()}
            print(f'{nombre}: {replicas} replicas comprobadas', flush=True)

    frame = pd.DataFrame(filas)
    pred = pd.concat(predicciones, ignore_index=True)
    assert len(frame) == len(modelos) * (1 + (len(LEVELS) - 1) * REPLICAS)
    assert len(pred) * len(modelos) == len(frame) * len(y)
    assert not pred.duplicated(['nivel', 'replica', 'id']).any()
    frame.to_csv(dest / 'metricas_replicas.csv', index=False)
    pred.to_csv(dest / 'predicciones_pareadas.csv', index=False)
    pd.DataFrame(parejas).to_csv(dest / 'diferencias_replicas.csv', index=False)
    return frame, confusiones


def resumir(frame):
    columnas = [c for c in frame if c not in ('nivel', 'replica', 'modelo', 'curvas')]
    filas = []
    for nivel, *_ in LEVELS:
        for modelo in ('SVM', 'MLP'):
            grupo = frame[(frame.nivel == nivel) & (frame.modelo == modelo)]
            fila = dict(nivel=nivel, modelo=modelo, replicas=len(grupo))
            for metrica in columnas:
                valores = grupo[metrica]
                fila[metrica + '_media'] = valores.mean()
                fila[metrica + '_p05'] = valores.quantile(.05)
                fila[metrica + '_p95'] = valores.quantile(.95)
            filas.append(fila)
    return pd.DataFrame(filas)


def graficar(resumen, dest):
    grupos = [
        (['nominal', 'I_0p1pct', 'I_0p5pct', 'I_1pct'],
         ['0', '5,33', '26,65', '53,3'], 'Ruido de corriente', 'Desviación estándar (mA)'),
        (['nominal', 'ambiente', 'combinado_bajo', 'combinado_medio', 'combinado_alto'],
         ['Nominal', 'Ambiente', 'Bajo', 'Medio', 'Alto'],
         'Perturbaciones de medición', 'Escenario'),
    ]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True, layout='constrained')
    for ax, (niveles, nombres, titulo, xlabel) in zip(axes, grupos):
        x = np.arange(len(niveles))
        for modelo, color, marcador in [('SVM', 'tab:blue', 'o'), ('MLP', 'tab:orange', 's')]:
            datos = resumen[resumen.modelo == modelo].set_index('nivel').loc[niveles]
            ax.plot(x, 100 * datos.exactitud_media, marker=marcador, color=color, label=modelo)
            ax.fill_between(x, 100 * datos.exactitud_p05, 100 * datos.exactitud_p95,
                            color=color, alpha=.14)
        ax.set_xticks(x, nombres)
        ax.set(title=titulo, xlabel=xlabel, ylim=(0, 102))
        ax.grid(axis='y', alpha=.25)
    axes[0].set_ylabel('Exactitud (%)')
    axes[0].legend(loc='lower left')
    fig.suptitle('Singfo SFM85W · Curva directa de 40 puntos · Media y percentiles 5–95')
    fig.savefig(dest / 'exactitud_ruido.png', dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--datos', type=Path, default=DATOS)
    parser.add_argument('--salida', type=Path, default=SALIDA)
    args = parser.parse_args()
    data, dest = args.datos.resolve(), args.salida.resolve()
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit('La carpeta de salida ya contiene resultados.')
    prueba, modelos, previas = cargar_finalistas(data)
    meta, raw = cargar_prueba(data, cantidad=240)
    assert np.array_equal(meta.id, previas.id)
    assert np.array_equal(meta.clase, previas.clase)
    assert meta.id.tolist() == prueba['ids_prueba'] and meta.grupo.nunique() == 60
    panel = json.loads((data.parent / 'panel_y_protocolo.json').read_text(encoding='utf-8'))
    isc = panel['nominales']['Isc_A']
    assert isc == 5.33
    protocolo = dict(
        estado='evaluando', datos=str(data), curvas=len(meta), grupos=60, puntos=40,
        modelos=prueba['modelos'], datos_sha256=prueba['datos_sha256'],
        protocolo_prueba_sha256=sha(PRUEBA / 'protocolo.json'),
        semilla=SEMILLA, replicas_por_nivel=REPLICAS, Isc_referencia_A=isc, PCA=False,
        niveles=[
            dict(nivel=n, sigma_I_A=i*isc, sigma_V_relativa=v,
                 sigma_G_relativa=g, sigma_T_C=t, replicas=1 if n == 'nominal' else REPLICAS)
            for n, i, v, g, t in LEVELS
        ],
        metodo='Error normal independiente por muestra de I. Ganancia de V y '
               'de G más error aditivo de T por curva. Misma realización para ambos '
               'modelos. Se recorta al primer I=0 y se interpola a 40 puntos.',
        alcance='Perturbaciones simuladas sobre las curvas de prueba ya observadas. '
                'Los percentiles describen las réplicas. Los niveles son hipótesis '
                'exploratorias de medición.',
    )
    dest.mkdir(parents=True, exist_ok=True)
    escribir_json(dest / 'protocolo.json', protocolo)
    inicio = perf_counter()
    frame, cms = evaluar_niveles(meta, raw, modelos, previas, isc, dest)
    resumen = resumir(frame)
    resumen.to_csv(dest / 'resumen.csv', index=False)
    escribir_json(dest / 'matrices_confusion.json', dict(orden=ORDEN, matrices=cms))
    graficar(resumen, dest)
    assert all(sha(data / n) == h for n, h in protocolo['datos_sha256'].items())
    assert all(sha(info['archivo']) == info['sha256'] for info in protocolo['modelos'].values())
    protocolo.update(
        estado='completado', segundos=perf_counter()-inicio,
        filas_predicciones=len(frame)*len(meta)//len(modelos),
        huellas_salidas={nombre: sha(dest / nombre) for nombre in (
            'metricas_replicas.csv', 'predicciones_pareadas.csv', 'diferencias_replicas.csv',
            'resumen.csv', 'matrices_confusion.json', 'exactitud_ruido.png',
        )},
    )
    escribir_json(dest / 'protocolo.json', protocolo)


if __name__ == '__main__':
    main()
