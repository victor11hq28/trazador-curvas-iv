/* Demostración del Tensite EM200-PH de 200 W por BLE y diagnóstico SVM en el ESP32. */
#include <Arduino.h>
#include <BLEDevice.h>
#include <BLEServer.h>
#include "procesamiento_svm.h"
#include "curvas_demo.h"

#if !defined(CONFIG_IDF_TARGET_ESP32)
#error Selecciona ESP32 Dev Module para este prototipo.
#endif

static const char SERVICIO[] = "c6030701-806c-4e25-a8e9-6cf70d958425";
static const char ORDEN[] = "c6030702-806c-4e25-a8e9-6cf70d958425";
static const char ESTADO[] = "c6030703-806c-4e25-a8e9-6cf70d958425";
static const char DATOS[] = "c6030704-806c-4e25-a8e9-6cf70d958425";

constexpr uint8_t VERSION = 2;
constexpr uint8_t NUEVO = 1;
constexpr uint8_t ELEGIR_BLOQUE = 2;
constexpr size_t CABECERA_RESULTADO = 39;
constexpr size_t BYTES_RESULTADO = CABECERA_RESULTADO + 4 * PUNTOS_CURVA;
constexpr size_t BYTES_BLOQUE = 16;  // Junto con 4 de cabecera cabe en el MTU básico.
constexpr size_t CANTIDAD_BLOQUES = (BYTES_RESULTADO + BYTES_BLOQUE - 1) / BYTES_BLOQUE;

struct Estado {
    uint32_t actual = 0, ultimo = 0;
    bool ocupado = false, pendiente = false, error = false, anunciar = false;
    uint8_t bloque = 0;
    uint8_t resultado[BYTES_RESULTADO] = {};
};
static Estado estado;
static portMUX_TYPE mutexEstado = portMUX_INITIALIZER_UNLOCKED;
static float capturaV[MAX_MUESTRAS_DEMO], capturaI[MAX_MUESTRAS_DEMO];
static float vMalla[PUNTOS_CURVA], iMalla[PUNTOS_CURVA], entradas[MODELO_ENTRADAS];
static TrabajoSvm trabajo;
static size_t siguienteCaso = 0;

void u16(uint8_t *destino, uint16_t valor) {
    destino[0] = valor & 255;
    destino[1] = valor >> 8;
}

void u32(uint8_t *destino, uint32_t valor) {
    for (int i = 0; i < 4; ++i) destino[i] = (valor >> (8*i)) & 255;
}

void real32(uint8_t *destino, float valor) {
    uint32_t bits;
    static_assert(sizeof(bits) == sizeof(valor), "Se requiere float32");
    memcpy(&bits, &valor, sizeof(bits));
    u32(destino, bits);
}

class Control : public BLECharacteristicCallbacks {
    void onWrite(BLECharacteristic *caracteristica) override {
        const auto n = caracteristica->getLength();
        const uint8_t *orden = caracteristica->getData();
        if (!orden || !n) return;
        portENTER_CRITICAL(&mutexEstado);
        if (n == 1 && orden[0] == NUEVO && !estado.ocupado) {
            ++estado.actual;
            estado.ocupado = estado.pendiente = true;
            estado.error = false;
        } else if (n == 2 && orden[0] == ELEGIR_BLOQUE && orden[1] < CANTIDAD_BLOQUES) {
            estado.bloque = orden[1];
        }
        portEXIT_CRITICAL(&mutexEstado);
    }
};

class EstadoLectura : public BLECharacteristicCallbacks {
    void onRead(BLECharacteristic *caracteristica) override {
        uint8_t datos[10] = {VERSION};
        portENTER_CRITICAL(&mutexEstado);
        datos[1] = (estado.ocupado ? 1 : 0) | (estado.ultimo ? 2 : 0) | (estado.error ? 4 : 0);
        u32(datos + 2, estado.actual);
        u32(datos + 6, estado.ultimo);
        portEXIT_CRITICAL(&mutexEstado);
        caracteristica->setValue(datos, sizeof(datos));
    }
};

class DatosLectura : public BLECharacteristicCallbacks {
    void onRead(BLECharacteristic *caracteristica) override {
        uint8_t datos[4 + BYTES_BLOQUE] = {};
        portENTER_CRITICAL(&mutexEstado);
        datos[0] = estado.bloque;
        const size_t inicio = estado.bloque * BYTES_BLOQUE;
        if (estado.ultimo) {
            datos[1] = std::min(BYTES_RESULTADO - inicio, BYTES_BLOQUE);
            u16(datos + 2, estado.ultimo & 0xffff);
            memcpy(datos + 4, estado.resultado + inicio, datos[1]);
        }
        portEXIT_CRITICAL(&mutexEstado);
        caracteristica->setValue(datos, 4 + datos[1]);
    }
};

class ServidorCallbacks : public BLEServerCallbacks {
    void onDisconnect(BLEServer *) override {
        portENTER_CRITICAL(&mutexEstado);
        estado.anunciar = true;
        portEXIT_CRITICAL(&mutexEstado);
    }
};

static Control control;
static EstadoLectura estadoLectura;
static DatosLectura datosLectura;
static ServidorCallbacks servidorCallbacks;

void calcular(uint32_t id) {
    const CurvaDemo &c = CURVAS_DEMO[siguienteCaso];
    siguienteCaso = (siguienteCaso + 1) % CANTIDAD_DEMOS;
    memcpy(capturaV, c.tension, c.cantidad * sizeof(float));
    memcpy(capturaI, c.corriente, c.cantidad * sizeof(float));
    ResumenCurva m;
    const char *error = nullptr;
    int clase = -1;
    if (prepararCurva(capturaV, capturaI, c.cantidad, c.irradiancia, c.temperatura,
                     vMalla, iMalla, entradas, &m, &error)) {
        clase = predecirSvm(entradas, &trabajo, nullptr, nullptr, yield);
    }
    uint8_t datos[BYTES_RESULTADO] = {};
    if (clase >= 0) {
        datos[0] = VERSION;
        datos[1] = clase;
        u16(datos + 2, PUNTOS_CURVA);
        datos[4] = 1;  // Caso simulado.
        u32(datos + 5, id);
        u16(datos + 9, c.id);
        const float resumen[] = {m.voc, m.isc, m.pmp, m.vmp, m.imp, c.irradiancia, c.temperatura};
        for (size_t k = 0; k < 7; ++k) real32(datos + 11 + 4*k, resumen[k]);
        for (size_t k = 0; k < PUNTOS_CURVA; ++k) real32(datos + CABECERA_RESULTADO + 4*k, iMalla[k]);
    }
    portENTER_CRITICAL(&mutexEstado);
    if (clase >= 0) {
        memcpy(estado.resultado, datos, sizeof(datos));
        estado.ultimo = id;
    }
    estado.error = clase < 0;
    estado.ocupado = false;
    portEXIT_CRITICAL(&mutexEstado);
    Serial.printf("TRAZADOR_BLE_RESULTADO,%u,%u,%s\n", (unsigned)id, c.id,
                  clase >= 0 ? MODELO_CLASES[clase] : "error");
}

void setup() {
    Serial.begin(115200);
    BLEDevice::init("Trazador Tensite");
    BLEServer *servidor = BLEDevice::createServer();
    servidor->setCallbacks(&servidorCallbacks);
    BLEService *servicio = servidor->createService(SERVICIO);
    servicio->createCharacteristic(ORDEN, BLECharacteristic::PROPERTY_WRITE)->setCallbacks(&control);
    servicio->createCharacteristic(ESTADO, BLECharacteristic::PROPERTY_READ)->setCallbacks(&estadoLectura);
    servicio->createCharacteristic(DATOS, BLECharacteristic::PROPERTY_READ)->setCallbacks(&datosLectura);
    servicio->start();
    BLEAdvertising *anuncio = BLEDevice::getAdvertising();
    anuncio->addServiceUUID(SERVICIO);
    anuncio->setScanResponse(true);
    BLEDevice::startAdvertising();
    Serial.printf("TRAZADOR_BLE_LISTO,%s,%s,%u\n", SERVICIO, "d0ae5b3a2519",
                  (unsigned)ESP.getFreeHeap());
}

void loop() {
    uint32_t id = 0;
    bool anunciar = false;
    portENTER_CRITICAL(&mutexEstado);
    if (estado.pendiente) {
        id = estado.actual;
        estado.pendiente = false;
    }
    if (estado.anunciar) {
        anunciar = true;
        estado.anunciar = false;
        estado.bloque = 0;
    }
    portEXIT_CRITICAL(&mutexEstado);
    if (anunciar) BLEDevice::startAdvertising();
    if (id) calcular(id);
    delay(5);
}
