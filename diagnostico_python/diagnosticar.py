"""Clasifica curvas externas con los cuatro SVM guardados, sin entrenarlos.

CSV de entrada: id, tension_V, corriente_A, Gref_Wm2 y Tmod_C.
Las filas de cada id deben seguir el barrido de tensión creciente desde V=0.
La irradiancia y temperatura se repiten, constantes, en las filas de una curva.
"""

# Configura primero las bibliotecas numéricas y reutiliza las representaciones.
import entrenar as base

import argparse
import hashlib
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits


REPRESENTACIONES = base.REPRESENTATIONS
INVALIDA = 'curva_invalida'
COLUMNAS = ('id', 'tension_V', 'corriente_A', 'Gref_Wm2', 'Tmod_C')


def sha(path):
    """Huella del archivo para comprobar que los modelos no se modifican."""
    digest = hashlib.sha256()
    with Path(path).open('rb') as archivo:
        for bloque in iter(lambda: archivo.read(1024 * 1024), b''):
            digest.update(bloque)
    return digest.hexdigest()


def cargar_modelos(resultados=base.ROOT / 'resultados'):
    """Carga exclusivamente los SVM sin PCA del lote de 2400 curvas."""
    modelos = {}
    huellas = {}
    for carpeta in ('dataset_2400', 'dataset_2400_rp_gadf'):
        path = Path(resultados) / carpeta / 'modelos.joblib'
        huellas[path] = sha(path)
        bundles = joblib.load(path)
        for bundle in bundles.values():
            if bundle['seleccion']['modelo'] != 'SVM':
                continue
            rep = bundle['representacion']
            modelo = bundle['pipeline']
            if 'pca' in modelo.named_steps:
                raise ValueError('Esta versión utiliza exclusivamente SVM sin PCA.')
            if rep in modelos or bundle['clases'] != base.CLASSES:
                raise ValueError('Modelos duplicados o clases incompatibles.')
            modelos[rep] = bundle
    if set(modelos) != set(REPRESENTACIONES):
        raise ValueError('Falta alguno de los cuatro SVM esperados.')
    return {rep: modelos[rep] for rep in REPRESENTACIONES}, huellas


def remuestrear(v, corriente, puntos=256):
    """Corta en el primer cruce I=0 e interpola en una malla uniforme."""
    v = np.asarray(v, dtype=float)
    corriente = np.asarray(corriente, dtype=float)
    if v.ndim != 1 or v.shape != corriente.shape or len(v) < 3:
        raise ValueError('Se requieren al menos tres pares de tensión y corriente.')
    if not np.isfinite(v).all() or not np.isfinite(corriente).all():
        raise ValueError('Hay tensión o corriente no finita.')
    if not np.isclose(v[0], 0, rtol=0, atol=1e-8):
        raise ValueError('Falta el inicio del barrido en V=0; no se extrapola Isc.')
    if np.any(v < -1e-8) or np.any(np.diff(v) < -1e-9):
        raise ValueError('La tensión debe ser no negativa y creciente.')
    if corriente[0] <= 0:
        raise ValueError('La corriente de cortocircuito no es positiva.')
    cruces = np.flatnonzero(corriente <= 0)
    if not len(cruces) or cruces[0] == 0:
        raise ValueError('El barrido no alcanza un cruce de I=0 válido.')
    q = cruces[0]
    fraccion = corriente[q - 1] / (corriente[q - 1] - corriente[q])
    voc = v[q - 1] + fraccion * (v[q] - v[q - 1])
    if voc <= 0:
        raise ValueError('La tensión de circuito abierto no es positiva.')

    # La elección de la primera muestra en voltajes repetidos coincide con MATLAB.
    vv = np.r_[v[:q], voc]
    ii = np.r_[corriente[:q], 0.]
    vv, indices = np.unique(vv, return_index=True)
    grid = np.linspace(0, voc, puntos)
    return grid, np.interp(grid, vv, ii[indices])


def preparar_entradas(voltajes, corrientes, irradiancias, temperaturas,
                     errores_previos=None, *, puntos=256, incluir_transformaciones=True):
    """Reconstruye las entradas solicitadas y conserva los motivos de rechazo."""
    n = len(voltajes)
    if not all(len(a) == n for a in (corrientes, irradiancias, temperaturas)):
        raise ValueError('Las listas de mediciones tienen diferentes tamaños.')
    errores = dict(errores_previos or {})
    validas = []
    V, I, G, T = [], [], [], []
    for j in range(n):
        if j in errores:
            continue
        try:
            g, t = float(irradiancias[j]), float(temperaturas[j])
            if not np.isfinite(g) or g <= 0:
                raise ValueError('La irradiancia debe ser finita y positiva.')
            if not np.isfinite(t) or t <= -273.15:
                raise ValueError('La temperatura en grados Celsius no es válida.')
            v, i = remuestrear(voltajes[j], corrientes[j], puntos=puntos)
            V.append(v)
            I.append(i)
            G.append(g)
            T.append(t)
            validas.append(j)
        except (ValueError, TypeError) as error:
            errores[j] = str(error)
    entradas = {}
    if validas:
        entradas = base.representations(
            np.array(V), np.array(I), G, T, include_transforms=incluir_transformaciones,
        )
    return entradas, validas, errores


def predecir(entradas, validas, cantidad, modelos):
    """Usa predict en los modelos congelados; los rechazos conservan su etiqueta."""
    predicciones = {}
    for rep, bundle in modelos.items():
        pred = np.full(cantidad, INVALIDA, dtype='U32')
        if validas:
            pred[validas] = bundle['pipeline'].predict(entradas[rep])
        predicciones[rep] = pred
    return predicciones


def diagnosticar_archivo(entrada, modelos):
    """Lee un CSV con una o varias curvas y devuelve una fila por curva y SVM."""
    frame = pd.read_csv(entrada)
    faltan = set(COLUMNAS) - set(frame.columns)
    if faltan:
        raise ValueError('Faltan columnas: ' + ', '.join(sorted(faltan)))
    if frame.empty or frame.id.isna().any():
        raise ValueError('El archivo está vacío o contiene identificadores vacíos.')
    ids, V, I, G, T = [], [], [], [], []
    errores = {}
    for j, (identificador, curva) in enumerate(frame.groupby('id', sort=False)):
        curva = curva.copy()
        for columna in COLUMNAS[1:]:
            curva[columna] = pd.to_numeric(curva[columna], errors='coerce')
        ids.append(identificador)
        V.append(curva.tension_V.to_numpy())
        I.append(curva.corriente_A.to_numpy())
        g, t = curva.Gref_Wm2.to_numpy(), curva.Tmod_C.to_numpy()
        G.append(g[0])
        T.append(t[0])
        if not np.isfinite(g).all() or not np.isfinite(t).all():
            errores[j] = 'Hay irradiancia o temperatura no finita.'
        elif not np.allclose(g, g[0]) or not np.allclose(t, t[0]):
            errores[j] = 'Irradiancia y temperatura deben ser constantes por curva.'
    entradas, validas, errores = preparar_entradas(V, I, G, T, errores)
    predicciones = predecir(entradas, validas, len(ids), modelos)
    filas = []
    for j, identificador in enumerate(ids):
        # Es una advertencia de dominio, no una corrección ni un rechazo automático.
        fuera = not (400 <= G[j] <= 1000 and 15 <= T[j] <= 55)
        for rep in REPRESENTACIONES:
            filas.append(dict(
                id=identificador,
                representacion=rep,
                diagnostico=predicciones[rep][j],
                estado='rechazada' if j in errores else 'clasificada',
                motivo=errores.get(j, ''),
                ambiente_fuera_rango_entrenamiento=fuera,
                origen_modelo='simulacion_ideal_sin_validacion_experimental',
            ))
    return pd.DataFrame(filas)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--entrada', type=Path, required=True)
    parser.add_argument('--salida', type=Path, required=True)
    args = parser.parse_args()
    if args.salida.exists():
        raise SystemExit('La salida ya existe; elija otro nombre para conservarla.')
    modelos, huellas = cargar_modelos()
    with threadpool_limits(limits=1):
        resultado = diagnosticar_archivo(args.entrada, modelos)
    assert all(sha(path) == digest for path, digest in huellas.items())
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    resultado.to_csv(args.salida, index=False)
    print(resultado.to_string(index=False))
    print('DIAGNOSTICO_GUARDADO', args.salida.resolve())


if __name__ == '__main__':
    main()
