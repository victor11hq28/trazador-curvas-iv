/* Prueba por USB del SVM de curva directa del Singfo.
   Cuatro barridos simulados y las 240 entradas de la partición de prueba. */

#include <Arduino.h>
#include "procesamiento_svm.h"
#include "curvas_demo.h"
#include "entradas_prueba.h"

#if !defined(CONFIG_IDF_TARGET_ESP32)
#error Selecciona ESP32 Dev Module para el ESP32 clasico.
#endif

static float voltajes[MAX_MUESTRAS_DEMO];
static float corrientes[MAX_MUESTRAS_DEMO];
static float voltajesMalla[PUNTOS_CURVA];
static float corrientesMalla[PUNTOS_CURVA];
static float entradas[MODELO_ENTRADAS];
static TrabajoSvm trabajo;

void probarBarridos() {
    for (size_t k = 0; k < CANTIDAD_DEMOS; ++k) {
        const CurvaDemo &c = CURVAS_DEMO[k];
        memcpy(voltajes, c.tension, c.cantidad * sizeof(float));
        memcpy(corrientes, c.corriente, c.cantidad * sizeof(float));
        ResumenCurva resumen;
        const char *error = nullptr;
        uint32_t inicio = micros();
        bool valida = prepararCurva(voltajes, corrientes, c.cantidad,
            c.irradiancia, c.temperatura, voltajesMalla, corrientesMalla,
            entradas, &resumen, &error);
        uint32_t preparacionUs = micros() - inicio;

        if (!valida) {
            Serial.printf("SINGFO_RAW_ERROR,%u,%s\n", c.id, error);
            continue;
        }
        inicio = micros();
        int clase = predecirSvm(entradas, &trabajo, nullptr, nullptr, yield);
        uint32_t svmUs = micros() - inicio;
        const char *diagnostico = clase < 0 ? "curva_invalida" : MODELO_CLASES[clase];
        Serial.printf("SINGFO_RAW,%u,%u,%s,%s,%s,%u,%u,%.6f,%.6f\n",
            c.id, c.cantidad, c.claseReal, MODELO_CLASES[c.clasePython], diagnostico,
            (unsigned)preparacionUs, (unsigned)svmUs, resumen.isc, resumen.voc);
    }
}

void probarEntradas() {
    uint32_t menor = UINT32_MAX, mayor = 0, suma = 0;
    unsigned iguales = 0;
    for (size_t k = 0; k < CANTIDAD_ENTRADAS_PRUEBA; ++k) {
        uint32_t inicio = micros();
        int clase = predecirSvm(ENTRADAS_PRUEBA[k], &trabajo, nullptr, nullptr, yield);
        uint32_t duracion = micros() - inicio;
        if (duracion < menor) menor = duracion;
        if (duracion > mayor) mayor = duracion;
        suma += duracion;
        if (clase == CLASES_PYTHON[k]) {
            ++iguales;
        } else {
            Serial.printf("SINGFO_DIFERENCIA,%u,%u,%d\n",
                          IDS_PRUEBA[k], CLASES_PYTHON[k], clase);
        }
    }
    Serial.printf("SINGFO_SUITE,%u,%u,%u,%u,%.3f\n",
        CANTIDAD_ENTRADAS_PRUEBA, iguales, (unsigned)menor, (unsigned)mayor,
        (double)suma / CANTIDAD_ENTRADAS_PRUEBA);
}

void ejecutarPrueba() {
    Serial.printf("SINGFO_INICIO,%s,%u,%u,%u\n", ESP.getChipModel(),
        (unsigned)ESP.getCpuFreqMHz(), (unsigned)ESP.getFlashChipSize(),
        MODELO_PUNTOS_CURVA);
    Serial.printf("SINGFO_MODELO,%u,%u,%s\n", MODELO_ENTRADAS,
        MODELO_SOPORTES, MODELO_SHA_CORTO);
    probarBarridos();
    probarEntradas();
    const unsigned buffers = sizeof(voltajes) + sizeof(corrientes)
        + sizeof(voltajesMalla) + sizeof(corrientesMalla) + sizeof(entradas) + sizeof(trabajo);
    Serial.printf("SINGFO_MEM,%u,%u,%u,%u,%u\n",
        (unsigned)ESP.getFreeHeap(), (unsigned)ESP.getMinFreeHeap(),
        (unsigned)ESP.getMaxAllocHeap(), (unsigned)ESP.getPsramSize(), buffers);
    Serial.println("SINGFO_FIN");
}

void setup() {
    Serial.begin(115200);
    delay(800);
    ejecutarPrueba();
}

void loop() {
    if (Serial.available()) {
        const char c = Serial.read();
        if (c == 't' || c == 'T') ejecutarPrueba();
    }
    delay(20);
}
