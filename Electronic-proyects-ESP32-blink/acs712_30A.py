"""
This ESP32 MicroPython code was based on newbiely.com
The original ESP32 MicroPython code is made available for public use without any restriction
"""

from machine import ADC, Pin
import time
import math

class ACS712:
    def __init__(self, sensor_pin, sensitivity, divider_ratio, samples):
        self.sensor_pin = sensor_pin           # ESP32 GPIO36 (ADC1) connected to the middle of the 10k/20k divider on the ACS712 OUT pin
        self.sensitivity = sensitivity         # ACS712 30A version: 66 mV (0.066 V) per amp
        self.divider_ratio = divider_ratio     # The 10k/20k divider makes the voltage 2/3 smaller, so multiply by 
                                               # 1.5 (it can be changed) to undo it. The divider is used to keep the voltage below 3.3V, 
                                               # which is the maximum ADC input voltage for the ESP32. 
                                               # It will be placed between the ACS712 OUT pin and the ESP32 ADC pin. 
                                               # The 10k resistor goes to GND, and the 20k resistor goes to VCC (3.3V).
        self.samples = samples                 # Number of readings averaged for each printed value
        self.zero_volts = self.average_volts(1000) # Establish the zero point by averaging 1000 readings with no current flowing through the ACS712
        self.adc = ADC(Pin(self.sensor_pin))
        self.adc.atten(ADC.ATTN_11DB)  # Allow the pin to read up to about 3.3V

    def read_sensor_volts(self):
        # read_uv() returns the calibrated pin voltage in microvolts and
        # Undo the divider to get the real voltage on the ACS712 OUT pin
        return self.adc.read_uv() / 1000000 * self.divider_ratio

    def average_volts(self, count):
        # Average the voltage readings over a specified number of samples
        total = 0
        for _ in range(count):
            total += self.read_sensor_volts()
        return total / count

    def read_current(self):
            sensor_volts = self.average_volts(self.samples)
            # Current = voltage change from the zero point / sensitivity
            current = (sensor_volts - self.zero_volts) / self.sensitivity
            return current

