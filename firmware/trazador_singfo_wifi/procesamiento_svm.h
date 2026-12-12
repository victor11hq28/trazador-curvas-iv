#ifndef PROCESAMIENTO_SVM_H
#define PROCESAMIENTO_SVM_H

/* Núcleo C compatible con C++: se prueba en PC y se compila para Arduino.
   No entrena: utiliza los números exportados del SVM y escalador originales. */
#include <math.h>
#include <float.h>
#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>
#include "modelo_svm.h"

#define PUNTOS_CURVA MODELO_PUNTOS_CURVA
#if MODELO_ENTRADAS != PUNTOS_CURVA + 3
#error La dimension del modelo debe incluir corrientes, Voc, irradiancia y temperatura.
#endif

typedef struct {
    float isc, voc, vmp, imp, pmp, ff;
    uint16_t muestrasUnicas;
} ResumenCurva;

/* Estos buffers se reservan una sola vez, fuera de la pila de la tarea. */
typedef struct {
    float normalizada[MODELO_ENTRADAS];
    float kernels[MODELO_SOPORTES];
} TrabajoSvm;

static inline bool numeroFinito(float x) {
    return x == x && fabsf(x) <= FLT_MAX;
}

/* Modifica los buffers capturados para eliminar voltajes repetidos.
   Los datos de demostración en flash nunca se modifican. */
static inline bool prepararCurva(
    float *v, float *i, size_t n, float irradiancia, float temperatura,
    float *vMalla, float *iMalla, float *entradas,
    ResumenCurva *resumen, const char **error
) {
    *error = NULL;
    if (n < 3 || !numeroFinito(irradiancia) || irradiancia <= 0.0f ||
        !numeroFinito(temperatura) || temperatura <= -273.15f) {
        *error = "Cantidad de muestras o variables ambientales invalidas";
        return false;
    }
    for (size_t k = 0; k < n; ++k) {
        if (!numeroFinito(v[k]) || !numeroFinito(i[k]) || v[k] < -1e-8f ||
            (k > 0 && v[k] < v[k - 1])) {
            *error = "Valores no finitos o tension no creciente";
            return false;
        }
    }
    if (fabsf(v[0]) > 1e-8f || i[0] <= 0.0f) {
        *error = "El barrido debe empezar en V=0 con Isc positiva";
        return false;
    }

    /* Encuentra el primer cruce I=0, igual que la preparación de Python. */
    size_t cruce = 0;
    while (cruce < n && i[cruce] > 0.0f) ++cruce;
    if (cruce == 0 || cruce == n) {
        *error = "El barrido no alcanza un cruce de I=0";
        return false;
    }
    float fraccion = i[cruce - 1] / (i[cruce - 1] - i[cruce]);
    float voc = v[cruce - 1] + fraccion * (v[cruce] - v[cruce - 1]);
    if (!numeroFinito(voc) || voc <= 0.0f) {
        *error = "Voc no es positiva";
        return false;
    }

    /* Comprime en el propio buffer y conserva el primer valor de cada V. */
    size_t unicas = 0;
    for (size_t k = 0; k < cruce; ++k) {
        if (unicas == 0 || v[k] > v[unicas - 1]) {
            v[unicas] = v[k];
            i[unicas] = i[k];
            ++unicas;
        }
    }
    if (voc > v[unicas - 1]) {
        v[unicas] = voc;
        i[unicas] = 0.0f;
        ++unicas;
    } else {
        /* En float32 dos V muy próximas pueden redondearse al mismo valor. */
        i[unicas - 1] = 0.0f;
    }
    if (unicas < 2) {
        *error = "Resolucion de tension insuficiente";
        return false;
    }

    /* Reconstruye una malla de PUNTOS_CURVA puntos desde 0 hasta Voc. */
    size_t izquierda = 0;
    float pmp = -1.0f;
    int indiceMpp = 0;
    for (int p = 0; p < PUNTOS_CURVA; ++p) {
        float objetivo = voc * ((float)p / (PUNTOS_CURVA - 1));
        while (izquierda + 1 < unicas - 1 && v[izquierda + 1] < objetivo) {
            ++izquierda;
        }
        float ancho = v[izquierda + 1] - v[izquierda];
        float f = (objetivo - v[izquierda]) / ancho;
        if (f < 0.0f) f = 0.0f;
        if (f > 1.0f) f = 1.0f;
        vMalla[p] = objetivo;
        iMalla[p] = (1.0f - f) * i[izquierda] + f * i[izquierda + 1];
        if (p == PUNTOS_CURVA - 1) iMalla[p] = 0.0f;
        entradas[p] = iMalla[p];
        float potencia = vMalla[p] * iMalla[p];
        if (potencia > pmp) {
            pmp = potencia;
            indiceMpp = p;
        }
    }
    entradas[PUNTOS_CURVA] = voc;
    entradas[PUNTOS_CURVA + 1] = irradiancia;
    entradas[PUNTOS_CURVA + 2] = temperatura;
    resumen->isc = iMalla[0];
    resumen->voc = voc;
    resumen->vmp = vMalla[indiceMpp];
    resumen->imp = iMalla[indiceMpp];
    resumen->pmp = pmp;
    resumen->ff = pmp / (resumen->isc * voc);
    resumen->muestrasUnicas = (uint16_t)unicas;
    return true;
}

/* SVM RBF multiclase mediante seis comparaciones entre parejas.
   El orden de clases y de coeficientes es el del modelo scikit-learn/libsvm.
   Los votos no son probabilidades. Puede ceder CPU periódicamente en Arduino. */
static inline int predecirSvm(
    const float *entradas, TrabajoSvm *trabajo,
    float *decisiones, uint8_t *votosSalida, void (*cederCPU)(void)
) {
    for (int j = 0; j < MODELO_ENTRADAS; ++j) {
        if (!numeroFinito(entradas[j])) return -1;
        trabajo->normalizada[j] =
            (entradas[j] - MODELO_MEDIA[j]) / MODELO_ESCALA[j];
    }
    for (int s = 0; s < MODELO_SOPORTES; ++s) {
        float distancia2 = 0.0f;
        for (int j = 0; j < MODELO_ENTRADAS; ++j) {
            float diferencia = trabajo->normalizada[j] - MODELO_VECTORES[s][j];
            distancia2 += diferencia * diferencia;
        }
        trabajo->kernels[s] = expf(-MODELO_GAMMA * distancia2);
        if (cederCPU != NULL && (s % 16) == 0) cederCPU();
    }

    int inicio[MODELO_CLASES_N];
    uint8_t votos[MODELO_CLASES_N] = {0};
    inicio[0] = 0;
    for (int c = 1; c < MODELO_CLASES_N; ++c) {
        inicio[c] = inicio[c - 1] + MODELO_POR_CLASE[c - 1];
    }
    int pareja = 0;
    for (int a = 0; a < MODELO_CLASES_N; ++a) {
        for (int b = a + 1; b < MODELO_CLASES_N; ++b) {
            float suma = 0.0f;
            for (int k = 0; k < MODELO_POR_CLASE[a]; ++k) {
                int s = inicio[a] + k;
                suma += MODELO_COEF[b - 1][s] * trabajo->kernels[s];
            }
            for (int k = 0; k < MODELO_POR_CLASE[b]; ++k) {
                int s = inicio[b] + k;
                suma += MODELO_COEF[a][s] * trabajo->kernels[s];
            }
            suma += MODELO_INTERCEPTO[pareja];
            if (decisiones != NULL) decisiones[pareja] = suma;
            if (suma > 0.0f) ++votos[a];
            else ++votos[b];
            ++pareja;
        }
    }
    int ganadora = 0;
    for (int c = 0; c < MODELO_CLASES_N; ++c) {
        if (votosSalida != NULL) votosSalida[c] = votos[c];
        if (votos[c] > votos[ganadora]) ganadora = c;
    }
    return ganadora;
}

#endif
