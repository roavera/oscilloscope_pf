"""Exportar datos procesados antes de interpolación visual, sin refiltrar."""
# CSV_SINGLE_FILTRADO_V1
from copy import deepcopy
import csv
import json
import os
from pathlib import Path
import tempfile
import numpy as np


def snapshot_display(plot):
    meta = deepcopy(getattr(plot, '_capture_filter_metadata', None))
    if not meta:
        raise ValueError('No hay configuración de captura procesada disponible.')
    x = np.array(plot._cursor_signal_x, dtype=float, copy=True)
    channels = getattr(plot, '_raw_channels', None)
    bounds = getattr(plot, '_raw_envelope', None)
    if not len(x) or (channels is None and bounds is None):
        raise ValueError('No hay una captura procesada disponible.')
    signals = (np.array(channels, copy=True),) if channels is not None else tuple(np.array(a, copy=True) for a in bounds)
    if any(a.shape != (len(x), 2) for a in signals):
        raise ValueError('Las muestras y su referencia temporal no coinciden.')
    mx = np.array(plot._math_x, dtype=float, copy=True)
    mv = getattr(plot, '_math_values', None)
    mb = getattr(plot, '_math_bounds', None)
    math = (np.array(mv, copy=True),) if mv is not None else tuple(np.array(a, copy=True) for a in mb) if mb is not None else ()
    if any(a.shape != mx.shape for a in math):
        raise ValueError('Las muestras MATH y su referencia temporal no coinciden.')
    meta['time_reference'] = 'display_time_axis_seconds'
    meta['data_stage'] = 'processed_before_visual_interpolation'
    meta['representation'] = 'samples' if len(signals) == 1 else 'minimum_maximum'
    meta['sample_count'] = len(x)
    meta['math_expression'] = str(getattr(plot, 'math_expression', ''))
    meta['math_unit'] = str(getattr(plot, 'math_unit', 'u.a.'))
    return dict(meta=meta, x=x, signals=signals, mx=mx, math=math)


def write_processed_csv(path, snapshot, channels=(1, 2), include_math=False):
    channels = tuple(ch for ch in (1, 2) if ch in channels)
    if not channels and not include_math:
        raise ValueError('Seleccioná al menos una señal.')
    meta = deepcopy(snapshot['meta'])
    x, signals = snapshot['x'], snapshot['signals']
    mx, math = snapshot['mx'], snapshot['math']
    if include_math and not math:
        raise ValueError('No hay datos MATH.')
    unit = 'V' if meta['amplitude_unit'] == 'V' else 'ua'
    columns = ['tiempo_s'] if channels else []
    arrays = [x] if channels else []
    for ch in channels:
        for a, suffix in zip(signals, ('',) if len(signals)==1 else ('_min','_max')):
            columns.append(f'ch{ch}{suffix}_{unit}')
            arrays.append(a[:, ch-1])
    if include_math:
        # Usar el eje propio si MATH no coincide con el de CH1/CH2.
        if not channels or len(mx)!=len(x) or not np.array_equal(mx,x):
            columns.append('math_tiempo_s')
            arrays.append(mx)
        for a, suffix in zip(math, ('',) if len(math)==1 else ('_min','_max')):
            columns.append('math'+suffix)
            arrays.append(a)
    else:
        meta.pop('math_expression', None)
        meta.pop('math_unit', None)
    meta['selected_channels'] = list(channels)
    meta['include_math'] = bool(include_math)
    path = Path(path)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',newline='',dir=path.parent,delete=False) as f:
            tmp = f.name
            f.write('# oscilloscope_processed_csv_v1\n')
            f.write('# metadata='+json.dumps(meta,ensure_ascii=True,sort_keys=True)+'\n')
            writer = csv.writer(f)
            writer.writerow(columns)
            for i in range(max(map(len, arrays))):
                writer.writerow([format(float(a[i]),'.17g') if i<len(a) else '' for a in arrays])
        os.replace(tmp,path)
        tmp=None
    finally:
        if tmp is not None:
            os.unlink(tmp)
