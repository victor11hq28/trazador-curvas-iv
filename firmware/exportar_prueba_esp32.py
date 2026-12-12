"""Exporta el SVM existente y cuatro barridos; no vuelve a entrenar."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'diagnostico_python'))
import entrenar as base
from diagnosticar import sha

import json
import h5py
import joblib
import numpy as np

DEST = ROOT / 'firmware' / 'prueba_diagnostico_esp32'
DATA = ROOT / 'simulacion_tensite' / 'datos_2400'
MODEL = base.ROOT / 'resultados' / 'dataset_2400' / 'modelos.joblib'


def literal(numero):
    """Nueve cifras significativas permiten reconstruir el mismo float32."""
    valor = np.float32(numero)
    assert np.isfinite(valor)
    texto = format(float(valor), '.9g')
    if '.' not in texto and 'e' not in texto:
        texto += '.0'
    return texto + 'f'


def arreglo(nombre, valores):
    """Genera matrices constantes: el enlazador del ESP32 las coloca en flash."""
    a = np.asarray(valores, dtype=np.float32)
    dimensiones = ''.join(f'[{d}]' for d in a.shape)
    lineas = [f'static const float {nombre}{dimensiones} = {{']
    filas = a if a.ndim == 2 else [a]
    for fila in filas:
        if a.ndim == 2:
            lineas.append('    {')
        for inicio in range(0, len(fila), 8):
            lineas.append('        ' + ', '.join(
                literal(v) for v in fila[inicio:inicio + 8]
            ) + ',')
        if a.ndim == 2:
            lineas.append('    },')
    return '\n'.join(lineas + ['};', ''])


def guardar(nombre, texto):
    path = DEST / nombre
    if path.exists() and path.read_text('utf-8') != texto:
        raise RuntimeError(f'{path} ya existe con otro contenido; no se sobrescribe.')
    path.write_text(texto, encoding='utf-8')


def main():
    antes = sha(MODEL)
    bundle = joblib.load(MODEL)['SVM_curva']
    pipe = bundle['pipeline']
    svm = pipe.named_steps['clasificador']
    scaler = pipe.named_steps['escala']
    assert svm.kernel == 'rbf' and not svm.break_ties
    assert len(svm.classes_) == 4 and svm.n_features_in_ == 259
    assert np.all(scaler.scale_ > 0)
    meta, entradas, _ = base.load_inputs(DATA)
    assert bundle['sha256'] == {
        name: sha(DATA / name) for name in bundle['sha256']
    }
    clases = list(svm.classes_)
    DEST.mkdir(parents=True, exist_ok=True)
    modelo = [
        '/* Generado desde el SVM original: no editar manualmente estos numeros. */',
        '#ifndef MODELO_SVM_H', '#define MODELO_SVM_H', '#include <stdint.h>',
        '#define MODELO_ENTRADAS 259',
        f'#define MODELO_SOPORTES {len(svm.support_vectors_)}',
        '#define MODELO_CLASES_N 4',
        'static const char *const MODELO_CLASES[4] = {'
        + ', '.join(json.dumps(c) for c in clases) + '};',
        'static const uint16_t MODELO_POR_CLASE[4] = {'
        + ', '.join(str(v) for v in svm.n_support_) + '};',
        'static const float MODELO_GAMMA = ' + literal(svm._gamma) + ';',
    ]
    for nombre, valores in [
        ('MODELO_MEDIA', scaler.mean_), ('MODELO_ESCALA', scaler.scale_),
        ('MODELO_VECTORES', svm.support_vectors_),
        ('MODELO_COEF', svm.dual_coef_), ('MODELO_INTERCEPTO', svm.intercept_),
    ]:
        modelo.append(arreglo(nombre, valores))
    modelo += ['#endif', '']
    guardar('modelo_svm.h', '\n'.join(modelo))

    # Se utilizan los cuatro primeros casos de prueba, sin elegir por sus aciertos.
    ids = [1, 2, 3, 4]
    ejemplos = []
    demo = ['/* Barridos originales de Simulink; NO son mediciones del ESP32. */',
            '#ifndef CURVAS_DEMO_H', '#define CURVAS_DEMO_H', '#include <stdint.h>']
    with h5py.File(DATA / 'curvas.mat', 'r') as archivo:
        refs = archivo['brutas'][()].ravel()
        for ident in ids:
            fila = meta[meta.id == ident].iloc[0]
            assert fila.particion == 'prueba'
            raw = archivo[refs[ident - 1]][()].T
            indice = int(meta.index[meta.id == ident][0])
            pred = pipe.predict(entradas['curva'][indice:indice + 1])[0]
            ejemplos.append(dict(
                id=ident, muestras=len(raw),
                irradiancia=float(max(fila.G1, fila.G2, fila.G3)),
                temperatura=float(fila.Tmod), clase_real=fila.clase,
                clase_python=pred, indice_python=clases.index(pred),
            ))
            demo.append(arreglo(f'DEMO_V_{ident}', raw[:, 1]))
            demo.append(arreglo(f'DEMO_I_{ident}', raw[:, 2]))
    demo += [
        f'#define MAX_MUESTRAS_DEMO {max(e["muestras"] for e in ejemplos)}',
        '#define CANTIDAD_DEMOS 4',
        'typedef struct {',
        '    uint16_t id, cantidad;',
        '    const float *tension, *corriente;',
        '    float irradiancia, temperatura;',
        '    const char *claseReal;',
        '    uint8_t clasePython;',
        '} CurvaDemo;',
        'static const CurvaDemo CURVAS_DEMO[CANTIDAD_DEMOS] = {',
    ]
    for e in ejemplos:
        demo.append(
            f'    {{{e["id"]}, {e["muestras"]}, DEMO_V_{e["id"]}, '
            f'DEMO_I_{e["id"]}, {literal(e["irradiancia"])}, '
            f'{literal(e["temperatura"])}, {json.dumps(e["clase_real"])}, '
            f'{e["indice_python"]}}},'
        )
    demo += ['};', '#endif', '']
    guardar('curvas_demo.h', '\n'.join(demo))
    assert sha(MODEL) == antes
    manifest = dict(
        modelo='SVM RBF, curva completa, sin PCA', modelo_original_sha256=antes,
        datos_sha256=bundle['sha256'], entradas=259,
        vectores_soporte=len(svm.support_vectors_), clases=clases,
        precision='float32; debe verificarse contra Python antes de usar',
        ejemplos=ejemplos,
        parametros_numericos_bytes=sum(a.size * 4 for a in (
            scaler.mean_, scaler.scale_, svm.support_vectors_,
            svm.dual_coef_, svm.intercept_,
        )) + svm.n_support_.size * 2 + 4,
        cabeceras_sha256={name: sha(DEST / name) for name in (
            'modelo_svm.h', 'curvas_demo.h',
        )},
        origen='Simulacion ideal Tensite; no prueba experimental.',
    )
    guardar('exportacion.json', json.dumps(manifest, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
