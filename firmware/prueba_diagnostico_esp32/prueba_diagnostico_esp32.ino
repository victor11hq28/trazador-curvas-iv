/* Prueba para ESP32 clasico / ESP32 Dev Module, flash de 4 MB.
   Reproduce cuatro barridos simulados y clasifica cada uno con el SVM real.
   Todo el barrido es virtual: no se leen sensores ni se controla una carga. */

#include <Arduino.h>
#include "procesamiento_svm.h"
#include "curvas_demo.h"

#if !defined(CONFIG_IDF_TARGET_ESP32)
#error Selecciona ESP32 Dev Module: esta prueba corresponde al ESP32 clasico.
#endif

// Cambia a true para ver todas las muestras como filas V,I por el puerto serie.
const bool IMPRIMIR_MUESTRAS = false;
// Solo hace que la adquisicion virtual sea visible en el tiempo; no modela un ADC.
const uint32_t PAUSA_ENTRE_MUESTRAS_US = 1000;

// Buffers de trabajo: permanecen en RAM y se reutilizan entre las curvas.
// Los parametros grandes del modelo y las curvas de ejemplo son constantes en flash.
static float voltajes[MAX_MUESTRAS_DEMO];
static float corrientes[MAX_MUESTRAS_DEMO];
static float voltajes256[PUNTOS_CURVA];
static float corrientes256[PUNTOS_CURVA];
static float entradas[MODELO_ENTRADAS];
static TrabajoSvm trabajo;

void mostrarMemoria() {
    Serial.printf("RAM libre: %u bytes; minimo libre: %u bytes\n",
                  (unsigned)ESP.getFreeHeap(), (unsigned)ESP.getMinFreeHeap());
    Serial.printf("Mayor bloque libre: %u bytes; PSRAM habilitada: %u bytes\n",
                  (unsigned)ESP.getMaxAllocHeap(), (unsigned)ESP.getPsramSize());
}

// Esta funcion es el lugar que en otra etapa se reemplazaria por lectura de sensores.
void leerSensoresSimulados(const CurvaDemo &curva, size_t muestra,
                          float &tension, float &corriente) {
    tension = curva.tension[muestra];
    corriente = curva.corriente[muestra];
}

void simularBarrido(const CurvaDemo &curva) {
    Serial.println("\n--------------------------------------------");
    Serial.printf("BARRIDO SIMULADO: caso %u, %u muestras\n",
                  curva.id, curva.cantidad);
    Serial.printf("G = %.2f W/m2; T = %.2f C\n",
                  curva.irradiancia, curva.temperatura);
    uint32_t inicio = micros();
    for (size_t k = 0; k < curva.cantidad; ++k) {
        leerSensoresSimulados(curva, k, voltajes[k], corrientes[k]);
        if (IMPRIMIR_MUESTRAS) {
            Serial.printf("%.6f,%.6f\n", voltajes[k], corrientes[k]);
        }
        if (PAUSA_ENTRE_MUESTRAS_US > 0) {
            delayMicroseconds(PAUSA_ENTRE_MUESTRAS_US);
        }
        if ((k % 32) == 0) yield();
    }
    Serial.printf("Captura virtual terminada: %.3f ms\n",
                  (micros() - inicio) / 1000.0f);
    Serial.printf("Primera muestra: %.4f V, %.4f A\n", voltajes[0], corrientes[0]);
    Serial.printf("Ultima muestra: %.4f V, %.4f A\n",
                  voltajes[curva.cantidad - 1], corrientes[curva.cantidad - 1]);
}

void procesarBarrido(const CurvaDemo &curva) {
    ResumenCurva resumen;
    const char *error = NULL;
    uint32_t inicio = micros();
    bool valida = prepararCurva(
        voltajes, corrientes, curva.cantidad, curva.irradiancia, curva.temperatura,
        voltajes256, corrientes256, entradas, &resumen, &error
    );
    uint32_t preparacionUs = micros() - inicio;
    if (!valida) {
        Serial.printf("Curva rechazada: %s\n", error);
        return;
    }
    Serial.printf("Remuestreo: %d puntos; Isc=%.4f A; Voc=%.4f V\n",
                  PUNTOS_CURVA, resumen.isc, resumen.voc);
    Serial.printf("MPP: %.4f V, %.4f A, %.4f W; FF=%.4f\n",
                  resumen.vmp, resumen.imp, resumen.pmp, resumen.ff);

    uint8_t votos[MODELO_CLASES_N];
    inicio = micros();
    int clase = predecirSvm(entradas, &trabajo, NULL, votos, yield);
    uint32_t inferenciaUs = micros() - inicio;
    if (clase < 0) {
        Serial.println("No se pudo clasificar: entrada no finita");
        return;
    }
    // Las referencias solo se muestran DESPUES; no se usan para decidir la clase.
    Serial.printf("DIAGNOSTICO SVM: %s\n", MODELO_CLASES[clase]);
    Serial.printf("Condicion simulada: %s\n", curva.claseReal);
    Serial.printf("Referencia Python: %s; coincide: %s\n",
                  MODELO_CLASES[curva.clasePython],
                  clase == curva.clasePython ? "SI" : "NO");
    Serial.printf("Preparacion: %.3f ms; escalado + SVM: %.3f ms\n",
                  preparacionUs / 1000.0f, inferenciaUs / 1000.0f);
    mostrarMemoria();
}

void ejecutarCaso(size_t indice) {
    if (indice >= CANTIDAD_DEMOS) return;
    simularBarrido(CURVAS_DEMO[indice]);
    procesarBarrido(CURVAS_DEMO[indice]);
}

void ejecutarTodos() {
    for (size_t k = 0; k < CANTIDAD_DEMOS; ++k) {
        ejecutarCaso(k);
        delay(500);
    }
    Serial.println("\nFIN: son datos simulados, no una validacion de sensores.");
    Serial.println("Envia t para repetir todos, 1-4 para un caso o m para memoria.");
}

void setup() {
    Serial.begin(115200);
    delay(1500);
    Serial.println("\nPRUEBA DE DIAGNOSTICO I-V EN ESP32");
    Serial.printf("Chip: %s; revision: %u; CPU: %u MHz; flash: %u bytes\n",
                  ESP.getChipModel(), ESP.getChipRevision(),
                  (unsigned)ESP.getCpuFreqMHz(), (unsigned)ESP.getFlashChipSize());
    Serial.printf("SVM: %d entradas, %d soportes, sin PCA\n",
                  MODELO_ENTRADAS, MODELO_SOPORTES);
    Serial.printf("Buffers de captura y calculo: %u bytes\n",
                  (unsigned)(sizeof(voltajes) + sizeof(corrientes)
                  + sizeof(voltajes256) + sizeof(corrientes256)
                  + sizeof(entradas) + sizeof(trabajo)));
    mostrarMemoria();
    ejecutarTodos();
}

void loop() {
    if (Serial.available()) {
        char comando = Serial.read();
        if (comando == 't' || comando == 'T') ejecutarTodos();
        else if (comando >= '1' && comando <= '4') ejecutarCaso(comando - '1');
        else if (comando == 'm' || comando == 'M') mostrarMemoria();
    }
    delay(20);
}
