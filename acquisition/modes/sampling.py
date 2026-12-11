"""Devuelve una copia de las muestras de un canal."""

import numpy as np


def process_sampling(samples, channel, config, state):
    """Copia un canal como vector float32."""

    data = np.asarray(samples, dtype=np.float32)

    if data.ndim != 1:
        raise ValueError(
            "Sampling requiere un vector de muestras 1D"
        )

    return data.copy()
