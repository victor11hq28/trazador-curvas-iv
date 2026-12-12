"""Prepara el sketch BLE y la página estática a partir de la interfaz anterior."""

import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DESTINO = ROOT / 'trazador_singfo_ble'
ORIGEN = ROOT / 'prueba_singfo_esp32'


def reemplazar(html, anterior, nuevo):
    assert html.count(anterior) == 1, anterior
    return html.replace(anterior, nuevo)


def generar_pagina():
    # Se conservan la gráfica, la descarga CSV y el diseño de la versión Wi-Fi.
    html = (ROOT / 'trazador_singfo_wifi/web/index.html').read_text(encoding='utf-8')
    html = reemplazar(html, '<title>Trazador I–V · Singfo</title>',
                      '<title>Trazador I–V · Bluetooth</title>')
    html = reemplazar(html, '<div class="actions">', '''
    <div class="actions">
      <button class="primary" id="conectar" type="button">Conectar por Bluetooth</button>''')
    html = reemplazar(html, 'class="primary" id="nuevo" type="button"', 'id="nuevo" type="button" disabled')
    html = reemplazar(html, 'id="ultimo" type="button"', 'id="ultimo" type="button" disabled')
    html = reemplazar(html, '>Realizar nuevo barrido</button>', '>Empezar medición</button>')
    html = reemplazar(
        html,
        '      <button id="ultimo" type="button" disabled>Ver último barrido</button>',
        '''      <button id="bateria" type="button" disabled>Leer batería</button>
      <button id="ultimo" type="button" disabled>Ver último barrido</button>''',
    )
    html = reemplazar(html, '  #status.error { color: #941f38; }', '''
  #status.error { color: #941f38; }
  .bateria { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; color: var(--muted); }
  #nivel-bateria { color: var(--ink); font-weight: 650; }''')
    html = reemplazar(html, '    <p id="status" role="status"', '''    <p class="bateria">
      <span>Batería del trazador</span>
      <span id="nivel-bateria" role="status">Sin conexión</span>
    </p>
    <p id="status" role="status"''')
    html = reemplazar(html, 'aria-live="polite">Consultando al trazador…',
                      'aria-live="polite">Selecciona Conectar por Bluetooth para comenzar.')
    html = reemplazar(html, '  <script>\n    \'use strict\';',
                      '  <script src="transporte-ble.js"></script>\n  <script>\n    \'use strict\';')
    html, n = re.subn(
        r'    async function pedir\(ruta, opciones = \{\}\) \{.*?\n    \}(?=\n    function presentar)',
        '', html, flags=re.S,
    )
    assert n == 1
    botones = '''      $('nuevo').disabled = ocupado;
      $('ultimo').disabled = ocupado;'''
    html = reemplazar(html, botones, '''      $('conectar').disabled = ocupado || enlace.conectado();
      $('conectar').classList.toggle('primary', !enlace.conectado());
      $('nuevo').classList.toggle('primary', enlace.conectado());
      $('nuevo').disabled = ocupado || !enlace.conectado();
      $('bateria').disabled = ocupado || !enlace.conectado();
      $('ultimo').disabled = ocupado || !enlace.conectado();''')
    html = reemplazar(html, "    const canvas = $('curva');", """    const canvas = $('curva');
    const enlace = new EnlaceBLE(navigator.bluetooth, () => {
      $('nivel-bateria').textContent = 'Sin conexión';
      estado('Se perdió la conexión. Puedes volver a conectar el trazador.', true);
      controles(false);
    });""")
    html = reemplazar(html, "await pedir('/api/ultimo')", "await enlace.ultimo()")
    html = reemplazar(html, "await pedir('/api/barrido', { method: 'POST', headers: { 'X-Trazador-UI': '1' } })",
                      "await enlace.iniciar()")
    html = reemplazar(html, """        const e = await pedir('/api/estado');
        if (e.codigo !== 200) throw new Error('No se pudo consultar el estado del trazador.');
        if (e.datos.ocupado) continue;
        if (e.datos.error) throw new Error(e.datos.error);
        if (e.datos.ultimo_id >= id) {""", """        const e = await enlace.estado();
        if (e.ocupado) continue;
        if (e.error) throw new Error(e.error);
        if (e.ultimo_id >= id) {""")
    html = reemplazar(html, """        const esRed = error instanceof TypeError || error.name === 'AbortError';
        estado(esRed ? 'Comprueba que el celular siga conectado a la red del trazador.'
                    : error.message, true);""", """        const aviso = error.name === 'NotFoundError'
          ? 'Selecciona Trazador-IV BLE cuando el dispositivo aparezca.'
          : error.name === 'NetworkError' ? 'Comprueba que el ESP32 esté cerca y encendido.'
          : error.message;
        estado(aviso, true);""")
    html = reemplazar(html, "    $('nuevo').addEventListener('click', () => ejecutar(nuevoBarrido, 'Iniciando barrido…'));",
                      """    async function consultarBateria() {
      $('nivel-bateria').textContent = 'Consultando…';
      try {
        const nivel = await enlace.leerBateria();
        $('nivel-bateria').textContent = nivel === null ? 'Sin lectura' : nivel + ' %';
        estado(nivel === null ? 'Este firmware todavía no informa la batería.'
                              : 'Lectura de batería actualizada.');
      } catch (error) {
        $('nivel-bateria').textContent = enlace.conectado() ? 'Sin lectura' : 'Sin conexión';
        throw error;
      }
    }
    $('bateria').addEventListener('click', () => ejecutar(consultarBateria, 'Leyendo batería…'));
    $('nuevo').addEventListener('click', () => ejecutar(nuevoBarrido, 'Iniciando medición…'));""")
    html = reemplazar(html, "    ejecutar(consultarUltimo, 'Consultando al trazador…');", """    $('conectar').addEventListener('click', () => ejecutar(async () => {
      await enlace.conectar();
      $('nivel-bateria').textContent = 'Pulsa Leer batería';
      await consultarUltimo();
    }, 'Buscando el trazador…'));
    if (!navigator.bluetooth) {
      $('conectar').disabled = true;
      estado('Para conectarte, abre el enlace HTTPS en Chrome para Android.', true);
    }""")
    assert 'fetch(' not in html and '/api/' not in html
    (DESTINO / 'web/index.html').write_text(html, encoding='utf-8')


def preparar():
    informe = json.loads((ORIGEN / 'exportacion.json').read_text(encoding='utf-8'))
    for nombre in ('modelo_svm.h', 'curvas_demo.h', 'procesamiento_svm.h'):
        datos = (ORIGEN / nombre).read_bytes()
        assert hashlib.sha256(datos).hexdigest() == informe['fuentes_sha256'][nombre]
        (DESTINO / nombre).write_bytes(datos)
    generar_pagina()


if __name__ == '__main__':
    preparar()
