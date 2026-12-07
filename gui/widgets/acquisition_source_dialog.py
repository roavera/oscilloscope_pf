"""Configuración inicial de fuente, número de canales y simulación.

No inicia la captura: la selección se devuelve a MainWindow al aceptar.
"""
from __future__ import annotations

from PySide6.QtCore import Slot
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFormLayout, QGroupBox, QHBoxLayout, QLabel, QPushButton,
    QStackedWidget, QTabWidget, QVBoxLayout, QWidget, QFrame, QLineEdit,
)

from acquisition.acquisition_manager import AcquisitionManager
from gui.panels.simulator_controls import SimulatorControls


class PhysicalGeneratorChannelForm(QGroupBox):
    """Configuración opcional de las SALIDAS del generador físico (no ADC)."""

    def __init__(self, number: int, parent=None):
        super().__init__(f"Salida CH{number}", parent)
        self.setObjectName("sourceChannelGroup")
        self.enabled = QCheckBox(f"Encender salida CH{number}")
        self.enabled.setChecked(False)  # Nunca activar hardware por defecto.
        self.waveform = QComboBox()
        self.waveform.addItem("Senoidal", 0)
        self.waveform.addItem("Cuadrada", 1)
        self.waveform.addItem("Triangular", 2)
        if number == 2:
            self.waveform.setCurrentIndex(1)
        self.frequency = SimulatorControls._spin(
            0.001, 1_000_000.0, 1000.0 if number == 1 else 500.0,
            100.0, " Hz", 3,
        )
        self.amplitude = SimulatorControls._spin(
            0.0, 100.0, 50.0, 5.0, " % FS", 0,
        )
        form = QFormLayout(self)
        form.addRow(self.enabled)
        form.addRow("Forma de onda:", self.waveform)
        form.addRow("Frecuencia:", self.frequency)
        form.addRow("Amplitud:", self.amplitude)

    def settings(self):
        return {
            "enabled": self.enabled.isChecked(),
            "waveform": self.waveform.currentData(),
            "frequency": self.frequency.value(),
            "amplitude_percent": self.amplitude.value(),
        }


class AcquisitionSourceDialog(QDialog):
    """Selector modal mostrado después de pulsar INICIAR OSCILOSCOPIO."""

    AUTOMATIC_PORT = "Detectar automáticamente"

    def __init__(self, current_source=AcquisitionManager.AUDIO,
                 current_channels=1, current_usb_port=None,
                 current_audio_device=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Fuente de adquisición")
        self.setObjectName("AcquisitionSourceDialog")
        self.setMinimumWidth(620)
        self.setModal(True)
        self._apply_dialog_theme(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(12)

        heading = QLabel("Configuración de la adquisición")
        heading.setObjectName("sourceDialogTitle")
        layout.addWidget(heading)

        divider = QFrame(self)
        divider.setObjectName("sourceDialogDivider")
        divider.setFixedHeight(2)
        layout.addWidget(divider)

        form = QFormLayout()
        self.source = QComboBox()
        self.source.addItem("Audio de la computadora", AcquisitionManager.AUDIO)
        self.source.addItem("Generador de funciones", AcquisitionManager.SIMULATOR)
        self.source.addItem("Blackpill física (USB CDC)", AcquisitionManager.BLACKPILL_USB)
        form.addRow(self._field_label("Fuente de adquisición:"), self.source)

        self.channel_count = QComboBox()
        self.channel_count.addItem("1 canal · CH1 centrado", 1)
        self.channel_count.addItem("2 canales · CH1 arriba / CH2 abajo", 2)
        form.addRow(self._field_label("Canales de entrada:"), self.channel_count)
        layout.addLayout(form)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._audio_page(current_audio_device))
        self.pages.addWidget(self._simulator_page())
        self.pages.addWidget(self._blackpill_page(current_usb_port))
        layout.addWidget(self.pages)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        start_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        start_button.setText("Iniciar osciloscopio")
        start_button.setObjectName("sourceStartButton")
        cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        cancel_button.setText("Cancelar")
        cancel_button.setObjectName("sourceCancelButton")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        idx = self.source.findData(current_source)
        self.source.setCurrentIndex(max(0, idx))
        idx = self.channel_count.findData(current_channels)
        self.channel_count.setCurrentIndex(max(0, idx))
        self.source.currentIndexChanged.connect(self._update_page)
        self.channel_count.currentIndexChanged.connect(self._update_page)
        self._update_page()

    # SOURCE_DIALOG_GEOMETRY_ONLY_V2
    def exec(self):
        """Ajustar tamaño inicial al layout real, sin cambiar su estructura."""
        self.ensurePolished()
        self.layout().activate()
        required = self.minimumSizeHint().expandedTo(self.minimumSize())
        preferred = self.sizeHint().expandedTo(required)
        parent = self.parentWidget()
        screen = parent.window().screen() if parent is not None else self.screen()
        width = max(650, preferred.width())
        height = preferred.height()
        if screen is not None:
            area = screen.availableGeometry()
            # No imponer un tamaño inferior al mínimo que exige el layout.
            width = max(required.width(), min(width, max(1, area.width() - 24)))
            height = max(required.height(), min(height, max(1, area.height() - 52)))
        self.resize(width, height)
        if screen is not None:
            # Qt usa coordenadas lógicas, incluyendo monitores con origen negativo.
            x = area.left() + max(0, (area.width() - self.width() - 16) // 2)
            y = area.top() + max(0, (area.height() - self.height() - 40) // 2)
            self.move(x, y)
        return super().exec()

    @staticmethod
    def _field_label(text):
        label = QLabel(text)
        label.setObjectName("sourceDialogFieldLabel")
        return label

    def _apply_dialog_theme(self, parent):
        """Contraste local en ambos temas; no modifica la apariencia del display."""
        theme_manager = getattr(parent, "theme_manager", None)
        dark = getattr(theme_manager, "current_theme", "dark") != "light"
        if dark:
            bg, title, text, soft, line = (
                "#0B1523", "#F2F8FF", "#D7E6F5", "#A0B5CB", "#32D3E8"
            )
            panel, panel_border = "#142336", "#344B62"
            button_bg, button_hover, button_border = "#174D65", "#20647A", "#32D3E8"
        else:
            bg, title, text, soft, line = (
                "#E8EFF5", "#183149", "#40576D", "#526B83", "#007F9C"
            )
            panel, panel_border = "#F8FAFC", "#C4D3E0"
            button_bg, button_hover, button_border = "#00728C", "#005B70", "#007F9C"

        # El estilo del tab se define además en dark.qss y light.qss:
        # así se corrigen todas las pestañas de la aplicación.
        self.setStyleSheet(f"""
            QDialog#AcquisitionSourceDialog {{ background-color: {bg}; }}
            QLabel#sourceDialogTitle {{ color: {title}; font-size: 18px;
                                         font-weight: 700; background: transparent; }}
            QFrame#sourceDialogDivider {{ background-color: {line}; border: none; }}
            QLabel#sourceDialogFieldLabel {{ color: {text}; font-weight: 600;
                                              background: transparent; }}
            QLabel#sourceDialogHint {{ color: {soft}; background: transparent; }}
            QGroupBox#sourceChannelGroup {{ background: transparent;
                border: none; margin: 0px; padding: 0px; }}
            QPushButton#sourceStartButton {{ color: #FFFFFF; background-color: {button_bg};
                border: 1px solid {button_border}; border-radius: 7px;
                padding: 8px 13px; font-weight: 600; min-height: 26px; }}
            QPushButton#sourceStartButton:hover {{ background-color: {button_hover}; }}
        """)

    @staticmethod
    def _note(text):
        label = QLabel(text)
        label.setWordWrap(True)
        return label

    def _audio_page(self, current_device=None):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel("Entrada de audio del equipo"))
        row = QHBoxLayout()
        self.audio_device = QComboBox()
        row.addWidget(self.audio_device, 1)
        refresh = QPushButton("Actualizar dispositivos")
        refresh.clicked.connect(self.refresh_audio_devices)
        row.addWidget(refresh)
        layout.addLayout(row)
        self.audio_note = self._note("")
        layout.addWidget(self.audio_note)
        self.audio_rate = QComboBox()
        self.audio_rate.addItem('Automática', None)
        for rate in (8000, 16000, 22050, 32000, 44100, 48000, 88200, 96000, 176400, 192000, 384000):
            self.audio_rate.addItem(f'{rate} Hz', rate)
        layout.addWidget(QLabel('Frecuencia de muestreo (validada al iniciar)'))
        layout.addWidget(self.audio_rate)
        self.audio_gain_setting = QLineEdit()
        self.audio_gain_setting.hide()
        self._pending_audio_profile = None
        self.audio_cal_note = self._note('Calibración: disponible después de iniciar la adquisición.')
        layout.addWidget(self.audio_cal_note)
        self.audio_profile_button = QPushButton('Recuperar perfil de calibración')
        self.audio_profile_button.clicked.connect(self._choose_audio_profile)
        layout.addWidget(self.audio_profile_button)
        self.audio_device.currentIndexChanged.connect(self._audio_calibration_visibility)
        self.audio_device.currentIndexChanged.connect(self._audio_rate_refresh)
        self.refresh_audio_devices(current_device)
        self._audio_rate_refresh()
        self._audio_calibration_visibility()
        layout.addStretch()
        return page

    def _audio_rate_refresh(self, *_):
        if not hasattr(self, 'audio_rate'):
            return
        try:
            from acquisition.audio_configuration import default_rate
            rate = default_rate(self.audio_device.currentData())
            self.audio_rate.setItemText(0, f'Automática ({rate:g} Hz)')
        except Exception:
            self.audio_rate.setItemText(0, 'Automática (no detectada)')

    def _audio_calibration_visibility(self, *_):
        device = self.audio_device.currentData()
        physical = bool(device and device[0] == 'input')
        self.audio_profile_button.setVisible(physical)
        self.audio_cal_note.setVisible(physical)
        self.audio_gain_setting.clear()
        self.audio_cal_note.setText('Calibración: iniciá la adquisición y abrí Configuración → Calibración con generador.')

    def _choose_audio_profile(self):
        from PySide6.QtWidgets import QInputDialog
        setting, ok = QInputDialog.getText(self, 'Recuperar calibración',
            'Identificación de la ganancia usada al calibrar. Dejá vacío para usar unidades digitales.',
            text=self.audio_gain_setting.text())
        if ok:
            self.audio_gain_setting.setText(setting.strip())
            self.audio_cal_note.setText('Se buscará el perfil correspondiente al iniciar.' if setting.strip() else 'Sin perfil seleccionado: unidades digitales.')

    @Slot()
    def refresh_audio_devices(self, selected=None):
        if not hasattr(self, "audio_device"):
            return
        if selected is None and self.audio_device.count():
            selected = self.audio_device.currentData()
        self.audio_device.clear()
        try:
            import sounddevice as sd
            host_apis = sd.query_hostapis()
            devices = sd.query_devices()
        except Exception as exc:
            self.audio_note.setText(f"No se pudieron consultar dispositivos: {exc}")
            return
        self.audio_device.addItem("Entrada predeterminada del sistema", ("input", None))
        for index, info in enumerate(devices):
            if int(info.get("max_input_channels", 0)) <= 0:
                continue
            host = host_apis[int(info["hostapi"])]["name"]
            self.audio_device.addItem(
                f"{info['name']} — {host}", ("input", int(index))
            )
        loopbacks = 0
        try:
            import soundcard as sc
            for microphone in sc.all_microphones(include_loopback=True):
                if getattr(microphone, "isloopback", False):
                    self.audio_device.addItem(
                        f"Loopback — {microphone.name}",
                        ("loopback", microphone.id),
                    )
                    loopbacks += 1
        except Exception:
            pass
        if selected is not None:
            index = self.audio_device.findData(selected)
            if index >= 0:
                self.audio_device.setCurrentIndex(index)
        note = "Elegí una entrada disponible o una fuente loopback."
        if loopbacks == 0:
            note += " No se detectó loopback; instalá/activá una fuente de loopback en el sistema."
        self.audio_note.setText(note)

    def _simulator_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        hint = self._note("Configurá una señal independiente para cada canal.")
        hint.setObjectName("sourceDialogHint")
        layout.addWidget(hint)
        self.sim_tabs = QTabWidget()
        self.sim_ch1 = SimulatorControls(channel="CH1")
        self.sim_ch2 = SimulatorControls(channel="CH2")
        self.sim_ch2.set_waveform("square")
        self.sim_ch2.frequency.setValue(500.0)
        for panel in (self.sim_ch1, self.sim_ch2):
            panel.setTitle("")
            panel.setProperty("scopeTabContent", True)
            panel.layout().setContentsMargins(12, 12, 12, 12)
            panel.layout().setSpacing(8)
        self.sim_tabs.addTab(self.sim_ch1, "CH1")
        self.sim_tabs.addTab(self.sim_ch2, "CH2")
        layout.addWidget(self.sim_tabs)
        return page

    def _blackpill_page(self, selected_port):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(self._note(
            "Conectá la Blackpill por USB CDC. Se usa el mismo puerto para "
            "adquirir uno o dos canales; la placa debe transmitir el modo elegido."
        ))
        row = QHBoxLayout()
        self.port = QComboBox()
        self.port.setEditable(True)
        self.port.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        row.addWidget(self.port, 1)
        refresh = QPushButton("Actualizar puertos")
        refresh.clicked.connect(self.refresh_ports)
        row.addWidget(refresh)
        layout.addWidget(QLabel("Puerto serie:"))
        layout.addLayout(row)
        self.port_note = self._note("")
        layout.addWidget(self.port_note)

        # Esto controla SALIDAS del DAC, no define qué señal recibe el ADC.
        self.configure_hardware_generator = QCheckBox(
            "Configurar también el generador de salida de la Blackpill al conectar"
        )
        self.configure_hardware_generator.setChecked(False)
        layout.addWidget(self.configure_hardware_generator)
        layout.addWidget(self._note(
            "Opcional: envía comandos de forma, frecuencia y amplitud a las "
            "salidas físicas. No sustituye la conexión eléctrica de la señal "
            "a las entradas del ADC; ambas son independientes."
        ))
        self.physical_tabs = QTabWidget()
        self.physical_ch1 = PhysicalGeneratorChannelForm(1)
        self.physical_ch2 = PhysicalGeneratorChannelForm(2)
        for panel in (self.physical_ch1, self.physical_ch2):
            panel.setTitle("")
            panel.setProperty("scopeTabContent", True)
            panel.layout().setContentsMargins(12, 12, 12, 12)
            panel.layout().setSpacing(8)
        self.physical_tabs.addTab(self.physical_ch1, "Salida L")
        self.physical_tabs.addTab(self.physical_ch2, "Salida R")
        self.physical_tabs.setEnabled(False)
        self.configure_hardware_generator.toggled.connect(self.physical_tabs.setEnabled)
        layout.addWidget(self.physical_tabs)
        layout.addStretch()
        self.refresh_ports()
        if selected_port:
            index = self.port.findData(selected_port)
            if index >= 0:
                self.port.setCurrentIndex(index)
            else:
                self.port.setEditText(str(selected_port))
        return page

    @Slot()
    def refresh_ports(self):
        old_port = self._selected_port() if self.port.count() else None
        self.port.clear()
        self.port.addItem(self.AUTOMATIC_PORT, None)
        try:
            from communication.transport import list_serial_ports
            ports = list_serial_ports()
        except Exception as exc:
            self.port_note.setText(f"No se pudieron consultar puertos: {exc}")
            ports = []
        else:
            self.port_note.setText(
                "Elegí el COM de la placa, o dejá la detección automática."
                if ports else
                "No se detectaron puertos. Podés escribir COM5 manualmente "
                "o conectar la placa y actualizar."
            )
        for port in ports:
            self.port.addItem(str(port), port.device)
        if old_port:
            index = self.port.findData(old_port)
            if index >= 0:
                self.port.setCurrentIndex(index)
            else:
                self.port.setEditText(old_port)

    def _selected_port(self):
        current = self.port.currentText().strip()
        if not current or current == self.AUTOMATIC_PORT:
            return None
        index = self.port.currentIndex()
        if index >= 0 and current == self.port.itemText(index):
            return self.port.itemData(index)
        return current

    @Slot()
    def _update_page(self, *_):
        selected = self.source.currentData()
        page = {AcquisitionManager.AUDIO: 0,
                AcquisitionManager.SIMULATOR: 1,
                AcquisitionManager.BLACKPILL_USB: 2}[selected]
        self.pages.setCurrentIndex(page)
        stereo = self.channel_count.currentData() == 2
        self.sim_tabs.setTabEnabled(1, stereo)
        self.physical_tabs.setTabEnabled(1, stereo)
        if not stereo:
            self.sim_tabs.setCurrentIndex(0)
            self.physical_tabs.setCurrentIndex(0)

    def configuration(self):
        return {
            "source": self.source.currentData(),
            "channels": self.channel_count.currentData(),
            "usb_port": self._selected_port(),
            "audio_device": self.audio_device.currentData(),
            "audio_rate": self.audio_rate.currentData(),
            "audio_gain_setting": self.audio_gain_setting.text().strip(),
            "pending_audio_profile": self._pending_audio_profile,
            "simulator": [self.sim_ch1.get_settings(), self.sim_ch2.get_settings()],
            "physical_generator": (
                [self.physical_ch1.settings(), self.physical_ch2.settings()]
                if self.configure_hardware_generator.isChecked() else None
            ),
        }
