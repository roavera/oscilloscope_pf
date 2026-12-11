"""Compara las mediciones temporales de tres señales de prueba."""

import numpy as np

from processing.measurements import measure_timing

fs = 97656.25
f = 1000

t = np.arange(1171) / fs
sen = np.sin(2 * np.pi * f * t)
cuad = np.where(sen >= 0, 1.0, -1.0)
tri = (2 / np.pi) * np.arcsin(sen)

senales = {
    "Senoidal": sen,
    "Cuadrada": cuad,
    "Triangular": tri,
}

for nombre, x in senales.items():
    m = measure_timing(x, fs)
    print(f"\n--- {nombre} ---")

    for campo in [
        "frequency",
        "period",
        "duty_cycle",
        "high_time",
        "low_time",
        "rise_time",
        "fall_time",
    ]:
        valor = getattr(m, campo)

        if valor is None:
            print(f"{campo}: No disponible")
        elif campo.endswith("time") or campo == "period":
            print(f"{campo}: {valor * 1e6:.4f} us")
        else:
            print(f"{campo}: {valor:.6f}")

    if m.reason:
        print(m.reason)
