from machine import Pin
import onewire
from ds18x20 import DS18X20
from time import sleep_ms



"""
El DS18B20 es un sensor de temperatura o termómetro diseñado por la empresa 
Dallas Semiconductor que entrega en su salida el valor de temperatura medido 
en un formato digital empleando el protocolo OneWire, creado por la misma empresa. 
Este protocolo utiliza un único pin de datos para el envío y recepción de información, 
lo que ahorra considerablemente la cantidad de conexiones.

Emplea la conexión de 3 pines: VCC, GND y DATA. 
Se establece la conexión pull up en normal mediante una resistencia de 4700 Ohms.
"""

class DS18B20:
    def __init__(self, sensor_pin, rom=None):
        self.sensor_pin = sensor_pin 
        self.ow = onewire.OneWire(Pin(self.sensor_pin)) #Prepara GPIO4 para usar con OneWire
        self.sensor = DS18X20(self.ow) #define un sensor en ese pin
        self.direcciones = self.sensor.scan()  #Lee el ID del sensor conectado
        if rom is None:
            if len(self.direcciones) != 1:
                raise ValueError("Se requiere un DS18B20 identificado para el panel")
            rom = self.direcciones[0]
        elif rom not in self.direcciones:
            raise ValueError("DS18B20 del panel ausente")
        self.id = rom

    def read_temperature(self):
        try:
            self.sensor.convert_temp()
            sleep_ms(750)
            return self.sensor.read_temp(self.id)
        except (OSError, ValueError, onewire.OneWireError):
            return None
