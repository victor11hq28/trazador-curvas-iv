"""Singfo SFM85W • ESP32 clásico. Valores propuestos para verificar en banco."""
PINES = dict(power=33, short=27, load1=25, load2=26, verde=18, rojo=19,
             sda=21, scl=22, temperatura=4, corriente=36, celda=35, bateria=34)
ACTIVO = dict(power=1, short=1, load1=1, load2=1, verde=1, rojo=1)

# Solo habilitar con mandos, disipación, tiempos, polaridades y panel aislado verificados.
HABILITAR_CARGA = False
INA226_PANEL = 0x41
INA219_BATERIA = 0x40     # None si no está instalado
DIVISOR_BATERIA = None    # alternativa ADC34, Vpack / Vadc, sin INA219
BATERIA_V = (7.0, 7.2, 8.4)  # corte de barrido, aviso, referencia alta 2S

# ACS712-30A. Medir el divisor y el cero sin corriente antes de habilitar.
DIVISOR_ACS = None        # Vsalida ACS / Vadc, p. ej. 2.0 si se verifica 1:2
CERO_ACS_V = None         # del lado del sensor antes del divisor
SENSIBILIDAD = 0.066      # V/A, ajustar contra patrón
SIGNO_ACS = 1
MUESTRAS_ADC = 12

# DS18B20 del panel. Con dos sensores especificar ambas ROM como bytes.
ROM_PANEL = None
ROM_CELDA = None
# Celda + FZ0430, G = pendiente * Vadc + intercepto. Unidades W/m², V.
CAL_FZ = None             # (pendiente, intercepto), requiere caracterización
# Alternativa con un INA219 exclusivo de la celda, modelo de un diodo.
INA219_CELDA = None       # dirección distinta a panel y batería
SHUNT_CELDA = None        # ohm
MAX_CELDA_A = None
PARAMETROS_CELDA = None   # I0, n, Rs, Rsh, Iph_ref, alpha_I

# Hipótesis del informe. Vext medido a plena escala, después del filtro y divisor.
PWM_HZ = 5000
PAPER_ESTRICTO = False    # True permite intentos descartados y exige el espaciado del artículo
VEXT_MAX = (3.0, 3.0)
RESISTENCIAS = (1.2, 12.0)
POTENCIA_R = (25.0, 25.0)
# Límites de software propuestos. No sustituyen la protección física ni el análisis SOA.
RELE_MS = 40
PASO_MS = 8
ISC_MS = 2
MAX_PULSO_MS = 12
MAX_TOTAL_MS = 900
REPOSO_MS = 30000
MAX_V = 26.0
MAX_A = 6.0
MAX_RESIDUAL_V = 0.4
TOL_CERO_A = 0.12
