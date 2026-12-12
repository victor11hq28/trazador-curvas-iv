"""ACS712 de 30 A. Adaptado del ejemplo de newbiely.com para MicroPython."""
from machine import ADC, Pin


def canal_adc(pin):
    adc = ADC(Pin(pin))
    adc.atten(ADC.ATTN_11DB)
    return adc


def media_adc(adc, muestras, minimo=160000, maximo=2400000):
    """Voltios en el pin. Margen conservador para ADC1 del ESP32 clásico."""
    total = 0
    for _ in range(muestras):
        uv = adc.read_uv()
        if not minimo <= uv <= maximo:
            raise ValueError("ADC fuera de rango")
        total += uv
    return total / (1000000 * muestras)


class ACS712:
    def __init__(self, sensor_pin, sensitivity, divider_ratio, samples, zero_volts, signo=1):
        if not (sensitivity > 0 and divider_ratio > 1 and samples >= 1
                and 2.1 < zero_volts < 2.9 and signo in (-1, 1)):
            raise ValueError("Calibracion ACS712")
        self.adc = canal_adc(sensor_pin)
        self.sensitivity = sensitivity
        self.divider_ratio = divider_ratio
        self.samples = samples
        self.zero_volts = zero_volts
        self.signo = signo

    def read_current(self):
        v = media_adc(self.adc, self.samples) * self.divider_ratio
        return self.signo * (v - self.zero_volts) / self.sensitivity
