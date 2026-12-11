"""Buffer circular de pares CH1/CH2; nunca separa instantes de muestreo."""
import numpy as np


class StereoBuffer:
    MIN_HISTORY_SECONDS = 1.0
    EXTRA_HISTORY_SECONDS = 1.0

    @classmethod
    def capacity_for_rate(cls, sample_rate, time_per_division=0.001, divisions=12):
        from math import ceil, isfinite
        rate = float(sample_rate)
        if not isfinite(rate) or rate <= 0:
            raise ValueError("Frecuencia de muestreo inválida")
        time_per_division = float(time_per_division)
        if not isfinite(time_per_division) or time_per_division <= 0:
            raise ValueError("Base de tiempo inválida")
        history = max(cls.MIN_HISTORY_SECONDS,
                      time_per_division * divisions + cls.EXTRA_HISTORY_SECONDS)
        return max(1, ceil(rate * history))

    def resize(self, new_size):
        """Conserva el historial reciente y el contador absoluto; usar bajo lock externo."""
        new_size = int(new_size)
        if new_size <= 0:
            raise ValueError("Capacidad inválida")
        if new_size == self.size:
            return
        history = self.get_data(min(self.valid_samples, new_size))
        replacement = np.zeros((new_size, 2), dtype=np.float32)
        n = len(history)
        replacement[:n] = history
        self.buffer = replacement
        self.size = new_size
        self.valid_samples = n
        self.write_index = n % new_size

    def __init__(self, size):
        self.size = int(size)
        if self.size < 1:
            raise ValueError('El tamaño debe ser positivo')
        self.buffer = np.zeros((self.size, 2), dtype=np.float32)
        self.total_samples = 0
        self.clear()

    def clear(self):
        # El contador absoluto no retrocede al vaciar el historial.
        self.write_index = 0
        self.valid_samples = 0

    def add_samples(self, samples):
        x = np.asarray(samples, dtype=np.float32)
        if x.ndim != 2 or x.shape[1] != 2:
            raise ValueError('Se requieren muestras estéreo (N, 2)')
        if not len(x):
            return
        self.total_samples += len(x)
        if len(x) >= self.size:
            self.buffer[:] = x[-self.size:]
            self.write_index = 0
            self.valid_samples = self.size
            return
        count = len(x)
        first = min(count, self.size - self.write_index)
        self.buffer[self.write_index:self.write_index + first] = x[:first]
        if first < count:
            self.buffer[:count-first] = x[first:]
        self.write_index = (self.write_index + count) % self.size
        self.valid_samples = min(self.size, self.valid_samples + count)

    def get_data(self, count=None):
        n = self.valid_samples if count is None else min(self.valid_samples, max(0, int(count)))
        start = (self.write_index - n) % self.size
        if start + n <= self.size:
            return self.buffer[start:start+n].copy()
        return np.concatenate((self.buffer[start:], self.buffer[:(start+n) % self.size]))
