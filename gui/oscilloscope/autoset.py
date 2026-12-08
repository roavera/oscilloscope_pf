"""One-shot AutoSet planning on calibrated samples."""
import numpy as np
from trigger.auto_level import estimate_auto_level


def plan_autoset(samples, fs, channels, scales, times, divisions=12):
    plans = []
    for ch in channels:
        x = np.asarray(samples[:, ch], dtype=float)
        if len(x) < 32 or not np.all(np.isfinite(x)):
            continue
        level = estimate_auto_level(x)
        if level is None:
            continue
        lo, hi = float(x.min()), float(x.max())
        mid = (lo + hi) / 2
        # Account for the existing +/-4 division position limit.
        scale = scales[-1]
        for candidate in scales:
            pos = np.clip(-mid / candidate, -4, 4)
            if max(abs(lo / candidate + pos), abs(hi / candidate + pos)) <= 3:
                scale = candidate
                break
        pos = float(np.clip(-mid / scale, -4, 4))
        # Hysteresis rejects small oscillations around the crossing level.
        low, high = np.percentile(x, [5, 95])
        h = 0.1 * (high - low)
        armed = False
        crossings = []
        for i, v in enumerate(x):
            if v <= level - h:
                armed = True
            elif armed and v >= level + h:
                crossings.append(i)
                armed = False
        period = None
        if len(crossings) >= 4:
            intervals = np.diff(crossings)
            median = float(np.median(intervals))
            if median >= 4 and np.mean(abs(intervals - median) <= max(1, .1 * median)) >= .9:
                period = median / fs
        plans.append((ch, scale, pos, level, period))
    if not plans:
        return [], None, None
    source = next((p for p in plans if p[4] is not None), plans[0])
    allowed = [t for t in times if 0 < t <= .05]
    timebase = None
    if source[4] is not None and allowed:
        target = 3 * source[4] / divisions
        timebase = min(allowed, key=lambda t: abs(np.log(t / target)))
    return plans, source, timebase
