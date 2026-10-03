# Trazador de curvas I–V y diagnóstico de anomalías fotovoltaicas ☀️

Proyecto académico para desarrollar un trazador de curvas I–V de módulos fotovoltaicos y analizar sus mediciones mediante algoritmos y aprendizaje automático (ML) para detectar anomalías.

## Problema

¿Cómo medir y analizar curvas I–V para evaluar el desempeño de módulos fotovoltaicos y diagnosticar anomalías, considerando la irradiancia y la temperatura?

## Fundamento teórico 📚

El trazador varía la carga del módulo y registra tensión y corriente para obtener las curvas I–V y P–V y sus parámetros eléctricos [1, 2]. El diagnóstico analiza los cambios en esos parámetros y en la forma de la curva; se estudiarán modelos de ML y simulaciones para detectar anomalías y evaluar sus posibles causas [3].

## Miembros y roles 👥

| Integrante | Rol | Responsabilidades |
| --- | --- | --- |
| Hernán Arturo Rosado Silva | Arquitectura y diseño mecánico | Definir la arquitectura y el acondicionamiento de potencia del trazador; diseñar la carcasa y el montaje mecánico. |
| Pedro Franco Carbajal Soto | Electrónica, adquisición y control | Diseñar el circuito y el sistema de medición y control, considerando las normativas aplicables. |
| Victor Huaytalla Quicaño | Diagnóstico e inteligencia artificial | Estudiar los factores de diagnóstico y desarrollar algoritmos, simulaciones y modelos de aprendizaje automático para detectar anomalías. |

## Referencias 🔗

1. Zhu y Xiao (2020). *A comprehensive review of topologies for photovoltaic I–V curve tracer*. [PDF](docs/estado-del-arte/A%20comprehensive%20review%20of%20topologies%20for%20photovoltaic%20I%E2%80%93V%20curve%20tracer.pdf).
2. Casado et al. (2022). *Raspberry Pi based photovoltaic I–V curve tracer*. [PDF](docs/estado-del-arte/Raspberry%20Pi%20based%20photovoltaic%20I-V%20curve%20tracer.pdf).
3. Li et al. (2021). *Fault diagnosis of photovoltaic panels using full I–V characteristics and machine learning techniques*. [PDF](docs/estado-del-arte/Fault%20diagnosis%20of%20photovoltaic%20panels%20using%20full%20I%E2%80%93V%20characteristics%20and%20machine%20learning%20techniques.pdf).
