from machine import Pin
import onewire
from ds18x20 import DS18X20
from time import sleep

import binascii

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
    def __init__(self, sensor_pin):
        self.sensor_pin = sensor_pin 
        self.ow = onewire.OneWire(Pin(self.sensor_pin)) #Prepara GPIO4 para usar con OneWire
        self.sensor = DS18X20(self.ow) #define un sensor en ese pin
        self.direcciones = self.sensor.scan()  #Lee el ID del sensor conectado
        self.id = self.direcciones[0]
        # self.idHex = binascii.hexlify(bytearray(self.id)) 
        # #Pasa el ID a formato de texto

    #Lee e devuelve inmediatamente la temperatura 
    def read_temperature(self):
    
        try:
            self.sensor.convert_temp()
            temperatura = self.sensor.read_temp(self.id)
        
        except:
            # En caso de error, devuelve un valor de temperatura inválido
            print ("Error en sensor!")
            return None
        
        else:
            return temperatura