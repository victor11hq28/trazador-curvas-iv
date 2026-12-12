# Prueba del SVM del Singfo en ESP32

El sketch usa el SVM fijo de curva directa del Singfo SFM85W. Reduce cada
barrido a 40 corrientes y añade Voc, irradiancia y temperatura. Las 43
entradas pasan por el escalador original y el SVM RBF en float32.

La placa reproduce los cuatro barridos simulados del primer grupo de
prueba, IDs 13 a 16, desde las muestras de tensión y corriente. También
ejecuta el SVM sobre las 240 entradas preparadas de la partición de prueba.
En ambos casos contrasta la clase calculada con la referencia de Python.

El temporizador del barrido mide el recorte y remuestreo por separado
del escalado y la inferencia. La prueba usa muestras guardadas en flash.
La adquisición con sensores y el control de la carga corresponden al
trazador físico.

El programa se ejecuta al arrancar. En el Monitor Serie a 115200 baudios,
envía `t` para repetir la prueba. Usa la placa **ESP32 Dev Module**, flash
de 4 MB, partición Default y PSRAM deshabilitada.

- `exportacion.json` registra el modelo original, las cabeceras y la
  equivalencia en PC del código C para 1.200 entradas y 240 barridos.
- `compilacion.txt` registra el tamaño del programa y la RAM estática.
- `compilacion.json` conserva esos tamaños, la configuración y la huella
  del binario cargado.
- `registro_serie.txt` y `medicion_placa.json` conservan la ejecución en placa.

## Resultado en la placa

El ESP32-D0WD-V3 conectado por COM5 coincidió con Python en los cuatro
barridos completos y las 240 entradas preparadas. El recorte y remuestreo
de los barridos tardó 0,69 ms en promedio. La inferencia, incluido el
escalado, promedió 3,08 ms en las 240 entradas.

El programa compilado ocupa 415.876 bytes, un 31,7 % de la partición de
aplicación. La RAM estática ocupa 34.916 bytes, un 10,7 % de la capacidad
indicada por el compilador. El mínimo de memoria dinámica libre registrado
en la placa fue de 314.084 bytes. Estos resultados corresponden al firmware
de prueba por USB.
