"""Comprueba desde la laptop los cuatro barridos por Bluetooth del ESP32."""

import argparse
import asyncio
import json
from pathlib import Path
import struct
import sys
from time import perf_counter


RAIZ = Path(__file__).resolve().parents[1]
FIRMWARE = RAIZ / 'firmware'
DESTINO = FIRMWARE / 'trazador_singfo_ble'
UUID = {n: f'b66c7b0{n}-c93b-4fe0-9581-60cbe3d989d0' for n in range(1, 5)}
CLASES = ('aumento_Rs', 'disminucion_Rsh', 'saludable', 'sombreado_parcial')


async def leer_estado(cliente):
    datos = await cliente.read_gatt_char(UUID[3], use_cached=False)
    assert len(datos) == 10, datos
    version, flags, actual, ultimo = struct.unpack('<BBII', datos)
    assert version == 1
    return flags, actual, ultimo


async def leer_resultado(cliente, id_esperado):
    paquete = bytearray()
    for bloque in range(13):
        await cliente.write_gatt_char(UUID[2], bytes([2, bloque]), response=True)
        fragmento = await cliente.read_gatt_char(UUID[4], use_cached=False)
        assert len(fragmento) >= 4, fragmento
        indice, n, id_bajo = struct.unpack_from('<BBH', fragmento)
        assert indice == bloque and len(fragmento) == n + 4
        assert id_bajo == id_esperado & 0xffff
        paquete.extend(fragmento[4:])
    assert len(paquete) == 198
    version, clase, puntos, simulado, id_barrido, caso = struct.unpack_from('<BBBBIH', paquete)
    assert (version, puntos, simulado, id_barrido) == (1, 40, 1, id_esperado)
    voc, isc, pmp, vmp, imp, g, t = struct.unpack_from('<7f', paquete, 10)
    corriente = struct.unpack_from('<40f', paquete, 38)
    return dict(id=id_barrido, caso=caso, diagnostico=CLASES[clase], voc_V=voc,
                isc_A=isc, pmp_W=pmp, vmp_V=vmp, imp_A=imp, G=g, T=t,
                corriente_A=corriente)


async def verificar():
    from bleak import BleakClient, BleakScanner
    import h5py
    import numpy as np
    from analizar_puntos import referencia_original

    exportacion = json.loads((FIRMWARE / 'prueba_singfo_esp32/exportacion.json').read_text('utf-8'))
    demos = {r['id']: r for r in exportacion['ejemplos']}
    dispositivo = await BleakScanner.find_device_by_filter(
        lambda _, ad: UUID[1] in ad.service_uuids, timeout=12,
    )
    if dispositivo is None:
        raise RuntimeError('La laptop no detectó el servicio BLE del trazador.')
    filas = []
    with h5py.File(RAIZ / 'simulacion_singfo_sfm85w/datos_1200/curvas.mat', 'r') as mat:
        refs = mat['brutas'][()].ravel()
        async with BleakClient(dispositivo, timeout=12) as cliente:
            flags, actual, ultimo = await leer_estado(cliente)
            previo = ultimo
            for _ in range(4):
                inicio = perf_counter()
                await cliente.write_gatt_char(UUID[2], bytes([1]), response=True)
                for _ in range(25):
                    flags, _, ultimo = await leer_estado(cliente)
                    assert not flags & 4, 'El firmware rechazó el barrido.'
                    if not flags & 1 and ultimo == previo + 1:
                        break
                    await asyncio.sleep(.05)
                else:
                    raise TimeoutError('El ESP32 no terminó el barrido.')
                r = await leer_resultado(cliente, ultimo)
                demo = demos[r['caso']]
                assert r['diagnostico'] == demo['clase_python']
                assert np.isclose(r['G'], demo['irradiancia']) and np.isclose(r['T'], demo['temperatura'])
                raw = mat[refs[r['caso'] - 1]][()].T
                v, i = referencia_original(raw[:, 1], raw[:, 2])
                i_ref = np.interp(np.linspace(0, v[-1], 40), v, i)
                assert np.isclose(r['voc_V'], v[-1], atol=1e-5)
                assert np.allclose(r['corriente_A'], i_ref, rtol=1e-5, atol=1e-5)
                r['segundos_barrido_y_lectura'] = perf_counter() - inicio
                filas.append(r)
                previo = ultimo
                print(f'BLE {r["caso"]}: {r["diagnostico"]}, 40 puntos verificados', flush=True)
            assert {r['caso'] for r in filas} == set(demos)
            anterior = await leer_resultado(cliente, previo)
            assert all(filas[-1][k] == v for k, v in anterior.items())

        # Verifica que el periférico vuelve a anunciarse al terminar la primera conexión.
        de_nuevo = await BleakScanner.find_device_by_filter(
            lambda _, ad: UUID[1] in ad.service_uuids, timeout=8,
        )
        assert de_nuevo is not None
        async with BleakClient(de_nuevo, timeout=12) as cliente:
            assert await leer_resultado(cliente, previo) == anterior

    app = DESTINO / 'compilado/trazador_singfo_ble.ino.bin'
    import hashlib
    resultado = dict(
        estado='verificado_por_bluetooth', casos=filas,
        ultimo_registro_persiste_al_reconectar=True,
        bin_sha256=hashlib.sha256(app.read_bytes()).hexdigest(),
    )
    (DESTINO / 'validacion_placa.json').write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2) + '\n', encoding='utf-8',
    )
    print('BLE COMPLETADO', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dependencias', type=Path)
    args = parser.parse_args()
    if args.dependencias:
        sys.path.insert(0, str(args.dependencias.resolve()))
    sys.path.insert(0, str(RAIZ / 'diagnostico_python'))
    asyncio.run(verificar())


if __name__ == '__main__':
    main()
