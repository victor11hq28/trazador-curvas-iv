"""Estudia el error de área al reducir cada curva simulada a N puntos.

Referencia: muestras brutas de MATLAB, cortadas en el primer cruce de I=0.
Se comparan interpolación directa a N puntos y el camino previo por 256 puntos.
No entrena, no clasifica y no modifica el firmware ni los datos originales.
"""

from pathlib import Path
import os
import tempfile

os.environ.setdefault('MPLCONFIGDIR', str(Path(tempfile.gettempdir()) / 'tensite_matplotlib'))

import argparse
from datetime import datetime, timezone
import hashlib
import json
import time

import h5py
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / 'simulacion_tensite' / 'datos_2400'
PUNTOS = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 128, 160, 200, 256]
CLASES = ['saludable', 'sombreado_parcial', 'aumento_Rs', 'disminucion_Rsh']
NOMBRES = ['Saludable', 'Sombreado parcial', 'Aumento Rs', 'Disminución Rsh']


def sha(path):
    """Huella del archivo sin cargarlo entero en memoria."""
    digest = hashlib.sha256()
    with Path(path).open('rb') as archivo:
        for bloque in iter(lambda: archivo.read(1024 * 1024), b''):
            digest.update(bloque)
    return digest.hexdigest()


def referencia_original(v, corriente):
    """Conserva los puntos brutos positivos y añade el extremo (Voc, 0)."""
    v, corriente = np.asarray(v, float), np.asarray(corriente, float)
    if v.ndim != 1 or v.shape != corriente.shape or len(v) < 3:
        raise ValueError('La curva requiere al menos tres pares V/I.')
    if not np.isfinite(v).all() or not np.isfinite(corriente).all():
        raise ValueError('Hay valores no finitos.')
    if abs(v[0]) > 1e-8 or np.any(np.diff(v) < -1e-8) or corriente[0] <= 0:
        raise ValueError('El barrido debe crecer desde V=0 con Isc positiva.')
    cruces = np.flatnonzero(corriente <= 0)
    if not len(cruces) or cruces[0] == 0:
        raise ValueError('La curva no alcanza un cruce de corriente por cero.')
    q = cruces[0]
    f = corriente[q - 1] / (corriente[q - 1] - corriente[q])
    voc = v[q - 1] + f * (v[q] - v[q - 1])
    voltajes = np.r_[v[:q], voc]
    valores = np.r_[corriente[:q], 0.]
    voltajes, indices = np.unique(voltajes, return_index=True)
    valores = valores[indices]
    if len(voltajes) < 2 or voc <= 0 or valores[-1] != 0:
        raise ValueError('No se pudo reconstruir un extremo Voc válido.')
    return voltajes, valores


def integral_absoluta_lineal(x, diferencia):
    """Integra exactamente |diferencia| cuando es lineal entre los nodos.

    Cuando cambia de signo dentro de un segmento hay dos triángulos.
    Integrar solo los valores absolutos de los extremos sobreestimaría el área.
    """
    x, diferencia = np.asarray(x, float), np.asarray(diferencia, float)
    dx = np.diff(x)
    if x.shape != diferencia.shape or len(x) < 2 or np.any(dx <= 0):
        raise ValueError('La malla de integración no es válida.')
    a, b = diferencia[:-1], diferencia[1:]
    aa, bb = np.abs(a), np.abs(b)
    areas = .5 * dx * (aa + bb)
    cruza = a * b < 0
    areas[cruza] = (
        .5 * dx[cruza] * (aa[cruza] ** 2 + bb[cruza] ** 2)
        / (aa[cruza] + bb[cruza])
    )
    return float(areas.sum())


def medir_areas(v_original, i_original, v_n, i_n):
    """Compara las dos poligonales sobre el mismo dominio de tensión."""
    if not (np.isclose(v_original[0], v_n[0]) and
            np.isclose(v_original[-1], v_n[-1])):
        raise ValueError('Las curvas deben cubrir el mismo dominio.')
    area_original = float(np.trapezoid(i_original, v_original))
    if area_original <= 0:
        raise ValueError('El área de referencia debe ser positiva.')

    # La unión de ambos conjuntos de nodos conserva todos los cambios de pendiente.
    malla = np.union1d(v_original, v_n)
    diferencia = (
        np.interp(malla, v_original, i_original)
        - np.interp(malla, v_n, i_n)
    )
    area_error = integral_absoluta_lineal(malla, diferencia)
    area_n = float(np.trapezoid(i_n, v_n))
    cambio = 100 * (area_n - area_original) / area_original
    error = 100 * area_error / area_original
    assert error + 1e-10 >= abs(cambio)
    return area_original, area_n, area_error, error, cambio


def verificar_geometria():
    """Casos analíticos que comprueban cancelaciones y cambios de signo."""
    # Dos rectas que se cruzan: el cambio neto es cero, pero el error de área no.
    a = medir_areas(np.array([0., 1.]), np.array([0., 1.]),
                    np.array([0., 1.]), np.array([1., 0.]))
    assert np.allclose(a, [.5, .5, .5, 100., 0.])
    # Una recta se reconstruye exactamente con sus dos extremos.
    a = medir_areas(np.array([0., 2., 7., 10.]), np.array([5., 4., 1.5, 0.]),
                    np.array([0., 10.]), np.array([5., 0.]))
    assert np.allclose(a, [25., 25., 0., 0., 0.])
    # Curva con quiebre conocido: referencia=.75, aproximación=.5, error=.25.
    a = medir_areas(np.array([0., .5, 1.]), np.array([1., 1., 0.]),
                    np.array([0., 1.]), np.array([1., 0.]))
    assert np.allclose(a, [.75, .5, .25, 100 / 3, -100 / 3])
    b = medir_areas(np.array([0., 1., 2.]), np.array([3., 3., 0.]),
                    np.array([0., 2.]), np.array([3., 0.]))
    assert np.allclose(a[3:], b[3:])


def resumir(frame, columnas):
    """Distribuciones descriptivas; no son intervalos de confianza poblacional."""
    filas = []
    for clave, grupo in frame.groupby(columnas, sort=True):
        if not isinstance(clave, tuple):
            clave = (clave,)
        fila = dict(zip(columnas, clave))
        e = grupo.error_area_pct
        peor = grupo.loc[e.idxmax()]
        fila.update(
            curvas=len(grupo), error_media_pct=float(e.mean()),
            error_desviacion_pct=float(e.std(ddof=1)),
            error_mediana_pct=float(e.median()),
            error_p05_pct=float(e.quantile(.05)),
            error_p95_pct=float(e.quantile(.95)),
            error_maximo_pct=float(e.max()), id_peor=int(peor.id),
            clase_peor=peor.clase,
            cambio_area_firmado_media_pct=float(grupo.cambio_area_firmado_pct.mean()),
            error_via_256_media_pct=float(grupo.error_area_via_256_pct.mean()),
            error_via_256_p95_pct=float(grupo.error_area_via_256_pct.quantile(.95)),
            error_via_256_maximo_pct=float(grupo.error_area_via_256_pct.max()),
        )
        for umbral in (.5, .75, 1., 2.):
            nombre = str(umbral).replace('.', 'p')
            fila['curvas_error_hasta_' + nombre + '_pct'] = int((e <= umbral).sum())
        filas.append(fila)
    return pd.DataFrame(filas)


def graficar(frame, resumen, por_clase, peores, dest):
    """Gráficas del conjunto y ejemplos de las mayores desviaciones a 50 puntos."""
    with plt.rc_context({'font.size': 10}):
        fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), layout='constrained')
        corto = resumen[resumen.puntos <= 100]
        axes[0].plot(corto.puntos, corto.error_media_pct, 'o-', label='Media directa')
        axes[0].fill_between(
            corto.puntos,
            np.maximum(0, corto.error_media_pct - corto.error_desviacion_pct),
            corto.error_media_pct + corto.error_desviacion_pct,
            alpha=.2, label='Media ± desviación estándar',
        )
        axes[0].plot(corto.puntos, corto.error_via_256_media_pct, 's--',
                     label='Media pasando por 256')
        axes[0].set_title('Error de área: zona de 10 a 100 puntos')
        axes[0].legend(fontsize=8)
        for metrica, nombre in [
            ('error_media_pct', 'Media'), ('error_p95_pct', 'Percentil 95'),
            ('error_maximo_pct', 'Máximo'),
        ]:
            axes[1].plot(resumen.puntos, resumen[metrica], 'o-', label=nombre)
        axes[1].set_yscale('log')
        axes[1].set_title('Error directo hasta 256 puntos (escala logarítmica)')
        axes[1].legend()
        for ax in axes:
            ax.set_xlabel('Cantidad de puntos N')
            ax.set_ylabel('Error de área (%)')
            ax.grid(alpha=.25)
        fig.savefig(dest / 'error_area_vs_puntos.png', dpi=180)
        plt.close(fig)

        fig, ax = plt.subplots(figsize=(8, 4.8), layout='constrained')
        for clase, nombre in zip(CLASES, NOMBRES):
            parte = por_clase[por_clase.clase == clase]
            ax.plot(parte.puntos, parte.error_media_pct, 'o-', label=nombre)
        ax.set(xlabel='Cantidad de puntos N', ylabel='Error de área medio (%)',
               title='Error directo por condición simulada')
        ax.legend()
        ax.grid(alpha=.25)
        fig.savefig(dest / 'error_area_por_clase.png', dpi=180)
        plt.close(fig)

        if not peores:
            return
        fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout='constrained')
        for ax, clase, nombre in zip(axes.ravel(), CLASES, NOMBRES):
            item = peores[clase]
            v, i, v_n, i_n = item['curvas']
            ax.plot(v, i, color='black', linewidth=1.5, label='Referencia bruta')
            ax.plot(v_n, i_n, 'o--', markersize=3, color='tab:orange',
                    label='50 puntos, interpolación lineal')
            malla = np.union1d(v, v_n)
            ax.fill_between(malla, np.interp(malla, v, i), np.interp(malla, v_n, i_n),
                            color='tab:orange', alpha=.3)
            ax.set_title(f'{nombre}: ID {item["id"]}; error={item["error"]:.4f}%')
            ax.set(xlabel='Tensión (V)', ylabel='Corriente (A)')
            ax.grid(alpha=.2)
            ax.legend(fontsize=8)
        fig.suptitle('Mayor error a 50 puntos de cada clase; no son curvas promedio')
        fig.savefig(dest / 'peores_curvas_50_puntos.png', dpi=180)
        plt.close(fig)

        fig, ax = plt.subplots(figsize=(9, 4.8), layout='constrained')
        subset = frame[frame.puntos == 50]
        ax.boxplot([subset[subset.clase == c].error_area_pct for c in CLASES],
                   tick_labels=NOMBRES, showfliers=True)
        ax.set(ylabel='Error de área (%)',
               title=f'Distribución a 50 puntos: {len(subset)//len(CLASES)} curvas por clase')
        ax.grid(axis='y', alpha=.25)
        fig.savefig(dest / 'distribucion_50_puntos.png', dpi=180)
        plt.close(fig)


def escribir_informe(dest, resumen, por_clase, protocolo):
    texto = [
        f'# Estudio de puntos y error de área en {protocolo["curvas"]} curvas', '',
        f'Conjunto simulado: {protocolo["datos"]}', '',
        'Referencia: señales brutas de Simulink, desde V=0 hasta el primer '
        'cruce I=0 interpolado. Se usa la poligonal lineal de esas muestras, '
        'no la versión de 256 puntos como referencia original.', '',
        '## Métricas', '',
        'E_area = 100 * integral(|I_original(V) - I_N(V)| dV) '
        '/ integral(I_original(V) dV).', '',
        'La integración es exacta para las dos poligonales: se incluyen todos '
        'sus nodos y los cambios de signo de la diferencia dentro de cada '
        'segmento. No se resta únicamente el área total de ambas curvas, '
        'porque eso permitiría cancelar errores de signo opuesto.', '',
        'También se guarda el cambio firmado del área: '
        '100 * (A_N - A_original) / A_original. Un signo negativo indica '
        'menor área total; uno positivo, mayor. El error geométrico es siempre '
        'no negativo. Estos porcentajes no son pérdidas de energía medidas '
        'ni cambios de exactitud del clasificador.', '',
        '## Resumen del remuestreo directo', '',
        '| N | Media (%) | Desviación (%) | P95 (%) | Máximo (%) | ID del máximo |',
        '|---:|---:|---:|---:|---:|---:|',
    ]
    for r in resumen.itertuples():
        texto.append(
            f'| {r.puntos} | {r.error_media_pct:.6f} | '
            f'{r.error_desviacion_pct:.6f} | {r.error_p95_pct:.6f} | '
            f'{r.error_maximo_pct:.6f} | {r.id_peor} |'
        )
    if 50 in resumen.puntos.values:
        texto += ['', '## Detalle a 50 puntos', '',
                  '| Clase | Curvas | Media (%) | P95 (%) | Máximo (%) | ID peor |',
                  '|---|---:|---:|---:|---:|---:|']
        for r in por_clase[por_clase.puntos == 50].itertuples():
            texto.append(
                f'| {r.clase} | {r.curvas} | {r.error_media_pct:.6f} | '
                f'{r.error_p95_pct:.6f} | {r.error_maximo_pct:.6f} | {r.id_peor} |'
            )
    texto += [
        '', '## Archivos y alcance', '',
        '- `error_por_curva.csv`: cada curva y cada N; áreas original y '
        'remuestreada, error absoluto, cambio firmado y camino por 256 puntos.',
        '- `resumen.csv`: distribución global y cantidades bajo umbrales descriptivos.',
        '- `resumen_por_clase.csv`: resultados separados por las cuatro clases.',
        '- `resumen_por_particion.csv`: entrenamiento, validación y prueba separados.',
        '- `protocolo.json`: método, versiones, conteos y huellas de integridad.', '',
        'Se comparan dos caminos con la misma referencia bruta: original -> N '
        'y original -> 256 -> N. Los resultados de la segunda ruta permiten '
        'cuantificar la interpolación auxiliar usada actualmente por RP/GADF. '
        'No se suman porcentajes de ambas etapas.', '',
        'Las muestras originales fuera de 0..Voc, incluidas las corrientes '
        'negativas posteriores al cruce, no forman parte del área fotovoltaica '
        'analizada. El original es una simulación discretizada, no una curva '
        'física exacta. No se añade ruido ni se generan nuevos escenarios.', '',
        'El artículo base de Li et al. (2021), sección 4.1, ecuación 4 y '
        'figura 5, usa error de área para elegir N. Su remuestreo usa vecino '
        'más cercano en un rango de tensión común tras corrección a STC. '
        'Aquí se usa interpolación lineal entre 0 y el Voc de cada curva, '
        'sin corrección a STC. Los porcentajes no son una reproducción '
        'numérica directamente comparable con los del artículo.', '',
        f'Se describen las {protocolo["curvas"]} curvas, con cuatro condiciones por grupo '
        'ambiental. La desviación estándar y los percentiles son descriptivos, '
        'no intervalos de confianza poblacional. Una curva particular puede '
        'mostrar variaciones no monótonas al cambiar la posición de los nodos.', '',
        'Comparar el diagnóstico con 50 y 256 puntos requiere entrenar ambas '
        'versiones y seleccionar la configuración con los resultados de validación. '
        'El error de área caracteriza la aproximación geométrica de la curva.',
        '',
        'Reproducción en otra carpeta, desde la raíz del proyecto:', '',
        '    python -B diagnostico_python/analizar_puntos.py '
        f'--datos "{protocolo["datos"]}" '
        '--salida diagnostico_python/resultados/reproduccion_estudio_puntos',
    ]
    (dest / 'README.md').write_text('\n'.join(texto) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--datos', type=Path, default=DATA)
    parser.add_argument('--salida', type=Path, default=ROOT / 'resultados/estudio_puntos_2400')
    parser.add_argument('--puntos', nargs='+', type=int, default=PUNTOS)
    args = parser.parse_args()
    puntos = sorted(set(args.puntos))
    if not puntos or puntos[0] < 2:
        parser.error('Se requieren al menos dos puntos por curva.')
    data, dest = args.datos.resolve(), args.salida.resolve()
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit('La salida ya contiene un estudio; elija otra carpeta.')
    verificar_geometria()
    meta = pd.read_csv(data / 'escenarios.csv').sort_values('id').reset_index(drop=True)
    assert len(meta) > 0 and meta.id.is_unique
    assert np.array_equal(meta.id.to_numpy(), np.arange(1, len(meta) + 1))
    assert meta.clase.value_counts().eq(len(meta) // len(CLASES)).all()
    assert set(meta.clase) == set(CLASES)
    assert meta.groupby('grupo').particion.nunique().eq(1).all()
    assert meta.groupby('grupo').size().eq(len(CLASES)).all()
    assert meta.groupby('grupo').clase.nunique().eq(len(CLASES)).all()
    hashes = {n: sha(data / n) for n in (
        'curvas.mat', 'escenarios.csv', 'curvas_256_puntos.csv',
    )}
    protegidos = [
        ROOT / 'resultados/dataset_2400/modelos.joblib',
        ROOT / 'resultados/dataset_2400_rp_gadf/modelos.joblib',
    ]
    protegidos += list((ROOT.parent / 'firmware/prueba_diagnostico_esp32').glob('*.h'))
    protegidos += list((ROOT.parent / 'firmware/prueba_diagnostico_esp32').glob('*.ino'))
    huellas_protegidas = {str(p): sha(p) for p in protegidos if p.exists()}
    protocolo = dict(
        estado='calculando', fecha_utc=datetime.now(timezone.utc).isoformat(),
        datos=str(data), curvas=len(meta), grupos=int(meta.grupo.nunique()),
        particiones=meta.particion.value_counts().to_dict(), puntos=puntos,
        referencia='Poligonal de muestras brutas positivas y cruce interpolado I=0.',
        dominio='[0,Voc] propio de cada curva; no se corrige a STC.',
        remuestreo='Interpolacion lineal uniforme; dos rutas: bruta->N y bruta->256->N.',
        error_area='100 * integral(abs(I_original-I_N),dV) / integral(I_original,dV).',
        integracion='Exacta entre poligonales, incluyendo cruces de su diferencia.',
        pruebas_geometria='Rectas, cancelacion, quiebre conocido e invariancia de escala.',
        datos_sha256=hashes, protegidos_sha256=huellas_protegidas,
        codigo_sha256=sha(__file__),
        versiones=dict(numpy=np.__version__, pandas=pd.__version__, h5py=h5py.__version__,
                       matplotlib=matplotlib.__version__),
    )
    dest.mkdir(parents=True, exist_ok=True)
    protocol_path = dest / 'protocolo.json'
    protocol_path.write_text(json.dumps(protocolo, indent=2, ensure_ascii=False), encoding='utf-8')
    inicio = time.perf_counter()
    filas, peores = [], {}
    with h5py.File(data / 'curvas.mat', 'r') as archivo:
        completadas = archivo['completadas'][()].ravel()
        assert len(completadas) == len(meta) and completadas.all()
        refs = archivo['brutas'][()].ravel()
        stored_v, stored_i = archivo['V'][()].T, archivo['I'][()].T
        assert len(refs) == len(meta) and stored_v.shape == stored_i.shape == (len(meta), 256)
        raw_counts, ref_counts = [], []
        for indice, escenario in enumerate(meta.itertuples()):
            raw = archivo[refs[escenario.id - 1]][()].T
            assert raw.ndim == 2 and raw.shape[1] == 4 and np.isfinite(raw).all()
            assert np.all(np.diff(raw[:, 0]) >= 0)
            assert np.allclose(raw[:, 3], raw[:, 1] * raw[:, 2], rtol=1e-7, atol=1e-5)
            v, i = referencia_original(raw[:, 1], raw[:, 2])
            v256 = np.linspace(0, v[-1], 256)
            i256 = np.interp(v256, v, i)
            assert np.allclose(v256, stored_v[escenario.id - 1], rtol=1e-7, atol=1e-8)
            assert np.allclose(i256, stored_i[escenario.id - 1], rtol=1e-7, atol=1e-8)
            raw_counts.append(len(raw))
            ref_counts.append(len(v))
            for n in puntos:
                vn = np.linspace(0, v[-1], n)
                in_directa = np.interp(vn, v, i)
                a0, an, ae, error, cambio = medir_areas(v, i, vn, in_directa)
                via256 = medir_areas(v, i, vn, np.interp(vn, v256, i256))
                if n == 256:
                    assert np.allclose([a0, an, ae, error, cambio], via256)
                filas.append(dict(
                    id=escenario.id, grupo=escenario.grupo, clase=escenario.clase,
                    particion=escenario.particion, puntos=n,
                    muestras_brutas=len(raw), muestras_referencia=len(v), Voc_V=v[-1],
                    area_original_A_V=a0, area_remuestreada_A_V=an,
                    area_entre_curvas_A_V=ae, error_area_pct=error,
                    cambio_area_firmado_pct=cambio,
                    area_remuestreada_via_256_A_V=via256[1],
                    error_area_via_256_pct=via256[3],
                    cambio_area_via_256_firmado_pct=via256[4],
                ))
                if n == 50 and (escenario.clase not in peores or
                                error > peores[escenario.clase]['error']):
                    peores[escenario.clase] = dict(
                        id=escenario.id, error=error,
                        curvas=(v.copy(), i.copy(), vn.copy(), in_directa.copy()),
                    )
            if (indice + 1) % 200 == 0:
                print(f'AREA: {indice + 1}/{len(meta)} curvas', flush=True)
    frame = pd.DataFrame(filas)
    assert len(frame) == len(meta) * len(puntos)
    assert not frame.duplicated(['id', 'puntos']).any()
    frame.to_csv(dest / 'error_por_curva.csv', index=False)
    resumen = resumir(frame, ['puntos'])
    por_clase = resumir(frame, ['clase', 'puntos'])
    por_particion = resumir(frame, ['particion', 'puntos'])
    resumen.to_csv(dest / 'resumen.csv', index=False)
    por_clase.to_csv(dest / 'resumen_por_clase.csv', index=False)
    por_particion.to_csv(dest / 'resumen_por_particion.csv', index=False)
    graficar(frame, resumen, por_clase, peores, dest)
    assert hashes == {n: sha(data / n) for n in hashes}
    assert all(sha(p) == digest for p, digest in huellas_protegidas.items())
    protocolo.update(
        estado='completado', registros=len(frame), integridad_verificada=True,
        originales_256_reproducidos=len(meta),
        muestras_brutas_min=min(raw_counts), muestras_brutas_max=max(raw_counts),
        muestras_referencia_min=min(ref_counts), muestras_referencia_max=max(ref_counts),
        segundos=time.perf_counter() - inicio,
    )
    escribir_informe(dest, resumen, por_clase, protocolo)
    protocol_path.write_text(json.dumps(protocolo, indent=2, ensure_ascii=False), encoding='utf-8')
    print(resumen[['puntos', 'error_media_pct', 'error_p95_pct', 'error_maximo_pct']].to_string(index=False))
    print('ESTUDIO_AREA_COMPLETO', dest, flush=True)


if __name__ == '__main__':
    main()
