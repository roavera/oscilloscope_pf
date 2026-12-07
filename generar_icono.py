"""Exporta el icono original de la aplicación a un ICO multirresolución."""
from pathlib import Path
import struct
import sys
from PySide6.QtCore import QBuffer, QIODevice, QSize
from PySide6.QtWidgets import QApplication

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
from gui.theme.app_icon import create_oscilloscope_icon


def main():
    app = QApplication.instance() or QApplication([])
    icon = create_oscilloscope_icon()
    sizes = (16, 24, 32, 48, 64, 96, 128, 256)
    images = []
    for size in sizes:
        pixmap = icon.pixmap(QSize(size, size))
        if pixmap.isNull() or pixmap.width() != size or pixmap.height() != size:
            raise RuntimeError(f'No se pudo obtener el icono de {size} px')
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not pixmap.save(buffer, 'PNG'):
            raise RuntimeError(f'No se pudo codificar el icono de {size} px')
        images.append(bytes(buffer.data()))
        buffer.close()
    # ICO de Windows con imágenes PNG y directorio multirresolución.
    data = bytearray(struct.pack('<HHH', 0, 1, len(sizes)))
    offset = 6 + 16 * len(sizes)
    for size, image in zip(sizes, images):
        data.extend(struct.pack('<BBBBHHII', size % 256, size % 256,
                                0, 0, 1, 32, len(image), offset))
        offset += len(image)
    for image in images:
        data.extend(image)
    target = root / 'assets' / 'oscilloscope.ico'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    print(f'Icono generado: {target}')


if __name__ == '__main__':
    main()
