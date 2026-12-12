"""Sensores, PWM y salidas del ESP32 clásico."""
import machine
from machine import Pin, I2C
import time

class INA219:
    REG_CONFIG=0x00
    REG_SHUNT=0x01
    REG_BUS=0x02
    REG_POWER=0x03
    REG_CURRENT=0x04
    REG_CAL=0x05

    def __init__(self, i2c, address=0x40, shunt_ohms=0.01,
                 max_current=3.2, conversion_wait_ms=2):
        if shunt_ohms <= 0 or max_current <= 0:
            raise ValueError("shunt_ohms y max_current deben ser positivos")
        self.i2c=i2c
        self.address=address
        self.wait_ms=int(conversion_wait_ms)
        self.current_lsb=float(max_current)/32767.0
        self.cal=int(0.04096/(self.current_lsb*float(shunt_ohms))) & ~1
        if not 1 <= self.cal <= 65535:
            raise ValueError("Calibracion INA219 fuera de rango")
        self.current_lsb=0.04096/(self.cal*float(shunt_ohms))
        self.power_lsb=20.0*self.current_lsb
        self._write(self.REG_CAL,self.cal)
        # 32 V, 320 mV, 12-bit, continuous shunt + bus.
        self._write(self.REG_CONFIG,0x399F)
        time.sleep_ms(self.wait_ms)

    def _write(self, reg, value):
        self.i2c.writeto(self.address,bytes((reg,(value>>8)&255,value&255)))

    def _u16(self, reg):
        self.i2c.writeto(self.address,bytes((reg,)))
        b=self.i2c.readfrom(self.address,2)
        return (b[0]<<8)|b[1]

    @staticmethod
    def _signed(x):
        return x-65536 if x&0x8000 else x

    def bus_voltage(self):
        return (self._u16(self.REG_BUS)>>3)*0.004

    def shunt_voltage(self):
        return self._signed(self._u16(self.REG_SHUNT))*0.00001

    def current(self):
        return self._signed(self._u16(self.REG_CURRENT))*self.current_lsb

    def power(self):
        return self._u16(self.REG_POWER)*self.power_lsb

    def read(self):
        time.sleep_ms(self.wait_ms)
        bus=self._u16(self.REG_BUS)
        if bus & 1:
            raise ValueError("Desbordamiento de medida INA219")
        return {"voltage":(bus>>3)*0.004,"current":self.current(),
                "shunt_voltage":self.shunt_voltage(),"power":self.power()}


class LM331FrequencyCounter:
    """Contador de pulsos del LM331 en un GPIO de entrada ESP32."""
    def __init__(self, pin, pull=None, pcnt_id=None):
        self.pin=Pin(pin,Pin.IN) if pull is None else Pin(pin,Pin.IN,pull)
        counter = getattr(machine, "Counter", None)
        self.pcnt = counter(pcnt_id, self.pin) if pcnt_id is not None and counter else None
        self.count=0
        if self.pcnt is None:
            self.pin.irq(trigger=Pin.IRQ_RISING,handler=self._edge)

    def _edge(self, pin): self.count+=1

    def measure(self, window_ms=1000):
        window_ms = int(window_ms)
        if window_ms <= 0: raise ValueError("window_ms debe ser positivo")
        if self.pcnt is not None:
            self.pcnt.value(0)
            start = time.ticks_ms()
            time.sleep_ms(window_ms)
            pulses = self.pcnt.value()
            elapsed = time.ticks_diff(time.ticks_ms(), start)
        else:
            pulses, elapsed = self._measure_irq(window_ms)
        return {"frequency_hz":pulses*1000.0/elapsed if elapsed else 0.0,
                "pulses":pulses,"window_ms":elapsed}

    def _measure_irq(self, window_ms):
        irq_state=machine.disable_irq()
        self.count=0
        start=time.ticks_ms()
        machine.enable_irq(irq_state)
        time.sleep_ms(window_ms)
        irq_state=machine.disable_irq()
        elapsed=time.ticks_diff(time.ticks_ms(),start)
        pulses=self.count
        machine.enable_irq(irq_state)
        return pulses, elapsed

    def deinit(self):
        if self.pcnt is None:
            self.pin.irq(handler=None)
        else:
            self.pcnt.deinit()



class INA226:
    """Solo VBUS. Verifica identidad y dispara una conversión nueva por punto."""
    def __init__(self, i2c, address):
        self.i2c, self.address = i2c, address
        if self._u16(0xfe) != 0x5449 or self._u16(0xff) >> 4 != 0x226:
            raise ValueError("ID INA226 incorrecto")

    def _u16(self, reg):
        b = self.i2c.readfrom_mem(self.address, reg, 2)
        return b[0] * 256 + b[1]

    def bus_voltage(self):
        # AVG=1, VBUSCT=1.1 ms, MODE=010. CVRF se limpia al iniciar.
        self.i2c.writeto_mem(self.address, 0, b"\x41\x22")
        inicio = time.ticks_us()
        while not self._u16(6) & 8:
            if time.ticks_diff(time.ticks_us(), inicio) >= 5000:
                raise OSError("Timeout INA226")
            time.sleep_us(100)
        dato = self._u16(2)
        if dato > 28800:
            raise ValueError("VBUS fuera de rango")
        return dato * 0.00125


def bus_i2c(c):
    sda, scl = Pin(c.PINES["sda"]), Pin(c.PINES["scl"])
    try:
        return I2C(0, sda=sda, scl=scl, freq=400000, timeout=5000)
    except TypeError:
        # Algunas compilaciones solo admiten el tiempo de espera del controlador.
        print("I2C con timeout predeterminado. Verificar tiempos en banco.")
        return I2C(0, sda=sda, scl=scl, freq=400000)


def leer_bateria(bus, c):
    """Tensión del pack 2S, porcentaje orientativo y aviso de batería baja."""
    if c.INA219_BATERIA is not None:
        addr = c.INA219_BATERIA
        if addr == c.INA226_PANEL or addr == c.INA219_CELDA:
            raise ValueError("Conflicto I2C")
        # El INA219 arranca en conversión continua. Vbus se mide en VIN-.
        config = bus.readfrom_mem(addr, 0, 2)
        if (config[0] & 0x40) or (config[1] & 7) not in (6, 7):
            raise ValueError("Verificar INA219 de bateria")
        buf = bus.readfrom_mem(addr, 2, 2)
        v = ((buf[0] << 8 | buf[1]) >> 3) * 0.004
    elif c.DIVISOR_BATERIA is not None and c.DIVISOR_BATERIA > 1:
        from acs712_30A import canal_adc, media_adc
        v = media_adc(canal_adc(c.PINES["bateria"]), 32) * c.DIVISOR_BATERIA
    else:
        raise ValueError("Sin canal de bateria")
    bajo, aviso, lleno = c.BATERIA_V
    if not (0 < bajo <= aviso < lleno and 4 < v <= lleno + 0.12):
        raise ValueError("Revisar bateria 2S")
    porcentaje = round(100 * (v - bajo) / (lleno - bajo))
    return v, max(0, min(100, porcentaje)), v < aviso


def ambiente(bus, c):
    """Temperatura del módulo y estimación independiente de irradiancia."""
    from solar import irradiance_from_point
    from acs712_30A import canal_adc, media_adc
    t = g = None
    try:
        from DS18B20_T import DS18B20
        t = DS18B20(c.PINES["temperatura"], c.ROM_PANEL).read_temperature()
        if t is None or not -55 <= t <= 125:
            t = None
    except Exception as error:
        print("Temperatura:", error)
    try:
        if c.CAL_FZ is not None:
            m, b = c.CAL_FZ
            adc = canal_adc(c.PINES["celda"])
            adc.atten(machine.ADC.ATTN_0DB)
            g = m * media_adc(adc, 32, 100000, 940000) + b
        elif c.INA219_CELDA is not None and c.PARAMETROS_CELDA:
            if c.INA219_CELDA in (c.INA226_PANEL, c.INA219_BATERIA):
                raise ValueError("Conflicto I2C")
            if not c.ROM_CELDA or c.ROM_CELDA == c.ROM_PANEL or not c.ROM_PANEL:
                raise ValueError("Identificar ambos DS18B20")
            tc = DS18B20(c.PINES["temperatura"], c.ROM_CELDA).read_temperature()
            d = INA219(bus, c.INA219_CELDA, c.SHUNT_CELDA, c.MAX_CELDA_A).read()
            if tc is None or not -55 <= tc <= 125 or "alpha_I" not in c.PARAMETROS_CELDA:
                raise ValueError("Datos de celda incompletos")
            g = irradiance_from_point(d["voltage"] + d["shunt_voltage"],
                                      d["current"], tc, c.PARAMETROS_CELDA)
        if g is not None and not 0 <= g <= 2000:
            g = None
    except Exception as error:
        print("Irradiancia:", error)
        g = None
    return t, g


class SolarHardware:
    def __init__(self, c):
        self.c = c
        self.pwm = []
        self.pin = {}
        if len(set(c.PINES.values())) != len(c.PINES):
            raise ValueError("GPIO duplicados")
        for k in ("power", "short", "load1", "load2", "verde", "rojo"):
            self.pin[k] = Pin(c.PINES[k], Pin.OUT, value=1-c.ACTIVO[k])
        self.bus = bus_i2c(c)
        self.panel = self.acs = None

    def salida(self, k, on):
        activo = self.c.ACTIVO[k]
        self.pin[k].value(activo if on else 1-activo)

    def luces(self, verde, rojo):
        self.salida("verde", verde)
        self.salida("rojo", rojo)

    def preparar(self):
        from acs712_30A import ACS712
        c = self.c
        self.panel = INA226(self.bus, c.INA226_PANEL)
        self.acs = ACS712(c.PINES["corriente"], c.SENSIBILIDAD, c.DIVISOR_ACS,
                          c.MUESTRAS_ADC, c.CERO_ACS_V, c.SIGNO_ACS)
        if not self.pwm:
            for k in ("load1", "load2"):
                self.pwm.append(machine.PWM(self.pin[k], freq=c.PWM_HZ,
                                            duty_u16=(1-c.ACTIVO[k])*65535))
        if len(self.pwm) != 2:
            raise ValueError("Reiniciar PWM")
        self.ramas(0, 0)

    def ramas(self, a, b):
        for j, valor in enumerate((a, b)):
            maximo = self.c.VEXT_MAX[j]
            if not 0 <= valor <= maximo or valor**2 > self.c.POTENCIA_R[j]*self.c.RESISTENCIAS[j]:
                raise ValueError("Limite de rama")
            duty = round(65535 * valor / maximo)
            self.pwm[j].duty_u16(duty if self.c.ACTIVO[("load1","load2")[j]] else 65535-duty)

    def par(self):
        v = self.panel.bus_voltage()
        i = self.acs.read_current()
        if not (0 <= v <= self.c.MAX_V and -self.c.TOL_CERO_A <= i <= self.c.MAX_A):
            raise ValueError("V o I fuera de rango")
        return v, i

    def safe_off(self):
        """Intentar los cuatro apagados aunque falle una salida."""
        fallo = False
        for k in ("short", "power"):
            try:
                self.salida(k, False)
            except Exception:
                fallo = True
        for j, canal in enumerate(self.pwm):
            try:
                canal.duty_u16((1-self.c.ACTIVO[("load1", "load2")[j]])*65535)
            except Exception:
                fallo = True
        if fallo:
            raise RuntimeError("Revisar apagado")
