import machine
import time
import math
import acs712_30A as acs712
import mcp4725 as mcp4725
import DS18B20_T as ds18b20
# Initialize the ACS712 sensor
sensor = acs712.ACS712(sensor_pin=36, sensitivity=0.066, divider_ratio=1.5, samples=100)