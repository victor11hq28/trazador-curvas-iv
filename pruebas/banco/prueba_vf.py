"""Calibración del sensor V/F por REPL en MicroPython."""
from math import isfinite

PIN_FRECUENCIA = 34
CABECERA = "vin_V,f_Hz,f_min_Hz,f_max_Hz,pulsos,tiempo_ms,contador\n"


def medir_frecuencia(pin_frecuencia=PIN_FRECUENCIA, ventana_ms=1000, repeticiones=3):
    """Cuenta pulsos y devuelve la frecuencia sin aplicar una calibración."""
    if not isinstance(ventana_ms, int) or ventana_ms < 1:
        raise ValueError("La ventana debe ser un entero positivo en ms")
    if not isinstance(repeticiones, int) or repeticiones < 1:
        raise ValueError("Usa al menos una ventana de medición")

    from hardware import LM331FrequencyCounter

    contador = LM331FrequencyCounter(pin_frecuencia, pcnt_id=0)
    try:
        modo = "PCNT" if contador.pcnt is not None else "IRQ"
        muestras = [contador.measure(ventana_ms) for _ in range(repeticiones)]
    finally:
        contador.deinit()

    if any(m["window_ms"] <= 0 for m in muestras):
        raise ValueError("El contador devolvió una ventana sin duración")
    pulsos = sum(m["pulses"] for m in muestras)
    tiempo_ms = sum(m["window_ms"] for m in muestras)
    frecuencias = [m["frequency_hz"] for m in muestras]
    return {"f_Hz": 1000.0 * pulsos / tiempo_ms, "f_min_Hz": min(frecuencias),
            "f_max_Hz": max(frecuencias), "pulsos": pulsos, "tiempo_ms": tiempo_ms,
            "contador": modo}


def capturar(archivo, pin_frecuencia=PIN_FRECUENCIA, ventana_ms=1000, repeticiones=3,
             objetivos=None):
    """Añade pares Vin-f al CSV en el ESP32. Enter vacío termina la serie."""
    print("GPIO%d. Serie en %s" % (pin_frecuencia, archivo))
    with open(archivo, "a") as salida:
        salida.seek(0, 2)
        if salida.tell() == 0:
            salida.write(CABECERA)
        print(CABECERA.strip())
        indice = 0
        while objetivos is None or indice < len(objetivos):
            if objetivos is not None:
                print("Punto %d de %d. Ajusta la fuente a %.4g V y mide en P3."
                      % (indice + 1, len(objetivos), objetivos[indice]))
            entrada = input("Vin medido en P3 [V], o Enter para terminar: ").strip()
            if not entrada:
                break
            try:
                vin = float(entrada.replace(",", "."))
                if not isfinite(vin) or vin < 0:
                    raise ValueError
            except ValueError:
                print("Ingresa la tensión medida como un número finito >= 0.")
                continue

            medida = medir_frecuencia(pin_frecuencia, ventana_ms, repeticiones)
            medida["vin_V"] = vin
            fila = ("%(vin_V).9g,%(f_Hz).9g,%(f_min_Hz).9g,%(f_max_Hz).9g,"
                    "%(pulsos)d,%(tiempo_ms)d,%(contador)s" % medida)
            salida.write(fila + "\n")
            salida.flush()
            indice += 1
            print(fila)
            if medida["pulsos"] == 0:
                print("No se contaron pulsos. Un pulso en esta captura equivale a %.4g Hz."
                      % (1000.0 / medida["tiempo_ms"]))


def ajustar(archivo, vin_min=None, vin_max=None):
    """Ajusta f = m*Vin + b y devuelve (m, b, Vin mínimo, Vin máximo)."""
    with open(archivo) as entrada:
        if entrada.readline().strip() != CABECERA.strip():
            raise ValueError("Cabecera CSV inesperada en " + archivo)
        puntos = []
        for linea in entrada:
            vin, frecuencia = map(float, linea.split(",", 2)[:2])
            if (vin_min is None or vin >= vin_min) and (vin_max is None or vin <= vin_max):
                puntos.append((vin, frecuencia))

    if len({v for v, _ in puntos}) < 3:
        raise ValueError("Se necesitan al menos tres tensiones distintas en " + archivo)
    puntos.sort()
    n = len(puntos)
    media_v = sum(v for v, _ in puntos) / n
    media_f = sum(f for _, f in puntos) / n
    dispersion_v = sum((v - media_v)**2 for v, _ in puntos)
    m = sum((v - media_v) * (f - media_f) for v, f in puntos) / dispersion_v
    if not isfinite(m) or m <= 0:
        raise ValueError("La serie no tiene una pendiente positiva en " + archivo)
    b = media_f - m * media_v
    minimo, maximo = puntos[0][0], puntos[-1][0]

    print("\n" + archivo)
    print("f [Hz] = %.9g * Vin [V] %+.9g" % (m, b))
    print("Vin [V] = (f [Hz] - (%.9g)) / %.9g" % (b, m))
    print("Rango medido para el ajuste: %.9g a %.9g V" % (minimo, maximo))
    print("vin_V,f_Hz,residuo_Hz,error_V")
    residuos = []
    anterior = puntos[0]
    for vin, f in puntos:
        residuo = f - (m * vin + b)
        residuos.append(residuo)
        print("%.9g,%.9g,%+.5g,%+.5g" % (vin, f, residuo, residuo / m))
        if vin > anterior[0] and f <= anterior[1]:
            print("Frecuencia sin aumento entre %.9g y %.9g V." % (anterior[0], vin))
        anterior = (vin, f)

    dispersion_f = sum((f - media_f)**2 for _, f in puntos)
    r2 = 1.0 - sum(r*r for r in residuos) / dispersion_f
    max_hz = max(abs(r) for r in residuos)
    print("R² = %.6f. Error máximo del ajuste = %.5g Hz (%.5g V)." % (r2, max_hz, max_hz / m))
    recta = (m, b, minimo, maximo)
    print("recta = (%.9g, %.9g, %.9g, %.9g)" % recta)
    return recta


def comparar(archivo_base, archivo_offset):
    """Compara la pendiente y el intercepto con y sin offset aplicado."""
    base = ajustar(archivo_base)
    con_offset = ajustar(archivo_offset)
    print("Con offset menos base: pendiente %+.6g Hz/V, intercepto %+.6g Hz."
          % (con_offset[0] - base[0], con_offset[1] - base[1]))
    return base, con_offset


def voltaje_desde_frecuencia(frecuencia_hz, recta):
    """Convierte la frecuencia en voltaje en los bornes P3."""
    m, b, _, _ = recta
    return (frecuencia_hz - b) / m


def leer_voltaje(recta, pin_frecuencia=PIN_FRECUENCIA, ventana_ms=1000, repeticiones=3):
    """Mide una tensión con la recta de la configuración instalada."""
    medida = medir_frecuencia(pin_frecuencia, ventana_ms, repeticiones)
    vin = voltaje_desde_frecuencia(medida["f_Hz"], recta)
    medida["vin_V"] = vin
    medida["en_rango"] = recta[2] <= vin <= recta[3]
    return medida


def validar(recta, vin_referencia, **opciones):
    """Devuelve el error en un punto medido con multímetro y reservado para validar."""
    if not isfinite(vin_referencia) or not recta[2] <= vin_referencia <= recta[3]:
        raise ValueError("El Vin de referencia debe estar dentro del intervalo calibrado")
    medida = leer_voltaje(recta, **opciones)
    medida["error_V"] = medida["vin_V"] - vin_referencia
    return medida
