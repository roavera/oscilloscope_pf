"""Calibración vertical de entradas físicas de audio."""
# CALIBRACION_AUDIO_V2
import json
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QComboBox, QDoubleSpinBox, QLineEdit, QPushButton, QMessageBox)
from acquisition.audio_configuration import profile_key, device_info


def estimate(x, rate, frequency):
    x = np.asarray(x, dtype=float).reshape(-1)
    if not 0 < frequency < rate/2 or len(x) < max(32, int(rate*.15)):
        raise ValueError('Frecuencia inválida o muestras insuficientes.')
    if len(x)*frequency/rate < 8:
        raise ValueError('Se necesitan al menos ocho ciclos de referencia.')
    if not np.isfinite(x).all() or np.max(np.abs(x)) >= .98:
        raise ValueError('Saturación o muestras inválidas: reducí la entrada.')
    t = np.arange(len(x))/rate
    w = 2*np.pi*frequency*t
    a = np.column_stack((np.sin(w), np.cos(w), np.ones(len(x))))
    c = np.linalg.lstsq(a, x, rcond=None)[0]
    amp = float(np.hypot(c[0], c[1]))
    if amp < .005 or np.sqrt(np.mean((x-a@c)**2)) > .05*amp:
        raise ValueError('Referencia débil, inestable o frecuencia incorrecta.')
    return 2*amp, float(c[2])


class CalibrationDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.scope = window.oscilloscope
        self.manager = self.scope.acquisition
        m = self.manager
        kind, _, name, _ = device_info(m.device)
        if m.source != m.AUDIO or kind != 'input' or not m.is_running:
            raise ValueError('Iniciá una entrada física de audio antes de calibrar.')
        self.rate, self.channels = float(m.sample_rate), int(m.channels)
        self.identity = profile_key(m.device, self.rate, self.channels, '')
        self.results = {}
        self.saved = self.scope.voltage_calibration.audio_profiles
        self.setWindowTitle('Calibración vertical de audio')
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f'{name} · {self.rate:g} Hz · {self.channels} canal(es)'))
        note = QLabel('Conectá una señal senoidal de referencia a la entrada elegida. Usá una tensión segura y conocida en los bornes, offset 0 V. Desactivá AGC y mejoras de audio. No cambies la ganancia durante el procedimiento.')
        note.setWordWrap(True)
        layout.addWidget(note)
        form = QFormLayout()
        self.channel = QComboBox()
        for ch in range(1, self.channels+1): self.channel.addItem(f'CH{ch}', ch)
        self.frequency = QDoubleSpinBox(); self.frequency.setDecimals(2)
        self.frequency.setRange(1, min(20000, self.rate*.45)); self.frequency.setValue(1000)
        self.frequency.setSuffix(' Hz')
        self.reference = QDoubleSpinBox(); self.reference.setDecimals(4)
        self.reference.setRange(.001, 100); self.reference.setValue(.2); self.reference.setSuffix(' Vpp')
        self.name = QLineEdit(); self.name.setPlaceholderText('Opcional: ganancia / nombre del perfil')
        form.addRow('Canal:', self.channel); form.addRow('Frecuencia:', self.frequency)
        form.addRow('Referencia real:', self.reference); form.addRow('Perfil:', self.name)
        layout.addLayout(form)
        self.graph = pg.PlotWidget(background='#142336')
        self.graph.setMinimumHeight(120); self.graph.setMaximumHeight(180)
        self.graph.setLabel('left','Digital'); self.graph.setLabel('bottom','Tiempo',units='s')
        self.curve = self.graph.plot(pen=pg.mkPen('#f4d65c',width=2)); layout.addWidget(self.graph)
        self.status = QLabel('Esperando señal'); self.status.setWordWrap(True); layout.addWidget(self.status)
        self.result = QLabel('Sin referencias capturadas'); self.result.setWordWrap(True); layout.addWidget(self.result)
        row = QHBoxLayout(); self.capture = QPushButton('Calibrar canal'); self.verify = QPushButton('Verificar canal')
        row.addWidget(self.capture); row.addWidget(self.verify); layout.addLayout(row)
        self.capture.clicked.connect(self.calibrate_channel); self.verify.clicked.connect(self.verify_channel)
        self.profiles = QComboBox(); self.profiles.addItem('Seleccionar perfil guardado', None)
        for key in self.saved:
            try:
                if json.loads(key)[:4] == json.loads(self.identity)[:4]: self.profiles.addItem(json.loads(key)[4] or 'Sin nombre', key)
            except (ValueError, TypeError, IndexError): pass
        row = QHBoxLayout(); row.addWidget(self.profiles); load = QPushButton('Recuperar'); row.addWidget(load); layout.addLayout(row)
        load.clicked.connect(self.restore_profile)
        row = QHBoxLayout(); self.apply_button = QPushButton('Guardar y aplicar'); close = QPushButton('Cancelar')
        row.addWidget(self.apply_button); row.addWidget(close); layout.addLayout(row)
        self.apply_button.clicked.connect(self.apply_profile); close.clicked.connect(self.reject)
        self.timer = QTimer(self); self.timer.timeout.connect(self.preview); self.timer.start(350)
        self.finished.connect(lambda _: self.timer.stop())
        self.channel.currentIndexChanged.connect(self.update_result)
        self.update_result(); self.resize(560, 540)

    def check_context(self):
        m = self.manager
        if not m.is_running or m.source != m.AUDIO or profile_key(m.device,m.sample_rate,m.channels,'') != self.identity:
            raise ValueError('Cambió la entrada de audio. Cerrá y volvé a abrir la calibración.')

    def samples(self):
        return np.asarray(self.manager.get_data(channel=self.channel.currentData()-1,count=int(self.rate*.25)),dtype=float).reshape(-1)

    def preview(self):
        try:
            x = self.samples(); n = min(len(x), max(32,int(self.rate*5/self.frequency.value())))
            if n: self.curve.setData(np.arange(n)/self.rate,x[-n:])
            pp, _ = estimate(x,self.rate,self.frequency.value())
            self.status.setText(f'Referencia válida · amplitud digital {pp:.5f} u.a. · sin saturación')
        except Exception as exc: self.status.setText(str(exc))

    def update_result(self, *_):
        ch = self.channel.currentData(); item = self.results.get(f'ch{ch}')
        self.verify.setEnabled(bool(item and 'reference_vpp' in item))
        self.apply_button.setEnabled(all(f'ch{i}' in self.results for i in range(1,self.channels+1)))
        summary = []
        for i in range(1,self.channels+1):
            p = self.results.get(f'ch{i}')
            summary.append(f"CH{i}: {p['gain_v_per_unit']:.5g} V/u.a. · " + ('verificado' if p.get('verification_error') is not None else 'referencia única') if p else f'CH{i}: pendiente')
        self.result.setText(' | '.join(summary))

    def calibrate_channel(self):
        try:
            self.check_context(); pp, mean = estimate(self.samples(),self.rate,self.frequency.value())
            ref = self.reference.value(); gain = ref/pp
            self.results[f'ch{self.channel.currentData()}'] = dict(gain_v_per_unit=gain,offset_volts=-gain*mean,
                verified=True, method='generator_sine_single_reference', reference_vpp=ref,
                reference_hz=self.frequency.value(),verification_error=None)
            self.update_result()
        except Exception as exc: QMessageBox.warning(self,'Calibración',str(exc))

    def verify_channel(self):
        try:
            self.check_context(); p = self.results[f'ch{self.channel.currentData()}']; ref = self.reference.value()
            if abs(ref-p['reference_vpp']) < .2*p['reference_vpp'] or self.frequency.value()!=p['reference_hz']:
                raise ValueError('Usá otra amplitud (diferencia de al menos 20 %) y la misma frecuencia.')
            pp,_ = estimate(self.samples(),self.rate,self.frequency.value()); error=abs(p['gain_v_per_unit']*pp-ref)/ref
            if error>.05: raise ValueError(f'Error {error:.1%}: supera 5 %. Revisá la referencia y recalibrá.')
            p['verification_error']=error; self.update_result(); self.status.setText(f'Verificación superada: error {error:.2%}')
        except Exception as exc: QMessageBox.warning(self,'Verificación',str(exc))

    def restore_profile(self):
        key=self.profiles.currentData()
        if not key: return
        if QMessageBox.question(self,'Recuperar perfil','¿Confirmás que la ganancia de entrada y la configuración física no cambiaron?') != QMessageBox.StandardButton.Yes: return
        import copy
        data=copy.deepcopy(self.saved[key])
        if not all(data.get(f'ch{i}',{}).get('verified') for i in range(1,self.channels+1)):
            QMessageBox.warning(self,'Perfil','Perfil incompleto. Repetí la calibración.'); return
        self.results=data; self.name.setText(json.loads(key)[4]); self.update_result()

    def apply_profile(self):
        try:
            self.check_context()
            if not all(f'ch{i}' in self.results for i in range(1,self.channels+1)): raise ValueError('Calibrá todos los canales activos.')
            setting=self.name.text().strip() or 'Referencia externa'
            key=profile_key(self.manager.device,self.rate,self.channels,setting)
            if QMessageBox.question(self,'Aplicar calibración','Se guardará el perfil y se reiniciará la adquisición para evitar mezclar muestras con escalas diferentes. ¿Continuar?') != QMessageBox.StandardButton.Yes: return
            cal=self.scope.voltage_calibration; old=cal.audio_profiles.get(key)
            cal.audio_profiles[key]=self.results
            try: cal.save()
            except Exception:
                if old is None: cal.audio_profiles.pop(key,None)
                else: cal.audio_profiles[key]=old
                raise
            self.timer.stop(); self.scope.disconnect_acquisition()
            self.manager.audio_gain_setting=setting; self.manager.audio_profile_key=key
            self.scope.start_acquisition(); self.accept()
        except Exception as exc: QMessageBox.warning(self,'Calibración',str(exc))


def calibrate(window):
    try: CalibrationDialog(window).exec()
    except Exception as exc: QMessageBox.warning(window,'Calibración',str(exc))
