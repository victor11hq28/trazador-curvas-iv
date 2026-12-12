"""Prueba en PC el mismo núcleo C que incluye el sketch del ESP32.

Necesita un compilador TinyCC para Windows, indicado con --cc.
Compara inferencia y reconstrucción sin llamar a fit ni escribir en el ESP32.
"""
from pathlib import Path
import sys
import argparse
import ctypes
import json
import subprocess

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'diagnostico_python'))
import entrenar as base
from diagnosticar import sha
import h5py
import joblib
import numpy as np
import pandas as pd

SKETCH = ROOT / 'firmware' / 'prueba_diagnostico_esp32'
TEMP = ROOT / 'tmp' / 'esp32_validacion'

WRAPPER = r'''
#include "procesamiento_svm.h"
#include "curvas_demo.h"
static TrabajoSvm trabajo;
__declspec(dllexport) int inferir(const float *x) {
    return predecirSvm(x, &trabajo, NULL, NULL, NULL);
}
__declspec(dllexport) int procesar(
    float *v, float *i, int n, float g, float t, float *x, float *metricas
) {
    float vv[256], ii[256];
    ResumenCurva resumen;
    const char *error;
    if (!prepararCurva(v, i, n, g, t, vv, ii, x, &resumen, &error)) return -99;
    metricas[0] = resumen.isc;
    metricas[1] = resumen.voc;
    metricas[2] = resumen.pmp;
    metricas[3] = resumen.ff;
    return inferir(x);
}
__declspec(dllexport) int demo(int indice, float *x, float *metricas) {
    const CurvaDemo *c = &CURVAS_DEMO[indice];
    float v[MAX_MUESTRAS_DEMO], i[MAX_MUESTRAS_DEMO];
    for (int k = 0; k < c->cantidad; ++k) {
        v[k] = c->tension[k];
        i[k] = c->corriente[k];
    }
    return procesar(v, i, c->cantidad, c->irradiancia, c->temperatura, x, metricas);
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cc', type=Path, required=True)
    args = parser.parse_args()
    TEMP.mkdir(parents=True, exist_ok=True)
    wrapper = TEMP / 'validacion_nativa.c'
    dll = TEMP / 'validacion_nativa.dll'
    wrapper.write_text(WRAPPER, encoding='utf-8')
    # El paquete TinyCC antiguo incluye inline x87 no soportado en Windows x64.
    # Solo en la PC se sustituyen esas cabeceras por las dos funciones usadas.
    # exp se redondea a float; el ESP32 utiliza su propia expf de newlib.
    host_headers = TEMP / 'cabeceras_host'
    host_headers.mkdir(exist_ok=True)
    (host_headers / 'math.h').write_text(
        'double exp(double);\nfloat expf(float);\nfloat fabsf(float);\n',
        encoding='ascii',
    )
    host_math = TEMP / 'matematica_host.c'
    host_math.write_text(
        '#include <math.h>\n'
        'float expf(float x) { return (float)exp((double)x); }\n'
        'float fabsf(float x) { return x < 0.0f ? -x : x; }\n',
        encoding='ascii',
    )
    command = [str(args.cc.resolve()), '-shared', '-I' + str(host_headers),
               '-I' + str(SKETCH), '-o', str(dll), str(wrapper), str(host_math)]
    subprocess.run(command, check=True)
    library = ctypes.CDLL(str(dll))
    array = np.ctypeslib.ndpointer(dtype=np.float32, flags='C_CONTIGUOUS')
    library.inferir.argtypes = [array]
    library.inferir.restype = ctypes.c_int
    library.procesar.argtypes = [
        array, array, ctypes.c_int, ctypes.c_float, ctypes.c_float, array, array,
    ]
    library.procesar.restype = ctypes.c_int
    library.demo.argtypes = [ctypes.c_int, array, array]
    library.demo.restype = ctypes.c_int

    model_path = base.ROOT / 'resultados/dataset_2400/modelos.joblib'
    before = sha(model_path)
    pipe = joblib.load(model_path)['SVM_curva']['pipeline']
    classes = pipe.named_steps['clasificador'].classes_
    data = base.DATA.parent / 'datos_2400'
    meta, features, masks = base.load_inputs(data)
    expected = pipe.predict(features['curva'])
    x32 = np.ascontiguousarray(features['curva'], dtype=np.float32)
    predicted = classes[np.array([library.inferir(row) for row in x32])]
    different = meta.loc[predicted != expected, 'id'].tolist()
    by_partition = {}
    for name, mask in masks.items():
        by_partition[name] = dict(
            curvas=int(mask.sum()),
            coincidencias_python=int(np.sum(predicted[mask] == expected[mask])),
            aciertos_clase_real=int(np.sum(predicted[mask] == meta.clase[mask])),
        )
    print('INFERENCIA_FLOAT32', json.dumps(by_partition), flush=True)

    # Prueba independiente del remuestreo: curva lineal con Voc=10 e Isc=5.
    x = np.zeros(259, dtype=np.float32)
    metrics = np.zeros(4, dtype=np.float32)
    v = np.array([0, 5, 10, 12], dtype=np.float32)
    i = np.array([5, 2.5, 0, -1], dtype=np.float32)
    assert library.procesar(v.copy(), i.copy(), 4, 800, 25, x, metrics) >= 0
    assert np.allclose(metrics[:2], [5, 10])
    assert abs(float(metrics[2]) - 12.5) < .001
    assert abs(float(metrics[3]) - .25) < .0001
    for bad_v, bad_i in [
        (v + 1, i), (v[::-1].copy(), i), (v, np.ones(4, dtype=np.float32)),
        (np.array([0, np.nan, 10, 12], dtype=np.float32), i),
    ]:
        assert library.procesar(bad_v.copy(), bad_i.copy(), 4, 800, 25, x, metrics) == -99

    # También prueba los barridos BRUTOS de todas las curvas de prueba.
    raw_results = []
    with h5py.File(data / 'curvas.mat', 'r') as f:
        refs = f['brutas'][()].ravel()
        for k in np.flatnonzero(masks['prueba']):
            ident = int(meta.id.iloc[k])
            raw = f[refs[ident - 1]][()].T
            vv = np.ascontiguousarray(raw[:, 1], dtype=np.float32)
            ii = np.ascontiguousarray(raw[:, 2], dtype=np.float32)
            g = float(meta.loc[k, ['G1', 'G2', 'G3']].max())
            t = float(meta.Tmod.iloc[k])
            result = library.procesar(vv, ii, len(vv), g, t, x, metrics)
            assert result >= 0, ident
            raw_results.append(dict(
                id=ident, real=meta.clase.iloc[k], referencia_python=expected[k],
                prediccion_c=classes[result],
                max_error_entradas=float(np.max(np.abs(x - features['curva'][k]))),
            ))
    raw_frame = pd.DataFrame(raw_results)
    print('BARRIDOS_BRUTOS', int(raw_frame.prediccion_c.eq(raw_frame.referencia_python).sum()),
          '/', len(raw_frame), flush=True)
    demos = []
    exported = json.loads((SKETCH / 'exportacion.json').read_text('utf-8'))
    for index, e in enumerate(exported['ejemplos']):
        result = library.demo(index, x, metrics)
        assert result >= 0
        demos.append(dict(
            id=e['id'], prediccion_c=classes[result],
            referencia_python=e['clase_python'],
            Isc_A=float(metrics[0]), Voc_V=float(metrics[1]), Pmp_W=float(metrics[2]),
        ))
    assert all(d['prediccion_c'] == d['referencia_python'] for d in demos)
    assert before == sha(model_path)
    result = dict(
        estado='completado',
        alcance='Codigo C ejecutado en PC; no mide todavia latencia ni RAM en ESP32.',
        matematica_nativa=(
            'exp de Windows redondeada a float32; el target usa expf de newlib. '
            'La equivalencia final debe comprobarse tambien en la placa.'
        ),
        comparacion_por_particion=by_partition,
        ids_diferentes_inferencia_float32=different,
        barridos_brutos_prueba=dict(
            curvas=len(raw_frame),
            coincidencias_python=int(raw_frame.prediccion_c.eq(raw_frame.referencia_python).sum()),
            aciertos=int(raw_frame.prediccion_c.eq(raw_frame.real).sum()),
            ids_diferentes=raw_frame.loc[
                raw_frame.prediccion_c != raw_frame.referencia_python, 'id',
            ].tolist(),
        ),
        demos=demos,
        prueba_curva_lineal_y_rechazos=True,
        modelo_original_intacto=True,
        compilador_nativo=str(args.cc.resolve()),
        compilador_nativo_sha256=sha(args.cc),
        codigo_sha256={name: sha(SKETCH / name) for name in (
            'modelo_svm.h', 'curvas_demo.h', 'procesamiento_svm.h',
            'prueba_diagnostico_esp32.ino',
        )},
    )
    raw_frame.to_csv(SKETCH / 'validacion_barridos.csv', index=False)
    (SKETCH / 'validacion_float32.json').write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8',
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if different or result['barridos_brutos_prueba']['ids_diferentes']:
        raise SystemExit('Hay diferencias numericas; revisar antes de cargar en la placa.')


if __name__ == '__main__':
    main()
