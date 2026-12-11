# Osciloscopio de Audio en Python

Osciloscopio digital de dos canales para adquirir, visualizar y medir señales de audio en una computadora. Puede trabajar con la placa Blackpill y el códec PCM3060, con una entrada de audio de la PC o con el generador de funciones integrado. El generador permite probar las herramientas del instrumento sin conectar hardware externo.

Proyecto Final de Ingeniería en Electrónica de la Facultad de Ingeniería, Universidad Nacional de La Plata. Desarrollado por **Rocío Aparicio Vera**.

## Iniciar el osciloscopio

**En Windows, con el instalador.** Descargá el ejecutable, completá la instalación y abrí **Osciloscopio** desde el menú Inicio. [Descargar el instalador para Windows](https://github.com/roavera/oscilloscope_pf/raw/refs/heads/main/Output/Instalador_Osciloscopio_Audio_v1_0.exe)

**Desde el código fuente.** Con Git y Python instalados, ejecutá estos comandos en PowerShell. Si ya clonaste el proyecto, empezá en la carpeta del repositorio y omití las dos primeras líneas.

```powershell
git clone https://github.com/roavera/oscilloscope_pf.git
cd oscilloscope_pf
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## Primera medición sin hardware

1. Presioná **Iniciar osciloscopio** y elegí **Generador de funciones** como fuente.
2. Habilitá CH1 y seleccioná una señal **senoidal de 1 kHz**, con **1 V de amplitud pico**, **0 V de offset** y ruido en cero. Confirmá la configuración.
3. Elegí el modo **Sampling**, ajustá CH1 a **500 mV/div** y la base de tiempo a **1 ms/div**. Para estabilizar la traza, seleccioná disparo **Edge** en CH1, con flanco ascendente y nivel de **0 V**.
4. En el panel de mediciones, consultá la **frecuencia** y la **tensión pico a pico** de CH1.

La señal debería ocupar **cuatro divisiones verticales** de pico a pico (2 Vpp). En las doce divisiones horizontales deberían verse aproximadamente **doce períodos**. Las mediciones esperadas son cercanas a **1 kHz** y **2 Vpp**.

## Fuentes de adquisición

| Fuente | Qué adquiere | Frecuencia de muestreo por canal |
|---|---|---|
| Blackpill USB | Señales adquiridas por el códec PCM3060. La placa transmite muestras PCM de 24 bits con signo por USB CDC. | 97.656,25 muestras/s nominales |
| Audio PC | Señales de una entrada de audio o, mediante loopback, el audio reproducido por la computadora. | Depende del dispositivo y de la configuración seleccionada. |
| Generador de funciones | Señales configurables por canal, con formas senoidal, cuadrada, triangular, pulso, continua y doble tono. Permite sumar ruido gaussiano. | 97.656,25 muestras/s |

Para interpretar en voltios las mediciones de una entrada física, se utiliza el perfil de calibración correspondiente a la fuente y al canal.

## Funciones del instrumento

| Función | Opciones |
|---|---|
| Adquisición | Sampling, Peak Detect, Average, Envelope, High Resolution, FastAct y Roll. |
| Disparo | Modos Auto, Normal y Single. Disparo por flanco (Edge), ancho de pulso (Pulse Width), Timeout, Runt y condición lógica entre canales. |
| Mediciones y cursores | Mediciones de amplitud y tiempo en ambos canales, retardo y fase entre canales, cursores de tiempo y tensión y seguimiento de la traza (Track). |
| Canal MATH | Operaciones aritméticas, integración, derivación, funciones algebraicas y trascendentes, comparaciones y operaciones lógicas. |
| Filtros digitales | IIR Butterworth y FIR con ventana de Hamming. Respuestas pasabajos, pasaaltos, pasabanda y rechazabanda. |
| Visualización y exportación | Vista temporal, modo XY, exportación de muestras en CSV y capturas de pantalla en PNG. |

## Documentación técnica

El protocolo describe el formato de las tramas USB, la disposición de las muestras de CH1 y CH2 y los comandos que intercambian la aplicación y la placa. [Consultar el protocolo de comunicación](communication/PROTOCOLO.md)
