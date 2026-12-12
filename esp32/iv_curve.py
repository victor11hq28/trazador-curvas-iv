"""Barrido adaptado de De Riso et al. (2024), algoritmo 1, para PWM filtrado."""
import time

N = 50


def bloqueo(c):
    if not c.HABILITAR_CARGA:
        return "Cargas bloqueadas en config_trazador.py"
    if not c.DIVISOR_ACS or not c.CERO_ACS_V:
        return "Falta calibrar el ACS712"
    if (c.INA219_BATERIA is None and c.DIVISOR_BATERIA is None):
        return "Falta canal de bateria"
    if (c.INA219_BATERIA == c.INA226_PANEL or c.INA219_CELDA == c.INA226_PANEL or
            (c.INA219_CELDA is not None and c.INA219_CELDA == c.INA219_BATERIA)):
        return "Conflicto de direcciones I2C"
    if not (0 < c.ISC_MS < c.MAX_PULSO_MS < c.MAX_TOTAL_MS and
            0 < c.PASO_MS and 0 < c.RELE_MS and c.REPOSO_MS > 0 and
            all(x in (0, 1) for x in c.ACTIVO.values())):
        return "Revisar tiempos y polaridades"
    for v, r, w in zip(c.VEXT_MAX, c.RESISTENCIAS, c.POTENCIA_R):
        if not (0 < v <= 5 and 0 < v*v <= r*w and 0 < w <= 25):
            return "Revisar potencia y Vext"
    return ""


def siguiente(anteriores, mando, isc, voc, c, paso_b):
    """Usa pendiente local y reparte el margen de mando entre puntos restantes."""
    a, b = mando
    r1 = c.RESISTENCIAS[0]
    ma, mb = c.VEXT_MAX
    di, dv = isc / (N/2), voc / (N/2)
    v, i = anteriores[-1]
    vertical = True
    if len(anteriores) >= 2:
        va, ia = anteriores[-2]
        # Comparación multiplicada para no dividir entre tensiones iguales.
        vertical = (i-ia)*voc >= max(0, va-v)*isc
    if c.PAPER_ESTRICTO:
        if vertical:
            a += di*r1
        else:
            b += dv
        if a > ma or b > mb:
            raise ValueError("Vext insuficiente para el paso del articulo")
        return a, b
    faltan = N - 1 - len(anteriores)
    # Los pasos nominales del DAC se subdividen para aprovechar los 48 mandos.
    # Si una rama se agota, usar el margen de la otra.
    pasos1 = (ma-a)/(di*r1)
    pasos2 = (mb-b)/dv
    if pasos1 + pasos2 <= 1e-6:
        raise ValueError("Sin margen PWM")
    fraccion = (pasos1 + pasos2) / faltan
    if (vertical and pasos1 > 1e-6) or pasos2 <= 1e-6:
        paso = min(di*r1, di*r1*fraccion, ma-a)
        # Afinar cerca de Isc para evitar un salto brutal en tensión.
        if i > 0.85*isc and b < mb and i < isc:
            paso = min(paso, max(0.1*di, 0.5*(isc-i))*r1)
        a = min(ma, a+paso)
    else:
        paso = min(dv, dv*fraccion, mb-b)
        if len(anteriores) >= 2 and va > v and paso_b > 0:
            paso = min(paso, max(0.02*dv, dv*paso_b/(va-v)))
        b = min(mb, b+paso)
    return a, b


class IVCurveTracer:
    def __init__(self, hw, c):
        self.hw, self.c = hw, c
        self.cancelado = False
        self.ultimo = None

    def vigilar(self):
        if self.cancelado:
            raise ValueError("Bluetooth desconectado")
        if time.ticks_diff(time.ticks_ms(), self.inicio) >= self.c.MAX_TOTAL_MS:
            raise ValueError("Tiempo de carga agotado")

    def pausa(self, ms):
        self.vigilar()
        time.sleep_ms(ms)
        self.vigilar()

    def medir_isc(self):
        inicio = time.ticks_us()
        try:
            self.hw.salida("short", True)
            self.pausa(self.c.ISC_MS)
            par = self.hw.par()
        finally:
            self.hw.salida("short", False)
        if time.ticks_diff(time.ticks_us(), inicio) > 1000*self.c.MAX_PULSO_MS:
            raise ValueError("Pulso Isc excesivo")
        if par[0] > self.c.MAX_RESIDUAL_V or par[1] <= self.c.TOL_CERO_A:
            raise ValueError("Revisar Isc y V residual")
        return par

    def medir(self, bateria_v):
        hw, c = self.hw, self.c
        motivo = bloqueo(c)
        if motivo:
            raise ValueError(motivo)
        if bateria_v is None or not c.BATERIA_V[0] < bateria_v <= c.BATERIA_V[2]+0.12:
            raise ValueError("Bateria baja o ausente")
        if self.ultimo is not None and time.ticks_diff(time.ticks_ms(), self.ultimo) < c.REPOSO_MS:
            raise ValueError("Enfriando, espere %d s" % (c.REPOSO_MS // 1000))
        hw.safe_off()
        energizado = False
        try:
            hw.preparar()
            # Verificar las entradas antes de cerrar el relé.
            if not 1 < hw.panel.bus_voltage() <= c.MAX_V or abs(hw.acs.read_current()) > c.TOL_CERO_A:
                raise ValueError("Revisar Voc y cero ACS")
            self.inicio = time.ticks_ms()
            self.vigilar()
            energizado = True
            hw.salida("power", True)
            self.pausa(c.RELE_MS)
            abierto = hw.par()
            voc = abierto[0]
            if voc <= 1 or abs(abierto[1]) > c.TOL_CERO_A:
                raise ValueError("No hay circuito abierto")
            self.vigilar()
            corto = self.medir_isc()
            self.pausa(c.PASO_MS)
            puntos = [abierto]
            mando = (0.0, 0.0)
            paso_b = 0.0
            intentos = 0
            while len(puntos) < N-1:
                self.vigilar()
                nuevo = siguiente(puntos, mando, corto[1], voc, c, paso_b)
                if nuevo == mando:
                    raise ValueError("Mando sin avance")
                paso_b = nuevo[1] - mando[1]
                mando = nuevo
                hw.ramas(*mando)
                self.pausa(c.PASO_MS)
                par = hw.par()
                self.vigilar()
                intentos += 1
                if intentos >= 8 and len(puntos) <= 8 and par[1] <= c.TOL_CERO_A and voc-par[0] < 0.02*voc:
                    raise ValueError("Sin respuesta de la carga PWM")
                if c.PAPER_ESTRICTO:
                    # Voc -> Isc: V decrece e I aumenta. Algoritmo 1, línea 22.
                    va, ia = puntos[-1]
                    if par[1]-ia < corto[1]/(N/2) and va-par[0] < voc/(N/2):
                        continue
                puntos.append(par)
            puntos.append(corto)
            return puntos
        finally:
            if energizado:
                self.ultimo = time.ticks_ms()
            hw.safe_off()

