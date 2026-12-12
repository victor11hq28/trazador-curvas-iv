# solar.py - single-diode model and irradiance estimation
import math
K_B=1.380649e-23
Q_E=1.602176634e-19

def thermal_voltage(temperature_c):
    tk=float(temperature_c)+273.15
    if not math.isfinite(tk) or tk<=0: raise ValueError("Temperatura no valida")
    return K_B*tk/Q_E

def photocurrent_from_point(voltage,current,temperature_c,params):
    """Reconstruye la fotocorriente de una celda con su tensión terminal."""
    i0=float(params["I0"]); n=float(params["n"])
    rs=float(params["Rs"]); rsh=float(params["Rsh"])
    if i0<0 or n<=0 or rs<0 or rsh<=0:
        raise ValueError("Parametros del diodo no validos")
    vint=float(voltage)+float(current)*rs
    arg=vint/(n*thermal_voltage(temperature_c))
    iph=float(current)+i0*(math.exp(arg)-1.0)+vint/rsh
    if not math.isfinite(iph):
        raise ValueError("Fotocorriente fuera de rango")
    return iph

def irradiance_from_point(voltage,current,temperature_c,params):
    """G en W/m²; Iph_ref en A y alpha_I en A/°C."""

    iph=photocurrent_from_point(voltage,current,temperature_c,params)
    iph_ref=float(params["Iph_ref"])
    gref=float(params.get("G_ref",1000.0))
    tref=float(params.get("T_ref",25.0))
    alpha=float(params.get("alpha_I",0.0))
    ref_temp=iph_ref+alpha*(float(temperature_c)-tref)
    if not all(math.isfinite(x) and x>0 for x in (iph_ref,ref_temp,gref)):
        raise ValueError("Referencia no valida")
    return gref*iph/ref_temp

def diode_current(voltage,irradiance,temperature_c,params,
                  iterations=40,tolerance=1e-8):
    """Resuelve la ecuación implícita de corriente por Newton."""
    gref=float(params.get("G_ref",1000.0))
    tref=float(params.get("T_ref",25.0))
    iph0=float(params["Iph_ref"])
    alpha=float(params.get("alpha_I",0.0))
    i0=float(params["I0"]); n=float(params["n"])
    rs=float(params["Rs"]); rsh=float(params["Rsh"])
    if gref<=0 or n<=0 or rsh<=0 or rs<0 or i0<0:
        raise ValueError("Parametros del modelo no validos")
    iph=(float(irradiance)/gref)*(iph0+alpha*(float(temperature_c)-tref))
    a=n*thermal_voltage(temperature_c)
    current=iph
    for _ in range(int(iterations)):
        x=(float(voltage)+current*rs)/a
        ex=math.exp(x)
        f=current-iph+i0*(ex-1.0)+(float(voltage)+current*rs)/rsh
        df=1.0+i0*ex*rs/a+rs/rsh
        new=current-f/df
        if abs(new-current)<tolerance: return new
        current=new
    raise ValueError("El modelo de un diodo no convergio")

def estimate_irradiance_from_isc(isc,temperature_c,params):
    """Aproximación histórica por Isc. El trazador usa irradiance_from_point."""
    iph_ref=float(params["Iph_ref"])
    gref=float(params.get("G_ref",1000.0))
    tref=float(params.get("T_ref",25.0))
    alpha=float(params.get("alpha_I",0.0))
    ref=iph_ref+alpha*(float(temperature_c)-tref)
    if ref<=0: raise ValueError("Corriente de referencia no valida")
    return gref*float(isc)/ref
