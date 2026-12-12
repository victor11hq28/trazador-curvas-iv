"""Exporta el SVM Singfo a float32 y verifica en PC el mismo código del ESP32."""

import argparse
import ctypes
import json
from pathlib import Path
import subprocess

from exportar_prueba_esp32 import ROOT, arreglo, literal, base, sha
from comparar_resoluciones import DATOS
from evaluar_prueba_singfo import SALIDA as PRUEBA, escribir_json
import h5py
import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits


DEST = ROOT / 'firmware' / 'prueba_singfo_esp32'
TEMP = ROOT / 'tmp' / 'singfo_esp32'
WRAPPER = r'''
#include "procesamiento_svm.h"
static TrabajoSvm trabajo;
__declspec(dllexport) int inferir(const float *x) {
    return predecirSvm(x, &trabajo, NULL, NULL, NULL);
}
__declspec(dllexport) int procesar(
    float *v, float *i, int n, float g, float t, float *x
) {
    float vv[PUNTOS_CURVA], ii[PUNTOS_CURVA];
    ResumenCurva resumen;
    const char *error;
    if (!prepararCurva(v, i, n, g, t, vv, ii, x, &resumen, &error)) return -99;
    return inferir(x);
}
'''


def escribir_cabecera(nombre, lineas):
    texto = '\n'.join(lineas + ['#endif', ''])
    archivo = DEST / nombre
    if archivo.exists() and archivo.read_text(encoding='utf-8') != texto:
        raise ValueError(f'La cabecera {nombre} ya contiene otra exportación.')
    archivo.write_text(texto, encoding='utf-8')


def vector_entero(tipo, nombre, valores):
    return (f'static const {tipo} {nombre}[{len(valores)}] = {{'
            + ', '.join(str(int(x)) for x in valores) + '};')


def exportar_modelo(pipe, hash_modelo):
    svm, scaler = pipe.named_steps['clasificador'], pipe.named_steps['escala']
    assert svm.kernel == 'rbf' and not svm.break_ties and svm.n_features_in_ == 43
    assert len(svm.classes_) == 4 and np.all(scaler.scale_ > 0)
    clases = list(svm.classes_)
    arrays = [
        ('MODELO_MEDIA', scaler.mean_), ('MODELO_ESCALA', scaler.scale_),
        ('MODELO_VECTORES', svm.support_vectors_), ('MODELO_COEF', svm.dual_coef_),
        ('MODELO_INTERCEPTO', svm.intercept_),
    ]
    lineas = [
        '/* Exportación del SVM congelado del Singfo. */',
        '#ifndef MODELO_SVM_H', '#define MODELO_SVM_H', '#include <stdint.h>',
        '#define MODELO_PUNTOS_CURVA 40', '#define MODELO_ENTRADAS 43',
        f'#define MODELO_SOPORTES {len(svm.support_vectors_)}',
        '#define MODELO_CLASES_N 4', f'#define MODELO_SHA_CORTO "{hash_modelo[:12]}"',
        'static const char *const MODELO_CLASES[4] = {'
        + ', '.join(json.dumps(c) for c in clases) + '};',
        vector_entero('uint16_t', 'MODELO_POR_CLASE', svm.n_support_),
        'static const float MODELO_GAMMA = ' + literal(svm._gamma) + ';',
    ]
    lineas.extend(arreglo(n, a) for n, a in arrays)
    escribir_cabecera('modelo_svm.h', lineas)
    bytes_parametros = sum(a.size * 4 for _, a in arrays) + 2 * len(clases) + 4
    return clases, len(svm.support_vectors_), bytes_parametros


def exportar_entradas(x, prueba, clases):
    escribir_cabecera('entradas_prueba.h', [
        '#ifndef ENTRADAS_PRUEBA_H', '#define ENTRADAS_PRUEBA_H', '#include <stdint.h>',
        f'#define CANTIDAD_ENTRADAS_PRUEBA {len(prueba)}',
        vector_entero('uint16_t', 'IDS_PRUEBA', prueba.id),
        vector_entero('uint8_t', 'CLASES_PYTHON', [clases.index(c) for c in prueba.SVM]),
        arreglo('ENTRADAS_PRUEBA', x),
    ])


def exportar_barridos(meta, prueba, clases):
    # Usar el primer grupo de prueba completo, elegido por ID.
    casos = prueba[prueba.grupo == prueba.grupo.iloc[0]]
    assert len(casos) == 4 and set(casos.clase) == set(clases)
    ejemplos = []
    lineas = ['#ifndef CURVAS_DEMO_H', '#define CURVAS_DEMO_H', '#include <stdint.h>']
    with h5py.File(DATOS / 'curvas.mat', 'r') as f:
        refs = f['brutas'][()].ravel()
        for c in casos.itertuples(index=False):
            raw = f[refs[c.id-1]][()].T
            fila = meta.loc[c.id-1]
            assert fila.id == c.id and len(raw) < 65536
            ejemplos.append(dict(
                id=c.id, muestras=len(raw), irradiancia=fila.Gref, temperatura=fila.Tmod,
                clase_real=c.clase, clase_python=c.SVM,
            ))
            lineas += [arreglo(f'DEMO_V_{c.id}', raw[:, 1]), arreglo(f'DEMO_I_{c.id}', raw[:, 2])]
    lineas += [
        f'#define MAX_MUESTRAS_DEMO {max(e["muestras"] for e in ejemplos)}',
        f'#define CANTIDAD_DEMOS {len(ejemplos)}',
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
        n = e['id']
        g, t = (literal(e[k]) for k in ('irradiancia', 'temperatura'))
        real = json.dumps(e['clase_real'])
        python = clases.index(e['clase_python'])
        lineas.append(f'    {{{n}, {e["muestras"]}, DEMO_V_{n}, DEMO_I_{n}, {g}, {t}, {real}, {python}}},')
    escribir_cabecera('curvas_demo.h', lineas + ['};'])
    return ejemplos


def validar_host(cc, meta, x, esperadas, test, clases):
    TEMP.mkdir(parents=True, exist_ok=True)
    hdr = TEMP / 'math.h'
    wrapper, dll, matematica = [TEMP / n for n in ('prueba.c', 'prueba.dll', 'matematica_host.c')]
    # El TinyCC de Windows usa exp(double) para el equivalente local de expf.
    hdr.write_text('double exp(double);\nfloat expf(float);\nfloat fabsf(float);\n', encoding='ascii')
    matematica.write_text(
        '#include <math.h>\nfloat expf(float x) { return (float)exp((double)x); }\n'
        'float fabsf(float x) { return x < 0.0f ? -x : x; }\n', encoding='ascii',
    )
    wrapper.write_text(WRAPPER, encoding='ascii')
    subprocess.run([str(cc.resolve()), '-shared', '-I'+str(TEMP), '-I'+str(DEST),
                    '-o', str(dll), str(wrapper), str(matematica)], check=True)
    lib = ctypes.CDLL(str(dll))
    arr = np.ctypeslib.ndpointer(dtype=np.float32, flags='C_CONTIGUOUS')
    lib.inferir.argtypes, lib.inferir.restype = [arr], ctypes.c_int
    lib.procesar.argtypes = [arr, arr, ctypes.c_int, ctypes.c_float, ctypes.c_float, arr]
    lib.procesar.restype = ctypes.c_int
    indices = np.array([lib.inferir(v) for v in x])
    assert np.all((0 <= indices) & (indices < len(clases)))
    assert np.array_equal(np.array(clases)[indices], esperadas)

    filas = []
    salida = np.empty(43, dtype=np.float32)
    with h5py.File(DATOS / 'curvas.mat', 'r') as f:
        refs = f['brutas'][()].ravel()
        for k in np.flatnonzero(test):
            e = meta.iloc[k]
            raw = f[refs[e.id-1]][()].T
            v = np.ascontiguousarray(raw[:, 1], dtype=np.float32)
            i = np.ascontiguousarray(raw[:, 2], dtype=np.float32)
            idx = lib.procesar(v, i, len(v), e.Gref, e.Tmod, salida)
            assert 0 <= idx < len(clases) and clases[idx] == esperadas[k], e.id
            filas.append(dict(id=e.id, real=e.clase, Python=esperadas[k], C=clases[idx],
                              error_maximo_entrada=float(np.max(np.abs(salida-x[k])))))
    pd.DataFrame(filas).to_csv(DEST / 'validacion_barridos_pc.csv', index=False)
    return dict(entradas_concordantes=len(indices), barridos_concordantes=len(filas),
                error_maximo_entrada=max(f['error_maximo_entrada'] for f in filas))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cc', type=Path, required=True)
    args = parser.parse_args()
    protocolo = json.loads((PRUEBA / 'protocolo.json').read_text(encoding='utf-8'))
    info = protocolo['modelos']['SVM']
    archivo = Path(info['archivo'])
    assert sha(archivo) == info['sha256']
    hashes = {n: sha(DATOS / n) for n in protocolo['datos_sha256']}
    assert hashes == protocolo['datos_sha256']
    bundle = joblib.load(archivo)['curva']
    assert bundle['puntos'] == 40 and bundle['sha256'] == hashes
    pipe = bundle['pipeline']
    meta, entradas, masks = base.load_inputs(DATOS, puntos_curva=40)
    test = masks['prueba']
    x = np.ascontiguousarray(entradas['curva'], dtype=np.float32)
    with threadpool_limits(limits=1):
        esperadas = pipe.predict(entradas['curva'])
    ruta_prueba = PRUEBA / 'predicciones_prueba.csv'
    assert sha(ruta_prueba) == protocolo['predicciones_sha256']
    prueba = pd.read_csv(ruta_prueba)
    assert len(prueba) == 240 and np.array_equal(prueba.id, meta.loc[test, 'id'])
    assert np.array_equal(prueba.SVM, esperadas[test])

    clases, soportes, bytes_modelo = exportar_modelo(pipe, info['sha256'])
    exportar_entradas(x[test], prueba, clases)
    ejemplos = exportar_barridos(meta, prueba, clases)
    verificacion = validar_host(args.cc, meta, x, esperadas, test, clases)
    assert sha(archivo) == info['sha256']
    manifest = dict(
        modelo='Singfo SFM85W, SVM RBF, sin PCA', puntos=40, entradas=43, soportes=soportes,
        formato='float32', bytes_parametros=bytes_modelo, clases=clases,
        modelo_original_sha256=info['sha256'], datos_sha256=hashes, ejemplos=ejemplos,
        prueba_pc=verificacion,
        fuentes_sha256={n: sha(DEST / n) for n in (
            'modelo_svm.h', 'curvas_demo.h', 'entradas_prueba.h',
            'procesamiento_svm.h', 'prueba_singfo_esp32.ino',
        )},
    )
    escribir_json(DEST / 'exportacion.json', manifest)
    print(soportes, 'soportes;', bytes_modelo, 'bytes de parametros;', verificacion, flush=True)


if __name__ == '__main__':
    main()
