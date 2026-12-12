"""Servidor GATT MicroPython. El callback BLE nunca activa una carga."""
import gc
import struct
import time
from iv_curve import IVCurveTracer, N, bloqueo

VERSION = 4
NAN = float("nan")


def valor(x):
    return NAN if x is None else x


def paquete(numero, puntos, t, g):
    if len(puntos) != N:
        raise ValueError("Barrido incompleto")
    data = bytearray(struct.pack("<BIBff", VERSION, numero, N, valor(t), valor(g)))
    for v, i in puntos:
        data.extend(struct.pack("<ff", v, i))
    return data


class Servidor:
    def __init__(self, radio, bt, hw, c):
        self.radio, self.hw, self.c = radio, hw, c
        self.trazador = IVCurveTracer(hw, c)
        self.actual = self.ultimo = self.revision = 0
        self.conectado = self.reanunciar = self.ocupado = False
        self.pendiente = 0
        self.midiendo = False
        self.error = ""
        self.baja = False
        self.voltaje = self.t = self.g = None
        self.bloqueo = bloqueo(c)
        uuids = [bt.UUID("c603070%d-806c-4e25-a8e9-6cf70d958425" % n) for n in range(1, 7)]
        radio.active(True)
        servicio = (uuids[0], tuple((u, bt.FLAG_WRITE if j == 0 else bt.FLAG_READ)
                                    for j, u in enumerate(uuids[1:])))
        bateria = (bt.UUID(0x180f), ((bt.UUID(0x2a19), bt.FLAG_READ),))
        handles, (self.nivel,) = radio.gatts_register_services((servicio, bateria))
        self.orden, self.estado, self.datos, self.telemetria, self.mensaje = handles
        radio.gatts_set_buffer(self.datos, 14+8*N)
        radio.gatts_set_buffer(self.mensaje, 96)
        self.actualizar_bateria()
        self.publicar()
        self.anuncio = b"\x02\x01\x06\x11\x07" + bytes(uuids[0])
        radio.irq(self.evento)
        self.anunciar()

    def anunciar(self):
        nombre = b"Singfo IV"
        self.radio.gap_advertise(100000, self.anuncio,
                                 resp_data=bytes((len(nombre)+1, 9))+nombre)

    def publicar(self):
        flags = (int(self.ocupado) | (2 if self.ultimo else 0) | (4 if self.error else 0)
                 | (8 if self.bloqueo else 0) | (16 if self.baja else 0))
        aviso = self.error or self.bloqueo or "Listo"
        self.radio.gatts_write(self.mensaje, aviso.encode()[:96])
        self.radio.gatts_write(self.telemetria, struct.pack("<fff", valor(self.voltaje),
                                                           valor(self.t), valor(self.g)))
        self.radio.gatts_write(self.estado, struct.pack("<BBIII", VERSION, flags, self.actual,
                                                       self.ultimo, self.revision))

    def evento(self, evento, datos):
        if evento == 1:
            self.conectado = True
        elif evento == 2:
            self.conectado = False
            self.trazador.cancelado = True
            self.pendiente = 0
            self.reanunciar = True
        elif evento == 3 and datos[1] == self.orden and self.conectado and not self.ocupado:
            cmd = self.radio.gatts_read(self.orden)
            if not self.pendiente and cmd in (b"\x01", b"\x02"):
                self.pendiente = cmd[0]

    def actualizar_bateria(self):
        from hardware import leer_bateria
        try:
            self.voltaje, nivel, self.baja = leer_bateria(self.hw.bus, self.c)
        except Exception as error:
            print("Bateria:", error)
            self.voltaje, nivel, self.baja = None, 255, False
        self.radio.gatts_write(self.nivel, bytes((nivel,)))

    def atender(self):
        from hardware import ambiente
        if self.reanunciar:
            self.reanunciar = False
            self.anunciar()
        if not self.pendiente:
            return
        self.ocupado = True
        orden = self.pendiente
        self.pendiente = 0
        self.midiendo = orden == 1
        self.trazador.cancelado = not self.conectado
        self.error = ""
        if orden == 1:
            self.actual = self.actual % 0xffffffff + 1
        self.publicar()
        self.leds()
        try:
            self.hw.safe_off()
            if orden == 1 and self.bloqueo:
                raise ValueError(self.bloqueo)
            self.t, self.g = ambiente(self.hw.bus, self.c)
            self.actualizar_bateria()
            if orden == 1:
                gc.collect()
                puntos = self.trazador.medir(self.voltaje)
                if self.trazador.cancelado:
                    raise ValueError("Bluetooth desconectado")
                self.radio.gatts_write(self.datos, paquete(self.actual, puntos, self.t, self.g))
                self.ultimo = self.actual
        except Exception as error:
            self.error = str(error) or "Error de medicion"
            print("Medicion:", self.error)
        finally:
            self.hw.safe_off()
            self.revision = self.revision % 0xffffffff + 1
            self.ocupado = False
            self.midiendo = False
            self.publicar()
            self.leds()

    def leds(self):
        fase = (time.ticks_ms() // 400) % 2
        if self.midiendo:
            self.hw.luces(True, True)
        elif self.error:
            self.hw.luces(False, True)
        else:
            self.hw.luces(self.conectado or fase, fase if self.baja or self.voltaje is None else False)


def ejecutar():
    import bluetooth
    import config_trazador as c
    from hardware import SolarHardware
    hw = SolarHardware(c)
    try:
        servidor = Servidor(bluetooth.BLE(), bluetooth, hw, c)
        siguiente = time.ticks_add(time.ticks_ms(), 10000)
        while True:
            servidor.atender()
            if time.ticks_diff(time.ticks_ms(), siguiente) >= 0:
                servidor.actualizar_bateria()
                servidor.publicar()
                siguiente = time.ticks_add(time.ticks_ms(), 10000)
            servidor.leds()
            time.sleep_ms(15)
    finally:
        hw.safe_off()
        hw.luces(False, True)
