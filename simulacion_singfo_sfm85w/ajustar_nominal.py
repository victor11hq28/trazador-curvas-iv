"""Ajustar el modelo nominal del SFM85W y comprobar sus puntos de etiqueta.

Ejecutar con Python y las dependencias del diagnostico: numpy y scipy.
Este calculo no genera el dataset de fallas ni entrena clasificadores.
Los parametros calculados dependen de las hipotesis Ns y n indicadas.
"""

import json
from pathlib import Path

import numpy as np
from scipy.optimize import brentq, least_squares, minimize_scalar


def ajustar(nominales, hipotesis, n):
    # Trabajar a 25 C y 1000 W/m2: no introducir coeficientes termicos ajenos.
    ns = hipotesis["Ns"]
    temperatura = hipotesis["temperatura_ajuste_nominal_C"] + 273.15
    k_sobre_q = 1.380649e-23 / 1.602176634e-19
    a = n * ns * k_sobre_q * temperatura
    voc = nominales["Voc_V"]
    isc = nominales["Isc_A"]
    vmp = nominales["Vmp_V"]
    imp = nominales["Imp_A"]

    def ecuacion(v, i, parametros):
        # F = 0 expresa la ley de corriente del modelo de un diodo.
        iph, io, rs, rsh = parametros
        u = v + i * rs
        return iph - io * np.expm1(u / a) - u / rsh - i

    def residuos(log_parametros):
        # Resolver en logaritmos obliga a mantener positivos los parametros.
        parametros = np.exp(log_parametros)
        iph, io, rs, rsh = parametros
        u_mpp = vmp + imp * rs
        d = io / a * np.exp(u_mpp / a) + 1 / rsh
        # La cuarta condicion impone pendiente nula de P(V) en el MPP.
        return np.array([
            ecuacion(0, isc, parametros),
            ecuacion(voc, 0, parametros),
            ecuacion(vmp, imp, parametros),
            imp - vmp * d / (1 + rs * d),
        ])

    inicial = [isc * 1.002, isc / np.expm1(voc / a), 0.2, 200]
    solucion = least_squares(
        residuos,
        np.log(inicial),
        bounds=(np.log([isc, 1e-18, 1e-6, 1]),
                np.log([isc * 1.5, 1e-3, 5, 1e8])),
        ftol=1e-13,
        xtol=1e-13,
        gtol=1e-13,
        max_nfev=10000,
    )
    parametros = np.exp(solucion.x)
    error = float(np.max(np.abs(residuos(solucion.x))))
    if not solucion.success or error > 1e-8:
        raise RuntimeError(f"El ajuste no converge para n={n}: {error}")

    def corriente(v):
        # Comprobar la curva con un solucionador distinto al del ajuste.
        return brentq(lambda i: ecuacion(v, i, parametros), -isc, isc * 1.5)

    isc_calculada = corriente(0)
    voc_calculada = brentq(
        lambda v: ecuacion(v, 0, parametros), 0, voc * 1.5
    )
    mpp = minimize_scalar(
        lambda v: -v * corriente(v),
        bounds=(0, voc_calculada),
        method="bounded",
        options={"xatol": 1e-10},
    )
    if not mpp.success:
        raise RuntimeError("No se pudo localizar el MPP independiente")
    vmp_calculada = float(mpp.x)
    imp_calculada = float(corriente(vmp_calculada))
    diferencias = {
        "Voc_V": voc_calculada - voc,
        "Isc_A": isc_calculada - isc,
        "Vmp_V": vmp_calculada - vmp,
        "Imp_A": imp_calculada - imp,
    }
    if max(abs(valor) for valor in diferencias.values()) > 1e-5:
        raise RuntimeError(f"No se reproducen los puntos nominales: {diferencias}")

    # Una curva monotona y concava permite verificar ademas la forma fisica
    # del modelo nominal. No demuestra equivalencia con un barrido real.
    voltajes = np.linspace(0, voc_calculada, 301)
    corrientes = np.array([corriente(v) for v in voltajes])
    if np.any(np.diff(corrientes) > 1e-10) or corrientes.min() < -1e-8:
        raise RuntimeError("La curva calculada no es fisicamente admisible")
    if np.any(np.diff(corrientes, n=2) > 1e-8):
        raise RuntimeError("La curva nominal pierde la concavidad esperada")

    return {
        "Ns_supuesto": ns,
        "n_fijado": n,
        "a_V": a,
        "Iph_A": float(parametros[0]),
        "I0_A": float(parametros[1]),
        "Rs_modulo_ohm": float(parametros[2]),
        "Rsh_modulo_ohm": float(parametros[3]),
        "residuo_maximo_A": error,
        "comprobacion_independiente": {
            "Voc_V": voc_calculada,
            "Isc_A": isc_calculada,
            "Vmp_V": vmp_calculada,
            "Imp_A": imp_calculada,
            "Pmp_W": vmp_calculada * imp_calculada,
            "diferencias_respecto_etiqueta": diferencias,
            "monotonia_y_concavidad": "correctas en 301 puntos",
        },
    }


def ejecutar():
    raiz = Path(__file__).resolve().parent
    configuracion = json.loads(
        (raiz / "panel_y_protocolo.json").read_text(encoding="utf-8-sig")
    )
    hipotesis = configuracion["hipotesis_modelo_preliminar"]
    nominales = configuracion["nominales"]
    ajustes = [
        ajustar(nominales, hipotesis, n)
        for n in hipotesis["n_diodo_sensibilidad"]
    ]
    resultado = {
        "panel": configuracion["panel"],
        "datos_nominales": nominales,
        "metodo": "Un diodo; n fijado; Isc, Voc, MPP y dP/dV=0",
        "condiciones": {
            "temperatura_C": hipotesis["temperatura_ajuste_nominal_C"],
            "irradiancia_Wm2": hipotesis["irradiancia_ajuste_nominal_Wm2"],
        },
        "ajuste_base": ajustes[0],
        "sensibilidad_al_n_supuesto": ajustes,
        "advertencia_identificacion": (
            "Distintos valores de n reproducen la misma etiqueta. Los valores "
            "Rs, Rsh, Iph e I0 son parametros estimados del modelo, no "
            "mediciones del panel. Este ajuste no identifica bypass ni "
            "coeficientes termicos y no valida el sombreado parcial."
        ),
        "curvas_dataset_generadas": 0,
        "clasificadores_entrenados": 0,
    }
    archivo = raiz / "ajuste_nominal.json"
    archivo.write_text(
        json.dumps(resultado, indent=2, ensure_ascii=False, allow_nan=False)
        + "\n",
        encoding="utf-8",
    )
    base = ajustes[0]
    print(f"Ajuste guardado: {archivo.name}")
    print(f"Ns supuesto={base['Ns_supuesto']}; n fijado={base['n_fijado']}")
    print(f"Rs={base['Rs_modulo_ohm']:.6f} ohm")
    print(f"Rsh={base['Rsh_modulo_ohm']:.6f} ohm")
    print(f"Error maximo en ecuaciones={base['residuo_maximo_A']:.3g} A")
    print("Los tres ajustes reproducen los cuatro puntos de etiqueta.")


# Llamada directa: este archivo esta destinado a ejecutarse como programa.
ejecutar()
