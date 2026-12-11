# CONTROL_HORIZONTAL_COMPLETO_V1
"""Selección de capturas, modos de adquisición y archivo de muestras originales."""

from time import monotonic
from dataclasses import replace
import numpy as np
from acquisition.modes.envelope import EnvelopeResult
from acquisition.modes.peak_detect import PeakDetectResult
from acquisition.modes.high_resolution import effective_high_resolution_factor
from exporting.capture_export import raw_capture
from processing.filters import FilterConfig, apply_filter, design_filter
from processing.stream_filter import ContinuousFilter
from acquisition.stereo_buffer import StereoBuffer


class ProcessingMixin:
    """Colabora sobre el estado único inicializado por OscilloscopeWidget."""

    def _reset_processing(self, *, use_buffered=False):
        """Reinicia acumulación e IDs sin borrar la captura visible."""
        self.capture_archive.reset()
        self.acquisition_processor.reset()
        self.math_processor.configure_acquisition(self.acquisition_processor.get_config())
        self.math_processor.reset()
        self._pending_math_result = None
        with self._buffer_lock:
            minimum = self.buffer.total_samples
            if use_buffered:
                minimum -= self.buffer.valid_samples
        self.capture_sequence.reset(minimum_trigger=minimum)
        if hasattr(self.trigger, "reset_stream"):
            self.trigger.reset_stream()
        self.trigger_holdoff.reset()
        self._last_sampling_trigger_id = minimum - 1
        self._last_snapshot_end = minimum
        self._pending_captures = None
        self._last_trigger_time = monotonic()
        self._auto_free_running = False
        if self.acquisition_processor.get_mode() == "roll":
            self._reset_roll_history()
        elif self.acquisition_processor.get_mode() == "fastact":
            self._reset_fastact()

    def reset_accumulation(self, _checked=False):
        """Reinicia los historiales, manteniendo modo, N, conexión y RUN/STOP."""
        if self._closed:
            return
        with self._buffer_lock:
            self._new_data = False
            # El reinicio siguiente ya atiende cualquier corte recibido.
            self._pending_discontinuity = False
        self._reset_processing()
        self.trigger_found = False
        self.update_controls_state()

    def set_filter_configuration(self, enabled, kind, channel, cutoff_low, cutoff_high,
                                 family="iir", numtaps=129):
        """Actualiza el filtro; se aplica a partir de la próxima captura."""
        candidate = FilterConfig(
            enabled=bool(enabled), kind=str(kind), channel=str(channel),
            cutoff_low=float(cutoff_low), cutoff_high=float(cutoff_high),
            family=family, numtaps=numtaps,
        )
        if candidate.enabled:
            try:
                design_filter(self.sample_rate, candidate)
            except (ValueError, TypeError) as exc:
                self.controls.filter_controls.status_label.setText(f"Error: {exc}")
                return
        self.filter_config = candidate
        self._reset_continuous_filter()
        if candidate.enabled:
            detail = "IIR Butterworth"
            if family == "fir":
                delay = (numtaps - 1) // 2
                detail = f"FIR · retardo {delay} muestras"
            self.controls.filter_controls.status_label.setText(
                f"Activo: {detail} · {candidate.channel.upper()}"
            )
        else:
            self.controls.filter_controls.status_label.setText("Filtro desactivado")
        self._reset_processing(use_buffered=True)
        self.update_controls_state()

    def _clear_trigger_history(self, *, preserve_display=False):
        """Reinicia el procesamiento; puede conservar la última captura visible."""
        self.trigger_found = False
        self.trigger.fractional_offset = 0.0
        if not preserve_display:
            self._clear_measurements()
            self.last_acquisition = None
            self.last_envelope = None
            self._last_display_buffer = None
            self._last_raw_display_buffer = None
            self._last_trigger_index = None
            self._last_fractional_offset = 0.0
            self.plot.clear_signal()
            self.last_math = None
            self.capture_archive.clear()
        self._reset_processing(use_buffered=True)

    def set_acquisition_mode(self, mode):
        if mode not in ("sampling", "peak_detect", "average", "envelope", "high_resolution", "roll", "fastact"):
            raise ValueError(f"Modo no disponible: {mode}")
        previous = self.acquisition_processor.get_mode()
        if mode != previous:
            self._clear_measurements()
            self._clear_frozen_horizontal()
            if mode == "roll":
                self._pre_roll_time_per_division = self.time_per_division
            self.acquisition_processor.set_mode(mode)
            self._reset_processing()
            self.trigger_found = False
            if previous == "roll":
                self._roll_history = None
                self.last_acquisition = None
                self.last_envelope = None
                self.last_math = None
                self.plot.clear_signal()
                self.capture_archive.clear()
        if previous == "fastact" and mode != "fastact":
            self._fastact_density = None
            self.plot.clear_fastact()
            self.last_acquisition = None
            self.last_math = None
            self.plot.clear_signal()
        self.plot.set_roll_mode(mode == "roll")
        self.plot.set_fastact_mode(mode == "fastact")
        if mode == "roll" and previous != "roll" and self.time_per_division < 0.1:
            self.set_time_per_division(0.5)  # 6 segundos por pantalla
        elif previous == "roll" and mode != "roll":
            previous_time = getattr(self, "_pre_roll_time_per_division", 0.001)
            self.set_time_per_division(previous_time)  # El controlador aplica el límite del modo.
        elif mode not in ("sampling", "roll") and self.time_per_division > 0.05:
            self.set_time_per_division(0.05)
        # Sincronizar profundidad incluso si la escala no cambió (p. ej. al entrar a Roll).
        if mode != previous:
            self.set_time_per_division(self.time_per_division)
        self.controls.set_acquisition_mode(mode)
        self.update_controls_state()

    def set_high_resolution_factor(self, factor):
        if factor != self.acquisition_processor.get_high_resolution_factor():
            self.acquisition_processor.set_high_resolution_factor(factor)
            self._reset_processing()
            self.trigger_found = False
            if self.acquisition_processor.get_mode() == "high_resolution":
                self._redraw_last_acquisition()
        if factor != 1:
            self.controls.acquisition_controls.set_high_resolution_factor(factor)
        self.update_controls_state()

    def set_peak_bucket_size(self, count):
        self.acquisition_processor.configure(peak_bucket_size=count)
        self._reset_processing()
        self.trigger_found = False
        self.controls.acquisition_controls.set_peak_bucket_size(count)
        self.update_controls_state()

    def set_average_count(self, count):
        if count != self.acquisition_processor.get_average_count():
            self.acquisition_processor.set_average_count(count)
            self._reset_processing()
            self.trigger_found = False
        self.controls.acquisition_controls.set_average_count(count)
        self.update_controls_state()

    def set_envelope_count(self, count):
        if count != self.acquisition_processor.get_envelope_count():
            self.acquisition_processor.set_envelope_count(count)
            self._reset_processing()
            self.trigger_found = False
        self.controls.acquisition_controls.set_envelope_count(count)
        self.update_controls_state()

    def _reset_continuous_filter(self):
        """Descarta estados y buffer procesado; RAW y su contador se conservan."""
        self._continuous_filter = ContinuousFilter()
        self._filtered_buffer = None
        self._filtered_signature = None
        # El histórico filtrado anterior ya no representa al flujo nuevo.
        self._last_filtered_display_buffer = None

    def _continuous_filter_view(self, calibrated, first_sample, total):
        """Obtiene un tramo filtrado alineado a los indices absolutos RAW.

        Filtra solo el sufijo nuevo; la porcion solapada se lee del buffer
        filtrado. Un salto/discontinuidad reinicia el estado del filtro.
        """
        signature = (float(self.sample_rate), self.acquisition.source, self.filter_config)
        if (getattr(self, '_filtered_signature', None) != signature or
                getattr(self, '_filtered_buffer', None) is None):
            self._reset_continuous_filter()
            self._filtered_signature = signature
            self._filtered_buffer = StereoBuffer(self.buffer.size)
            self._filtered_buffer.total_samples = int(first_sample)
        cache = self._filtered_buffer
        earliest = cache.total_samples - cache.valid_samples
        if first_sample < earliest or first_sample > cache.total_samples or total < cache.total_samples:
            self._reset_continuous_filter()
            self._filtered_signature = signature
            self._filtered_buffer = StereoBuffer(self.buffer.size)
            self._filtered_buffer.total_samples = int(first_sample)
            cache = self._filtered_buffer
        start = cache.total_samples
        if total > start:
            new_data = calibrated[start - first_sample:]
            filtered = self._continuous_filter.process(new_data, self.sample_rate, self.filter_config)
            cache.add_samples(filtered)
        view = cache.get_data(len(calibrated))
        if len(view) != len(calibrated):
            raise RuntimeError('Desalineacion entre buffer RAW y buffer filtrado')
        return view

    def _filtered_capture_iterator(self, captures, filtered_view, first_sample):
        """Capturas disparadas sobre RAW, pero con muestras filtradas alineadas."""
        for capture in captures:
            before = int(capture.trigger_sample)
            fraction = float(capture.raw_trigger_sample - before)
            start = int(capture.trigger_id - before - first_sample)
            count = len(capture.samples)
            segment = filtered_view[start:start + count + 1]
            if start < 0 or len(segment) != count + 1:
                raise RuntimeError('Captura filtrada fuera del tramo procesado')
            aligned = ((1.0 - fraction) * segment[:-1] +
                       fraction * segment[1:]).astype(np.float32)
            yield replace(capture, samples=aligned)

    def process_data(self):
        # Incluso una señal timeout ya encolada debe respetar STOP.
        if self._closed or not self.running:
            return

        # Una discontinuidad invalida también las capturas pendientes.
        with self._buffer_lock:
            discontinuity = self._pending_discontinuity
            self._pending_discontinuity = False
        if discontinuity:
            self._reset_continuous_filter()
            self._clear_trigger_history(preserve_display=True)
            self.update_controls_state()

        # Distribuir un lote grande en varios ticks, sin repetir capturas.
        if self._pending_captures is not None:
            if self.acquisition_processor.get_mode() == "fastact":
                self._process_fastact_captures(None, None)
            else:
                self._process_triggered_captures(None, None)
            return

        with self._buffer_lock:
            if not self._new_data:
                return
            total = self.buffer.total_samples
            # Conservar el solapamiento necesario para pre/post-trigger y
            # cruces entre bloques, sin copiar un segundo entero en cada tick.
            mode = self.acquisition_processor.get_mode()
            new_count = max(0, total - self._last_snapshot_end)
            count = new_count if mode == "roll" else new_count + self.display_samples + 2
            raw_data = self.buffer.get_data(count)
            roll_lost = mode == "roll" and len(raw_data) < new_count
            first_sample = total - len(raw_data)
            self._last_snapshot_end = total
            self._new_data = False

        # Una sola conversión RAW -> V antes de trigger, modos y MATH.
        # El búfer retiene siempre los float32 PCM24 originales.
        data = self.voltage_calibration.apply(raw_data, self.acquisition.source)
        filtered_data = self._continuous_filter_view(data, first_sample, total)

        if mode == "roll":
            if roll_lost:
                self._reset_roll_history()  # Evita unir bloques con saltos.
            if len(data):
                self._process_roll_data(filtered_data)
            return

        if len(data) < self.display_samples:
            return

        # Logic no debe producir disparos si CH2 esta desactivado.
        if (getattr(self.trigger, "uses_both_channels", False)
                and not all(self.acquisition.active_channels)):
            self.trigger_found = False
            self.update_controls_state()
            return

        if mode == "fastact":
            self._process_fastact_captures(
                data, first_sample, raw_data=raw_data, filtered_data=filtered_data)
            return

        if self.acquisition_processor.get_mode() in ("average", "envelope"):
            self._process_triggered_captures(
                data, first_sample, raw_data=raw_data, filtered_data=filtered_data)
            return

        # Detector compartido por Sampling, Peak Detect y High Resolution.
        # Average/Envelope usan el mismo trigger a través de CaptureSequence.
        # La captura y sus datos originales NO se filtran aquí.
        # Seleccionar el ultimo cruce que ya haya salido del Holdoff.
        # Se compara sobre indices ABSOLUTOS de muestra, no tiempo de GUI.
        first_allowed = self.trigger_holdoff.earliest_sample(self.sample_rate)
        minimum_absolute = float(self._last_sampling_trigger_id + 1)
        if first_allowed is not None:
            minimum_absolute = max(minimum_absolute, first_allowed)
        # Logic requiere ambas entradas, y Timeout el comienzo de
        # esta ventana expresado en indices absolutos.
        if hasattr(self.trigger, "set_window_start"):
            self.trigger.set_window_start(first_sample)
        trigger_input = (data if getattr(self.trigger, "uses_both_channels", False)
                         else data[:, self.trigger_channel - 1])
        trigger_index = self.trigger.find(
            trigger_input,
            self.display_samples,
            minimum_index=minimum_absolute - first_sample,
        )

        acquisition = None
        raw_acquisition = None
        if trigger_index is not None:
            trigger_id = first_sample + trigger_index
            if trigger_id <= self._last_sampling_trigger_id:
                trigger_index = None

        if trigger_index is not None:
            acquisition = self.trigger.capture(
                data,
                trigger_index,
                self.display_samples,
            )
            raw_acquisition = self.trigger.capture(
                raw_data, trigger_index, self.display_samples,
            )

        self.trigger_found = acquisition is not None

        if not self.trigger_found:
            # Durante el Holdoff no producir barridos libres en Auto.
            # Se usa el reloj de muestras, NO el reloj de la GUI.
            holdoff_end = self.trigger_holdoff.earliest_sample(self.sample_rate)
            if holdoff_end is not None and total < holdoff_end:
                self._auto_free_running = False
                self.update_controls_state()
                return
            # Normal y Single conservan la última traza
            # mientras esperan un disparo válido.
            if self.trigger_mode in ("Normal", "Single"):
                self.update_controls_state()
                return

            # Auto espera brevemente un disparo nuevo antes del barrido libre.
            # Una vez vencida la espera, cada bloque nuevo actualiza la pantalla.
            if monotonic() - self._last_trigger_time < self.auto_timeout:
                self._auto_free_running = False
                self.update_controls_state()
                return
            self._auto_free_running = True
            # Auto sin disparo.
            self._last_display_buffer = data
            self._last_filtered_display_buffer = filtered_data.copy()
            self._last_raw_display_buffer = raw_data
            self._last_trigger_index = None
            self._last_fractional_offset = 0.0

            acquisition = data[-self.display_samples:].copy()
            self._show_acquisition(
                acquisition, raw_acquisition=raw_data[-self.display_samples:].copy(),
                filtered_acquisition=filtered_data[-self.display_samples:].copy()
            )

        else:
            self.trigger_holdoff.accept(
                float(first_sample + trigger_index) + self.trigger.fractional_offset
            )
            self._last_trigger_time = monotonic()
            self._auto_free_running = False
            self._last_sampling_trigger_id = first_sample + trigger_index
            # Guarda el contexto del disparo para poder volver
            # a recortar esta adquisición sin buscar otro cruce.
            self._last_display_buffer = data
            self._last_filtered_display_buffer = filtered_data.copy()
            self._last_raw_display_buffer = raw_data
            self._last_trigger_index = trigger_index
            self._last_fractional_offset = (
                self.trigger.fractional_offset
            )

            samples_before = int(
                self.display_samples * self.trigger.position
            )

            trigger_sample = (
                samples_before + self._last_fractional_offset
            )

            self._show_acquisition(
                acquisition,
                trigger_sample=trigger_sample,
                raw_acquisition=raw_acquisition,
                filtered_acquisition=self.trigger.capture(
                    filtered_data, trigger_index, self.display_samples),
            )

            if self.trigger_mode == "Single":
                self.running = False
                self.display_timer.stop()
                self._freeze_horizontal_history()

        self.update_controls_state()

    def _process_triggered_captures(self, data, first_sample, raw_data=None, filtered_data=None):
        """Acumula un lote acotado por tick; Auto no mezcla barridos libres."""
        if self._pending_captures is None:
            captures = self.capture_sequence.captures(
                data, first_sample, self.display_samples, self.trigger, self.trigger_channel,
                raw_data=raw_data,
                holdoff=self.trigger_holdoff, sample_rate=self.sample_rate,
            )
            if filtered_data is not None:
                captures = self._filtered_capture_iterator(captures, filtered_data, first_sample)
            self._pending_captures = captures
        result = None
        reference = None
        self.trigger_found = False
        for _ in range(self.max_captures_per_tick):
            capture = next(self._pending_captures, None)
            if capture is None:
                self._pending_captures = None
                break
            result = self._process_acquisition(capture.samples, already_filtered=True)
            self._archive_raw(capture.raw_samples, capture.raw_trigger_sample)
            reference = capture.trigger_sample
            self.trigger_found = True
            count, target = self.acquisition_processor.get_progress()
            if self.trigger_mode == "Single" and count >= target:
                self.running = False
                self.display_timer.stop()
                self._pending_captures = None
                break
        if result is not None:
            self._render_processed(result, reference)
        self.update_controls_state()

    def _archive_raw(self, samples, trigger_sample):
        config = self.acquisition_processor.get_config()
        target = {"average": config.average_count, "envelope": config.envelope_count}.get(config.mode, 1)
        capture = raw_capture(samples, self.sample_rate, trigger_sample, self.acquisition.source, config)
        self.capture_archive.add(capture, target)

    def _process_acquisition(self, acquisition, *, already_filtered=False):
        self._last_high_resolution_factor = (
            effective_high_resolution_factor(
                len(acquisition), self.acquisition_processor.get_high_resolution_factor()
            )
            if self.acquisition_processor.get_mode() == "high_resolution" else 1
        )
        filtered = (acquisition if already_filtered else
                    apply_filter(acquisition, self.sample_rate, self.filter_config))
        results = [
            self.acquisition_processor.process(filtered[:, ch - 1], channel=ch)
            for ch in (1, 2)
        ]
        try:
            self.math_processor.configure_acquisition(self.acquisition_processor.get_config())
            self._pending_math_result = self.math_processor.process(filtered, self.sample_rate)
            self._math_error = None
        except ValueError as exc:
            self._pending_math_result = None
            self._math_error = str(exc)
        if self.acquisition_processor.get_mode() == "peak_detect":
            self._last_peak_capture = acquisition.copy()
            self._last_peak_config = self.acquisition_processor.get_config()
            return PeakDetectResult(
                np.column_stack([result.minimum for result in results]),
                np.column_stack([result.maximum for result in results]),
                results[0].sample_positions.copy(), results[0].original_count,
            )
        if self.acquisition_processor.get_mode() == "envelope":
            return EnvelopeResult(
                np.column_stack([result.minimum for result in results]),
                np.column_stack([result.maximum for result in results]),
            )
        return np.column_stack(results)

    def _show_acquisition(self, acquisition, trigger_sample=None, *, raw_acquisition=None, filtered_acquisition=None):
        """
        Procesa y representa una captura del osciloscopio.

        El trigger ya seleccionó la ventana temporal.
        El procesador aplica el modo de adquisición activo.
        """

        processed = self._process_acquisition(
            acquisition if filtered_acquisition is None else filtered_acquisition,
            already_filtered=filtered_acquisition is not None)
        self._archive_raw(
            acquisition if raw_acquisition is None else raw_acquisition,
            trigger_sample,
        )
        self._render_processed(processed, trigger_sample)
