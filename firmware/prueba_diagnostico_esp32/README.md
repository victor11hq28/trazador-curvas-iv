# Prueba de barrido virtual y diagnóstico en ESP32

Prueba preparada para el **ESP32 clásico ESP32-D0WD-V3**, detectado en COM5,
con flash de 4 MB. Utiliza el SVM de curva completa que ya se entrenó en el
proyecto: 259 entradas, 253 vectores de soporte, cuatro clases y sin PCA.

## Qué hace

1. Reproduce cuatro barridos de Simulink, uno saludable, otro sombreado,
   otro con aumento de Rs y otro con disminución de Rsh.
2. Toma los pares V/I uno por uno, como si los recibiera de sensores. La pausa
   entre muestras es artificial y se puede cambiar.
3. Localiza el primer cruce I=0 y reconstruye la curva con 256 puntos.
4. Calcula Isc, Voc, Vmp, Imp, potencia máxima y factor de forma.
5. Forma las 259 entradas: 256 corrientes, Voc, irradiancia y temperatura.
6. Aplica el escalado guardado y ejecuta el SVM real en `float32`.
7. Muestra diagnóstico, referencia Python, tiempos y memoria por el puerto serie.

Los ejemplos son los casos 1, 2, 3 y 4 de las simulaciones originales de prueba;
no se eligieron después de buscar aciertos. Las etiquetas de referencia solo
se imprimen después de inferir y no intervienen en el cálculo.

**El barrido es completamente virtual.** Las tensiones hasta 50 V son números
guardados, no señales generadas por la placa. El sketch no lee un ADC, no usa
sensores y no conmuta una carga. Tampoco entrena ni necesita tener las 2400
curvas en el ESP32.

## Cómo abrirlo y ejecutarlo

Mantén juntos el `.ino` y los tres `.h` de esta carpeta:

- `prueba_diagnostico_esp32.ino`: adquisición virtual y salida serie.
- `procesamiento_svm.h`: preparación de curva y predicción, comentadas.
- `modelo_svm.h`: parámetros exportados; no editar manualmente sus números.
- `curvas_demo.h`: muestras simuladas utilizadas para la demostración.

En Arduino IDE:

1. Abre `prueba_diagnostico_esp32.ino`.
2. Selecciona **ESP32 Dev Module** del paquete de Espressif.
3. Selecciona flash de **4 MB**, particiones predeterminadas y PSRAM desactivada.
4. Selecciona el puerto **COM5** si sigue siendo el de esta placa.
5. Carga el sketch y abre el monitor serie a **115200 baudios**.
6. Pulsa EN/RESET si la demostración terminó antes de abrir el monitor.

Cargar el sketch sustituye el programa de aplicación que esté en la placa.
En la preparación de esta entrega solo se compiló: no se cargó el firmware.

La demostración ejecuta los cuatro casos una vez al iniciar. Luego admite:

| Comando serie | Acción |
|---|---|
| `t` | Repetir los cuatro casos |
| `1`, `2`, `3`, `4` | Ejecutar un caso |
| `m` | Mostrar la memoria |

Con `IMPRIMIR_MUESTRAS = true` se imprimen también los pares V/I capturados.
Con `PAUSA_ENTRE_MUESTRAS_US = 0` se elimina la pausa artificial de adquisición.
Los tiempos del SVM se miden por separado de la captura y de la impresión.

En la salida se espera ver, para los cuatro ejemplos, los diagnósticos
`saludable`, `sombreado_parcial`, `aumento_Rs` y `disminucion_Rsh`,
respectivamente, y `coincide: SI` frente a la referencia Python.
Es una comprobación de portabilidad, no una probabilidad de acierto garantizada.

## Comprobaciones realizadas

El mismo núcleo C del sketch se ejecutó en PC con parámetros `float32`:

| Comprobación | Coincidencias con Python |
|---|---:|
| Entradas de entrenamiento | 1440/1440 |
| Entradas de validación | 480/480 |
| Entradas de prueba | 480/480 |
| Reconstrucción desde los barridos brutos de prueba | 480/480 |
| Cuatro barridos de esta demostración | 4/4 |

Coincidir con Python no significa acertar todas las etiquetas reales: se
conservan sus **479 aciertos de 480** en prueba. No se volvió a entrenar ni
se corrigieron los errores del conjunto de prueba. También se comprobó una
curva lineal de solución conocida y el rechazo de barridos inválidos.

La verificación nativa emplea `exp` de Windows redondeada a `float32`;
el ESP32 usa `expf` de su biblioteca matemática. La equivalencia final y
el tiempo deben verificarse también al ejecutar el sketch en la placa.
Los detalles están en `validacion_float32.json` y `validacion_barridos.csv`.

El sketch compiló con Arduino CLI 1.5.1 y Arduino-ESP32 3.3.10:

| Recurso de compilación | Uso | Límite de esta configuración |
|---|---:|---:|
| Programa | 589140 bytes (44 %) | 1310720 bytes de partición de aplicación |
| RAM estática global | 36420 bytes (11 %) | 327680 bytes de RAM de datos |

Los parámetros constantes del modelo se encuentran en la sección de datos de
solo lectura de flash. La RAM estática no es una medición del heap libre en
ejecución: el sketch muestra heap libre, mínimo libre y mayor bloque disponible.
`PSRAM habilitada` indica la memoria habilitada por este firmware, no demuestra
por sí sola si existe físicamente una memoria externa.

## Alcance

Esta prueba aún no se ejecutó en el ESP32 conectado. No incorpora Wi-Fi,
Bluetooth ni la adquisición real del trazador. Al integrarlos habrá que volver
a medir recursos y tiempos. La estructura permite sustituir
`leerSensoresSimulados()` por la adquisición cuando estén definidos sensores,
calibración y secuencia del barrido.

El entrenamiento sigue siendo ideal y las limitaciones de ruido del modelo
se mantienen. Cuatro ejemplos correctos no prueban el comportamiento con
curvas reales. Los resultados completos de ruido están en la carpeta
`diagnostico_python/resultados/robustez_2400_svm` del proyecto.

## Exportación y reproducción

Desde la raíz del proyecto:

```powershell
python -B firmware/exportar_prueba_esp32.py
```

El exportador lee el modelo existente y las señales de Simulink. Guarda
huellas de origen y cabeceras en `exportacion.json`; no sobrescribe una
cabecera cuyo contenido haya cambiado.

La validación en PC está en `firmware/validar_prueba_esp32.py` y requiere
un compilador TinyCC para Windows indicado con `--cc`. Ese compilador se
utilizó de forma portátil en `tmp/esp32_validacion`, sin instalarlo en Windows.
No hace falta para abrir o compilar el sketch en Arduino IDE.

Referencias de implementación:

- SVM multiclase: https://github.com/cjlin1/libsvm/blob/master/svm.cpp
- Datos constantes en flash: https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-guides/memory-types.html
