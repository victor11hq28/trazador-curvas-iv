"""Recoge y verifica por USB los resultados emitidos por la prueba Singfo."""

import argparse
import csv
import json
from pathlib import Path
from statistics import mean
from time import monotonic, sleep

import serial


DEST = Path(__file__).resolve().parent / 'prueba_singfo_esp32'


def leer_prueba(puerto):
    dispositivo = serial.Serial(baudrate=115200, timeout=.25, write_timeout=2)
    dispositivo.dtr = False
    dispositivo.rts = False
    dispositivo.port = puerto
    respuestas = bytearray()
    with dispositivo:
        sleep(.4)
        dispositivo.reset_input_buffer()
        dispositivo.write(b't')
        limite = monotonic() + 18
        while monotonic() < limite:
            respuestas.extend(dispositivo.read(dispositivo.in_waiting or 1))
            if b'SINGFO_FIN\r\n' in respuestas or b'SINGFO_FIN\n' in respuestas:
                break
    return respuestas.decode('utf-8', errors='replace')


def verificar(texto, puerto, exportacion):
    # Descartar texto de arranque y cualquier fragmento previo de otra ejecución.
    lineas = texto.partition('SINGFO_FIN')[0]
    inicio = lineas.rfind('SINGFO_INICIO,')
    assert inicio >= 0 and 'SINGFO_FIN' in texto, 'La prueba no terminó por el puerto serie.'
    filas = list(csv.reader(lineas[inicio:].splitlines()))
    claves = ('SINGFO_INICIO', 'SINGFO_MODELO', 'SINGFO_SUITE', 'SINGFO_MEM')
    unicas = {k: [r[1:] for r in filas if r and r[0] == k] for k in claves}
    assert all(len(r) == 1 for r in unicas.values())
    chip, mhz, flash, puntos = unicas['SINGFO_INICIO'][0]
    entradas, soportes, etiqueta = unicas['SINGFO_MODELO'][0]
    assert int(puntos) == exportacion['puntos'] and int(entradas) == exportacion['entradas']
    assert int(soportes) == exportacion['soportes']
    assert etiqueta == exportacion['modelo_original_sha256'][:12]

    barridos = []
    for fila in filas:
        if not fila or fila[0] != 'SINGFO_RAW':
            continue
        _, id_caso, n, real, referencia, pred, prep, svm, isc, voc = fila
        barridos.append(dict(id=int(id_caso), muestras=int(n), real=real,
                            python=referencia, esp32=pred, preparacion_us=int(prep),
                            inferencia_us=int(svm), Isc_A=float(isc), Voc_V=float(voc)))
    casos = exportacion['ejemplos']
    assert len(barridos) == len(casos) == 4
    for r, caso in zip(barridos, casos):
        assert (r['id'], r['muestras'], r['real'], r['python']) == (
            caso['id'], caso['muestras'], caso['clase_real'], caso['clase_python'],
        )
        assert r['esp32'] == r['python'], r
    total, iguales, menor, mayor, promedio = unicas['SINGFO_SUITE'][0]
    assert int(total) == int(iguales) == 240
    libre, minimo, mayor_bloque, psram, buffers = map(int, unicas['SINGFO_MEM'][0])
    return dict(
        estado='verificada_en_placa', puerto=puerto, chip=chip,
        CPU_MHz=int(mhz), flash_bytes=int(flash), puntos=int(puntos),
        entradas=int(entradas), soportes=int(soportes),
        modelo_original_sha256=exportacion['modelo_original_sha256'],
        barridos=barridos,
        preparacion_barridos_media_us=mean(r['preparacion_us'] for r in barridos),
        inferencia_prueba=dict(curvas=int(total), coincidencias_python=int(iguales),
                              media_us=float(promedio), min_us=int(menor), max_us=int(mayor)),
        memoria=dict(heap_libre_bytes=libre, minimo_heap_bytes=minimo,
                     bloque_libre_mayor_bytes=mayor_bloque, psram_bytes=psram,
                     buffers_estaticos_bytes=buffers),
        alcance='Barridos simulados reproducidos en la placa y entradas de prueba '
                'preparadas. Latencia y memoria observadas en este firmware de prueba.',
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--puerto', required=True)
    args = parser.parse_args()
    exportacion = json.loads((DEST / 'exportacion.json').read_text(encoding='utf-8'))
    texto = leer_prueba(args.puerto)
    (DEST / 'registro_serie.txt').write_text(texto, encoding='utf-8')
    resultado = verificar(texto, args.puerto, exportacion)
    (DEST / 'medicion_placa.json').write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2) + '\n', encoding='utf-8',
    )
    print(json.dumps(resultado, ensure_ascii=True))


if __name__ == '__main__':
    main()
