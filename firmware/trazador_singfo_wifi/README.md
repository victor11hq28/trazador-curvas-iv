# Interfaz web local del trazador Singfo

Antes de compilar, crea `credenciales.h` junto al sketch y define una clave propia para la red **Trazador-IV**. Git ignora ese archivo.

```cpp
static const char CLAVE[] = "sustituye-por-tu-clave";
```

Desde el navegador de un celular conectado a esa red, abrir
**http://192.168.4.1**. El firmware sirve la página y el diagnóstico
dentro de su propia red.

**Realizar nuevo barrido** reproduce uno de los cuatro casos simulados,
remuestrea las lecturas a 40 puntos y ejecuta el SVM en el ESP32.
**Ver último barrido** vuelve a presentar el resultado conservado en RAM.
La página dibuja la curva I–V, marca la potencia máxima y permite descargar
los pares V/I en CSV. Reiniciar el ESP32 borra el último resultado.

Esta versión emplea muestras de Simulink grabadas en el firmware. Para la
integración con el trazador se sustituye la captura simulada por la
adquisición real de tensión, corriente, irradiancia y temperatura.

## Archivos y comprobación

- `web/index.html` contiene la interfaz y sus recursos. Ejecutar
  `python -B firmware/preparar_wifi_singfo.py` desde la raíz para actualizar
  la copia incorporada al firmware después de editar el HTML.
- `trazador_singfo_wifi.ino` atiende la página, lanza y procesa barridos y
  sirve el estado y el último resultado.
- El programa se compila para **ESP32 Dev Module**, flash de 4 MB, partición
  Default y PSRAM deshabilitada. `compilacion.txt` recoge los tamaños de la prueba original.
- Con el Monitor Serie a 115200 baudios, `v` activa la prueba interna:
  reinicia el registro en RAM y verifica el servidor y los cuatro casos.
  `registro_http_placa.txt` registra una ejecución.

En el navegador se comprobó la vista a tamaño de celular, el estado vacío
y las acciones de realizar y recuperar un barrido. En el ESP32, su prueba
HTTP interna verificó los cuatro diagnósticos, la consulta del último
registro y el rechazo de dos solicitudes de inicio simultáneas. La prueba
desde un celular conectado a la red de la placa queda pendiente.

El firmware compilado ocupa 1.048.948 bytes de los 1.310.720 bytes de la
partición de aplicación. La menor memoria dinámica libre durante la prueba
interna fue de 178.316 bytes. `compilacion.json` y
`validacion_http_placa.json` conservan las mediciones y el estado de la prueba.
