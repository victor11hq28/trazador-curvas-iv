"""Captura por Enter de la frecuencia del sensor V/F en pasos manuales de 1 V."""
import os

import prueba_vf as vf

CABECERA = "vin_objetivo_V,f_Hz,f_min_Hz,f_max_Hz,pulsos,tiempo_ms,contador\n"


def capturar_serie(etapa):
    archivos = set(os.listdir())
    numero = 1
    nombre = "vf_%s_%02d.csv" % (etapa, numero)
    while nombre in archivos:
        numero += 1
        nombre = "vf_%s_%02d.csv" % (etapa, numero)

    print("Serie %s. Ajusta la fuente a mano y anota el Vin real medido entre P3.1 y P3.2."
          % etapa.replace("_", " "))
    print("Las frecuencias se guardarán en %s." % nombre)
    vin_objetivo = 0

    with open(nombre, "w") as archivo:
        archivo.write(CABECERA)
        while True:
            orden = input("Ajusta a %d V. Enter para medir o F para terminar: "
                          % vin_objetivo).strip().lower()
            if orden == "f":
                break
            if orden:
                continue

            print("Contando pulsos...")
            medida = vf.medir_frecuencia()
            promediada = medida["f_Hz"]
            pulsos = medida["pulsos"]
            archivo.write("%d,%.9g,%.9g,%.9g,%d,%d,%s\n" % (
                vin_objetivo, promediada, medida["f_min_Hz"], medida["f_max_Hz"],
                pulsos, medida["tiempo_ms"], medida["contador"]))
            archivo.flush()
            print("Objetivo %d V | Frecuencia %.4f Hz | %d pulsos" % (vin_objetivo, promediada, pulsos))
            if not pulsos:
                print("Sin pulsos en la ventana.")
            vin_objetivo += 1

    print("Serie guardada en %s." % nombre)


def ejecutar():
    print("Sensor V/F en GPIO%d. Saltos manuales de 1 V desde 0 V." % vf.PIN_FRECUENCIA)
    while True:
        orden = input("Selecciona S sin offset, C con offset o F para salir: ").strip().lower()
        if orden == "f":
            return
        if orden == "s":
            capturar_serie("sin_offset")
        elif orden == "c":
            capturar_serie("con_offset")


if __name__ == "__main__":
    try:
        ejecutar()
    except KeyboardInterrupt:
        print("\nPrueba detenida.")
    except (OSError, ValueError) as error:
        print("\nPrueba detenida.", error)

