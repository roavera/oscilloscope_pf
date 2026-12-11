"""Guarda el historial de un canal en un búfer circular."""

import numpy as np


class AcquisitionBuffer:
    """
    Buffer circular de adquisición para un único canal.

    Parámetros
    ----------
    size : int
        Capacidad máxima del buffer, expresada en muestras.

    Atributos
    ---------
    size : int
        Capacidad total.

    buffer : np.ndarray
        Memoria circular de muestras float32.

    valid_samples : int
        Cantidad de muestras válidas almacenadas.

    write_index : int
        Posición donde se escribirá la siguiente muestra.
    """

    DEFAULT_SIZE = 1_048_576

    def __init__(self, size=DEFAULT_SIZE):

        self.size = int(size)

        if self.size <= 0:
            raise ValueError(
                "El tamaño del buffer debe ser positivo."
            )

        self.buffer = np.zeros(
            self.size,
            dtype=np.float32
        )

        self.valid_samples = 0

        self.write_index = 0

    def clear(self):
        """
        Reinicia el buffer circular.

        Elimina el historial válido y reinicia
        el índice de escritura.
        """

        self.buffer.fill(0)

        self.valid_samples = 0

        self.write_index = 0

    def add_samples(self, samples):
        """
        Agrega muestras al buffer circular.

        Parámetros
        ----------
        samples : array-like
            Vector de muestras mono con forma (N,).

        Funcionamiento
        --------------
        - Si hay espacio hasta el final, escribe directamente.
        - Si llega al final, continúa desde el comienzo.
        - Si el bloque supera la capacidad, conserva
          únicamente las últimas muestras.

        No admite arrays estéreo (N, 2).
        """

        samples = np.asarray(
            samples,
            dtype=np.float32
        )


        if samples.ndim != 1:
            raise ValueError(
                "AcquisitionBuffer solo admite muestras "
                "mono con forma (N,). "
                f"Forma recibida: {samples.shape}"
            )

        n = samples.size


        if n == 0:
            return

        # Bloque igual o mayor a la capacidad

        if n >= self.size:

            # Conservar únicamente las últimas muestras
            self.buffer[:] = samples[-self.size:]

            self.valid_samples = self.size

            # El historial quedó ordenado desde índice 0
            self.write_index = 0

            return

        # Escritura circular

        # Muestras que caben antes del final
        first = min(
            n,
            self.size - self.write_index
        )

        self.buffer[
            self.write_index:self.write_index + first
        ] = samples[:first]

        # Si el bloque cruza el final

        remaining = n - first

        if remaining > 0:

            self.buffer[:remaining] = samples[first:]


        self.write_index = (
            self.write_index + n
        ) % self.size


        self.valid_samples = min(
            self.size,
            self.valid_samples + n
        )

    def get_data(self, count=None):
        """
        Devuelve las muestras en orden cronológico.

        Parámetros
        ----------
        count : int o None
            None:
                Devuelve todo el historial válido.

            N:
                Devuelve las últimas N muestras disponibles.

        Retorna
        -------
        np.ndarray
            Vector float32 independiente del buffer interno.

        El orden es:
            muestra más antigua -> muestra más reciente.
        """

        n = self.valid_samples

        # Limitar cantidad solicitada

        if count is not None:

            n = min(
                n,
                max(0, int(count))
            )


        if n == 0:

            return np.empty(
                0,
                dtype=np.float32
            )

        # Determinar inicio del historial solicitado

        start = (
            self.write_index - n
        ) % self.size

        end = start + n

        # Lectura sin cruzar el final

        if end <= self.size:

            return self.buffer[
                start:end
            ].copy()

        # Lectura cruzando el final

        first = self.buffer[start:]

        second = self.buffer[
            :end - self.size
        ]

        return np.concatenate(
            (first, second)
        )

    def is_full(self):
        """
        Indica si el buffer alcanzó su capacidad.
        """

        return (
            self.valid_samples == self.size
        )
