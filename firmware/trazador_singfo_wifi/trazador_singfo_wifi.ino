/* Interfaz local de prueba para el ESP32 clásico y el SVM de 40 puntos. */
#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include <atomic>
#include "procesamiento_svm.h"
#include "curvas_demo.h"
#include "pagina_web.h"

#if !defined(CONFIG_IDF_TARGET_ESP32)
#error Selecciona ESP32 Dev Module para este prototipo.
#endif

static const char RED[] = "Trazador-IV";
#include "credenciales.h"
static const char *CABECERAS[] = {"X-Trazador-UI"};
static WebServer servidor(80);

// El resultado anterior sigue disponible hasta que otro barrido termina.
struct Barrido {
    uint32_t id;
    uint16_t caso;
    float irradiancia, temperatura;
    int clase;
    ResumenCurva resumen;
    float tension[PUNTOS_CURVA];
    float corriente[PUNTOS_CURVA];
};
static Barrido ultimo, pendiente;
static float capturaV[MAX_MUESTRAS_DEMO], capturaI[MAX_MUESTRAS_DEMO];
static float entradas[MODELO_ENTRADAS];
static TrabajoSvm trabajo;
static uint32_t secuencia = 0, proximoFragmento = 0;
static size_t siguienteCaso = 0, leidas = 0;
static const CurvaDemo *midiendo = nullptr;
static const char *errorBarrido = nullptr;
static std::atomic<bool> comprobando{false};

void json(int codigo, const String &contenido) {
    servidor.sendHeader("Cache-Control", "no-store");
    servidor.send(codigo, "application/json; charset=utf-8", contenido);
}

void enviarEstado() {
    String datos = F("{\"ocupado\":");
    datos += midiendo ? "true" : "false";
    datos += F(",\"ultimo_id\":");
    datos += ultimo.id;
    datos += F(",\"error\":");
    // Mensaje fijo para el navegador. El detalle del error se registra por USB.
    datos += errorBarrido ? "\"No se pudo procesar el barrido.\"" : "null";
    datos += '}';
    json(200, datos);
}

void iniciarBarrido() {
    if (servidor.header("X-Trazador-UI") != "1") {
        json(400, F("{\"mensaje\":\"Solicitud de barrido no válida.\"}"));
        return;
    }
    if (midiendo) {
        json(409, String(F("{\"barrido_id\":")) + pendiente.id + '}');
        return;
    }
    midiendo = &CURVAS_DEMO[siguienteCaso];
    siguienteCaso = (siguienteCaso + 1) % CANTIDAD_DEMOS;
    pendiente.id = ++secuencia;
    pendiente.caso = midiendo->id;
    pendiente.irradiancia = midiendo->irradiancia;
    pendiente.temperatura = midiendo->temperatura;
    errorBarrido = nullptr;
    leidas = 0;
    proximoFragmento = millis();
    json(202, String(F("{\"barrido_id\":")) + pendiente.id + '}');
}

void reprocesarBarrido() {
    if (!midiendo || static_cast<int32_t>(millis() - proximoFragmento) < 0) return;
    // Se reproducen las muestras en bloques para poder seguir atendiendo la página.
    const size_t n = std::min<size_t>(48, midiendo->cantidad - leidas);
    memcpy(capturaV + leidas, midiendo->tension + leidas, n * sizeof(float));
    memcpy(capturaI + leidas, midiendo->corriente + leidas, n * sizeof(float));
    leidas += n;
    proximoFragmento = millis() + 14;
    if (leidas < midiendo->cantidad) return;

    if (prepararCurva(capturaV, capturaI, leidas, pendiente.irradiancia,
                     pendiente.temperatura, pendiente.tension, pendiente.corriente,
                     entradas, &pendiente.resumen, &errorBarrido)) {
        pendiente.clase = predecirSvm(entradas, &trabajo, nullptr, nullptr, yield);
        if (pendiente.clase >= 0) ultimo = pendiente;
        else errorBarrido = "Clasificador rechazó las entradas.";
    }
    if (errorBarrido) Serial.printf("TRAZADOR_ERROR,%s\n", errorBarrido);
    midiendo = nullptr;
}

void numero(String &out, const char *llave, float valor) {
    out += F(",\"");
    out += llave;
    out += F("\":");
    out += String(valor, 5);
}

void arreglo(String &out, const char *llave, const float *valores) {
    out += F(",\"");
    out += llave;
    out += F("\":[");
    for (size_t k = 0; k < PUNTOS_CURVA; ++k) {
        if (k) out += ',';
        out += String(valores[k], 5);
    }
    out += ']';
}

void enviarUltimo() {
    if (!ultimo.id) {
        json(404, F("{\"codigo\":\"sin_barrido\",\"mensaje\":\"Realiza el primer barrido.\"}"));
        return;
    }
    String datos;
    datos.reserve(1400);
    datos += F("{\"id\":");
    datos += ultimo.id;
    datos += F(",\"caso\":");
    datos += ultimo.caso;
    datos += F(",\"diagnostico\":\"");
    datos += MODELO_CLASES[ultimo.clase];
    datos += F("\",\"simulado\":true");
    numero(datos, "voc_V", ultimo.resumen.voc);
    numero(datos, "isc_A", ultimo.resumen.isc);
    numero(datos, "pmp_W", ultimo.resumen.pmp);
    numero(datos, "vmp_V", ultimo.resumen.vmp);
    numero(datos, "imp_A", ultimo.resumen.imp);
    numero(datos, "irradiancia_Wm2", ultimo.irradiancia);
    numero(datos, "temperatura_C", ultimo.temperatura);
    arreglo(datos, "tension_V", ultimo.tension);
    arreglo(datos, "corriente_A", ultimo.corriente);
    datos += '}';
    json(200, datos);
}

// El comando serie v comprueba el servidor desde la propia placa. Este
// cliente usa otra tarea para que el servidor siga atendiendo las peticiones.
String peticionPrueba(const char *metodo, const char *ruta, int esperado) {
    NetworkClient cliente;
    if (!cliente.connect(IPAddress(127, 0, 0, 1), 80, 1200)) return "";
    cliente.setTimeout(1000);
    cliente.printf("%s %s HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n"
                   "X-Trazador-UI: 1\r\nContent-Length: 0\r\n\r\n", metodo, ruta);
    const String estado = cliente.readStringUntil('\n');
    if (!estado.startsWith(String("HTTP/1.1 ") + esperado + ' ')) return "";
    size_t longitud = 0;
    while (cliente.connected() || cliente.available()) {
        String linea = cliente.readStringUntil('\n');
        if (linea == "\r" || linea.isEmpty()) break;
        linea.toLowerCase();
        if (linea.startsWith("content-length:")) longitud = linea.substring(15).toInt();
    }
    if (!longitud || longitud > sizeof(PAGINA_WEB)) return "";
    String cuerpo;
    if (!cuerpo.reserve(longitud)) return "";
    char bloque[192];
    while (longitud) {
        const size_t n = cliente.readBytes(bloque, std::min(longitud, sizeof(bloque)));
        if (!n || !cuerpo.concat(bloque, n)) return "";
        longitud -= n;
    }
    return cuerpo;
}

void comprobarHttp(void *) {
    bool ok = peticionPrueba("GET", "/", 200).indexOf("Realizar nuevo barrido") >= 0
        && peticionPrueba("GET", "/api/ultimo", 404).indexOf("sin_barrido") >= 0;
    for (size_t k = 0; k < CANTIDAD_DEMOS && ok; ++k) {
        const String respuesta = peticionPrueba("POST", "/api/barrido", 202);
        ok = respuesta == String("{\"barrido_id\":") + (k + 1) + '}';
        if (ok && k == 0) {
            ok = peticionPrueba("POST", "/api/barrido", 409) == respuesta;
        }
        bool terminado = false;
        for (int intento = 0; ok && !terminado && intento < 35; ++intento) {
            const String estado = peticionPrueba("GET", "/api/estado", 200);
            terminado = estado.indexOf("\"ocupado\":false") >= 0;
            if (!terminado) delay(45);
        }
        const String datos = terminado ? peticionPrueba("GET", "/api/ultimo", 200) : "";
        const CurvaDemo &c = CURVAS_DEMO[k];
        const String clase = MODELO_CLASES[c.clasePython];
        ok = ok && datos.startsWith(String("{\"id\":") + (k + 1) + ',')
            && datos.indexOf(String("\"caso\":") + c.id + ',') >= 0
            && datos.indexOf(String("\"diagnostico\":\"") + clase + '"') >= 0
            && datos.indexOf("\"tension_V\":[") >= 0 && datos.indexOf("\"corriente_A\":[") >= 0
            && peticionPrueba("GET", "/api/ultimo", 200) == datos;
        Serial.printf("TRAZADOR_HTTP_CASO,%u,%s,%s\n", c.id, clase.c_str(), ok ? "OK" : "ERROR");
    }
    Serial.printf("TRAZADOR_HTTP_FIN,%s,%u,%u\n", ok ? "OK" : "ERROR",
                  (unsigned)ESP.getFreeHeap(), (unsigned)ESP.getMinFreeHeap());
    comprobando.store(false);
    vTaskDelete(nullptr);
}

void setup() {
    Serial.begin(115200);
    WiFi.mode(WIFI_AP);
    if (!WiFi.softAP(RED, CLAVE)) {
        Serial.println("TRAZADOR_WIFI_ERROR");
        return;
    }
    servidor.collectHeaders(CABECERAS, 1);
    servidor.on("/", HTTP_GET, [] {
        servidor.send_P(200, "text/html; charset=utf-8", PAGINA_WEB, sizeof(PAGINA_WEB) - 1);
    });
    servidor.on("/api/estado", HTTP_GET, enviarEstado);
    servidor.on("/api/ultimo", HTTP_GET, enviarUltimo);
    servidor.on("/api/barrido", HTTP_POST, iniciarBarrido);
    servidor.onNotFound([] { json(404, F("{\"mensaje\":\"Ruta no disponible.\"}")); });
    servidor.begin();
    Serial.printf("TRAZADOR_WIFI_LISTO,%s,%s,%s\n", RED,
                  WiFi.softAPIP().toString().c_str(), MODELO_SHA_CORTO);
}

void loop() {
    servidor.handleClient();
    reprocesarBarrido();
    if (Serial.available() && Serial.read() == 'v' && !midiendo && !comprobando.exchange(true)) {
        ultimo.id = secuencia = siguienteCaso = 0;
        errorBarrido = nullptr;
        if (xTaskCreate(comprobarHttp, "http-check", 6144, nullptr, 1, nullptr) != pdPASS) {
            comprobando.store(false);
            Serial.println("TRAZADOR_HTTP_FIN,ERROR");
        }
    }
    delay(2);
}
