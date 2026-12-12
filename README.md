# Trazador de curvas I–V y diagnóstico de anomalías fotovoltaicas ☀️

Proyecto académico para desarrollar un trazador de curvas I–V de módulos fotovoltaicos y analizar sus mediciones mediante algoritmos y aprendizaje automático (ML) para detectar anomalías.

## Contenido

| Carpeta | Contenido |
| --- | --- |
| [Singfo SFM85W](simulacion_singfo_sfm85w) y [Tensite EM200-PH](simulacion_tensite) | Modelos de Simulink y lotes simulados de 1.200 y 2.400 curvas, respectivamente. Tensite conserva también su primer lote de 1.200. |
| [Diagnóstico en Python](diagnostico_python) | Entrenamiento, modelos, evaluación y robustez. |
| [ESP32](esp32) y [visor Bluetooth](app_trazador) | MicroPython, sensores y visor Singfo con diagnóstico de 50 puntos. |
| [Firmware Arduino](firmware) | Demostraciones con barridos simulados. El [visor Tensite](app_web) se abre con `python servir_app.py`. |
| [Pruebas](pruebas) | Pruebas en PC, resultados simulados y utilidades de banco para PWM y V/F. |
| [Electrónica](electronica) e [informes](docs/informe) | Esquemáticos, componentes y documentación. |

Usa Git LFS y ejecuta `git lfs pull` para descargar las curvas de MATLAB.
Para probar el visor sin placa, abre [index.html](app_trazador/index.html) localmente y pulsa **Ver ejemplo simulado**.

El firmware MicroPython arranca con la carga bloqueada. La calibración y la validación con el panel físico siguen pendientes.

## Problema

¿Cómo medir y analizar curvas I–V para evaluar el desempeño de módulos fotovoltaicos y diagnosticar anomalías, considerando la irradiancia y la temperatura?

## Fundamento teórico 📚

El trazador varía la carga del módulo y registra tensión y corriente para obtener las curvas I–V y P–V y sus parámetros eléctricos [1, 2]. El diagnóstico analiza los cambios en esos parámetros y en la forma de la curva; se estudiarán modelos de ML y simulaciones para detectar anomalías y evaluar sus posibles causas [3].

## Miembros y roles 👥

| Integrante | Rol | Responsabilidades |
| --- | --- | --- |
| Hernán Arturo Rosado Silva | Arquitectura, electrónica y diseño mecánico | Definir la arquitectura del trazador y diseñar la etapa de potencia, los circuitos de medición y control, la carcasa y el montaje mecánico, considerando las normas aplicables. |
| Pedro Franco Carbajal Soto | Firmware del ESP32 y control del barrido | Explicar cómo el ESP32 recibe órdenes por Bluetooth LE, selecciona la rama según la pendiente de la curva, mide tensión y corriente, controla las cargas y transmite los 50 puntos con los datos ambientales o informa de un error. |
| Victor Huaytalla Quicaño | Aplicación web, simulación y diagnóstico | Explicar cómo la aplicación se conecta al ESP32 por Bluetooth LE, recibe los datos y muestra la curva I–V y el diagnóstico. Presentar las simulaciones y comparar los modelos de aprendizaje automático para detectar anomalías. |

## Referencias 🔗

1. Zhu y Xiao (2020). *A comprehensive review of topologies for photovoltaic I–V curve tracer*. [PDF](docs/Referencias/A%20comprehensive%20review%20of%20topologies%20for%20photovoltaic%20I%E2%80%93V%20curve%20tracer.pdf).
2. Casado et al. (2022). *Raspberry Pi based photovoltaic I–V curve tracer*. [PDF](docs/Referencias/Raspberry%20Pi%20based%20photovoltaic%20I-V%20curve%20tracer.pdf).
3. Li et al. (2021). *Fault diagnosis of photovoltaic panels using full I–V characteristics and machine learning techniques*. [PDF](docs/Referencias/Fault%20diagnosis%20of%20photovoltaic%20panels%20using%20full%20I%E2%80%93V%20characteristics%20and%20machine%20learning%20techniques.pdf).
