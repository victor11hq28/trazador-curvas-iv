# Trazador Singfo con Bluetooth

La [página HTTPS fija](https://trazador-iv-singfo.openpecan16.chatgpt.site/)
está alojada en la nube y se puede abrir con la cuenta propietaria del sitio.
El alojamiento entrega los dos archivos de la interfaz. Los resultados se
leen en el celular mediante Bluetooth.

El ESP32 anuncia **Trazador-IV BLE**. En Chrome para Android, abre la
página HTTPS y pulsa **Conectar por Bluetooth**. Selecciona el trazador
en el selector del navegador. **Empezar medición** inicia un barrido
simulado y ejecuta el SVM en la placa. **Ver último barrido** recupera
el registro en RAM.

**Leer batería** consulta el nivel que publica el ESP32 en el servicio BLE
Battery Service, mediante la característica Battery Level. La app muestra
el porcentaje de 0 a 100 cuando recibe una lectura válida. El firmware de
demostración deja la batería en **Sin lectura**. Para obtener el nivel real,
el firmware del trazador debe medir la batería y publicar el porcentaje.

La página muestra la curva y permite descargarla en CSV. La comunicación
con el instrumento se realiza por Bluetooth. El servidor HTTPS sirve
solo el HTML y el JavaScript. El navegador recibe y exporta los datos
dentro del celular.

La prueba emplea los cuatro casos simulados de Simulink. La aplicación
marca los barridos como simulados. Al conectar el trazador real se sustituye
la lectura de esas muestras por la lectura de los sensores.

## Preparación y verificación

- Desde la raíz del proyecto, `python -B firmware/preparar_ble_singfo.py`
  genera la página a partir de la interfaz anterior y verifica que se
  reutilice el mismo SVM.
- Compilar `trazador_singfo_ble.ino` para ESP32 Dev Module, flash 4 MB,
  partición Default y PSRAM deshabilitada.
- Para servir la página, publicar únicamente `web/index.html` y
  `web/transporte-ble.js` en la misma carpeta de un sitio HTTPS o ejecutar
  `python -B firmware/servir_pagina_ble.py` detrás de un enlace HTTPS
  temporal. Ese servidor escucha en la propia laptop en el puerto 8770.
- `validacion_placa.json` registra la comprobación BLE desde la laptop.
  Se midieron los 40 puntos de cada caso, se comparó su diagnóstico con
  Python y se recuperó el último registro después de desconectar y volver
  a conectar el Bluetooth.

El compilador informó 1.184.055 bytes de programa y 54.272 bytes de RAM
estática. Esta demostración usa la placa ESP32 clásica conectada a COM5.
El siguiente paso es validar el recorrido completo en Chrome para Android
con el selector de dispositivos del propio celular.
