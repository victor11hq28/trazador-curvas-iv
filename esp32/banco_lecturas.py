"""REPL sin activar salidas. Desconectar físicamente la carga y el panel."""
import config_trazador as c
from hardware import bus_i2c, INA226, ambiente, leer_bateria
from acs712_30A import canal_adc, media_adc


def leer():
    bus = bus_i2c(c)
    print("I2C", [hex(a) for a in bus.scan()])
    for nombre, funcion in (
        ("VBUS panel (V)", lambda: INA226(bus, c.INA226_PANEL).bus_voltage()),
        ("ADC ACS (V)", lambda: media_adc(canal_adc(c.PINES["corriente"]), 64)),
        ("ADC celda (V)", voltaje_celda),
        ("Pack V, %, aviso", lambda: leer_bateria(bus, c)),
        ("Panel C, G W/m2", lambda: ambiente(bus, c)),
    ):
        try:
            print(nombre, funcion())
        except Exception as error:
            print(nombre, error)


def voltaje_celda():
    from machine import ADC
    adc = canal_adc(c.PINES["celda"])
    adc.atten(ADC.ATTN_0DB)
    return media_adc(adc, 32, 100000, 940000)
