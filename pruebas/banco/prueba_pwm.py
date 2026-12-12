"""Prueba de PWM en MicroPython con el ESP32 separado de la etapa de potencia."""

import select
import sys
from machine import Pin, PWM
from time import ticks_add, ticks_diff, ticks_ms

GPIO_PWM = 32
FRECUENCIA_HZ = 5000
CICLOS = (10, 25, 50, 75, 90)
SEGUNDOS_POR_PASO = 3


def aplicar(pwm, porcentaje, automatico):
    pwm.duty_u16(round(porcentaje * 65535 / 100))
    modo = "AUTO" if automatico else "MANUAL"
    alto_us = porcentaje * 10000 / FRECUENCIA_HZ
    print("%s | GPIO%d | %d Hz | %.2f %% | Alto esperado %.2f us"
          % (modo, GPIO_PWM, pwm.freq(), porcentaje, alto_us))


def ejecutar():
    consola = select.poll()
    consola.register(sys.stdin, select.POLLIN)
    pin = Pin(GPIO_PWM, Pin.OUT, value=0)
    pwm = PWM(pin, freq=FRECUENCIA_HZ, duty_u16=0)
    try:
        print("Envia 0 a 100 para fijar el porcentaje o AUTO para el barrido.")
        automatico = True
        indice = 0
        siguiente = ticks_ms()
        linea = ""
        while True:
            if automatico and ticks_diff(ticks_ms(), siguiente) >= 0:
                aplicar(pwm, CICLOS[indice], True)
                indice = (indice + 1) % len(CICLOS)
                siguiente = ticks_add(ticks_ms(), SEGUNDOS_POR_PASO * 1000)

            # Leer sin detener el barrido. Acepta LF, CR y CR+LF.
            if not consola.poll(20):
                continue
            caracter = sys.stdin.read(1)
            if caracter not in ("\r", "\n"):
                if len(linea) < 32:
                    linea += caracter
                else:
                    linea = "!" * 32
                continue
            orden = linea.strip().lower()
            linea = ""
            if not orden:
                continue
            if orden == "auto":
                automatico = True
                indice = 0
                siguiente = ticks_ms()
                continue

            try:
                porcentaje = float(orden.replace(",", "."))
                if not 0 <= porcentaje <= 100:
                    raise ValueError
            except ValueError:
                print("Entrada invalida. Envia un numero de 0 a 100 o AUTO.")
                continue
            automatico = False
            aplicar(pwm, porcentaje, False)
    except KeyboardInterrupt:
        pass
    finally:
        pwm.deinit()
        pin.init(Pin.OUT, value=0)


if __name__ == "__main__":
    ejecutar()
