"""Math and statistics utilities for analytics."""
from __future__ import annotations

import math
from typing import List, Optional, Tuple


def mean(values: List[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)


def median(values: List[float]) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    n = len(s)
    mid = n // 2
    if n % 2 == 0:
        return (s[mid - 1] + s[mid]) / 2.0
    return s[mid]


def std_dev(values: List[float]) -> float:
    if len(values) < 2:
        return 0.0
    m = mean(values)
    variance = sum((x - m) ** 2 for x in values) / (len(values) - 1)
    return math.sqrt(variance)


def variance(values: List[float]) -> float:
    if len(values) < 2:
        return 0.0
    m = mean(values)
    return sum((x - m) ** 2 for x in values) / (len(values) - 1)


def min_val(values: List[float]) -> float:
    return min(values) if values else 0.0


def max_val(values: List[float]) -> float:
    return max(values) if values else 0.0


def percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    if not 0 <= p <= 100:
        raise ValueError("Percentile must be between 0 and 100")
    s = sorted(values)
    k = (len(s) - 1) * p / 100
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return s[int(k)]
    return s[f] * (c - k) + s[c] * (k - f)


def iqr(values: List[float]) -> float:
    return percentile(values, 75) - percentile(values, 25)


def z_score(value: float, values: List[float]) -> float:
    sd = std_dev(values)
    if sd == 0:
        return 0.0
    return (value - mean(values)) / sd


def moving_average(values: List[float], window: int) -> List[float]:
    if window < 1:
        raise ValueError("Window must be >= 1")
    if len(values) < window:
        return [mean(values)] if values else []
    result = []
    for i in range(len(values)):
        start = max(0, i - window + 1)
        result.append(mean(values[start:i + 1]))
    return result


def exponential_moving_average(values: List[float], span: int) -> List[float]:
    if span < 1:
        raise ValueError("Span must be >= 1")
    if not values:
        return []
    alpha = 2.0 / (span + 1)
    ema = [values[0]]
    for v in values[1:]:
        ema.append(alpha * v + (1 - alpha) * ema[-1])
    return ema


def weighted_moving_average(values: List[float], window: int) -> List[float]:
    if window < 1:
        raise ValueError("Window must be >= 1")
    if len(values) < window:
        return [mean(values)] if values else []
    result = []
    weights = list(range(1, window + 1))
    total_weight = sum(weights)
    for i in range(len(values)):
        start = max(0, i - window + 1)
        segment = values[start:i + 1]
        w = list(range(1, len(segment) + 1))
        wt = sum(w)
        result.append(sum(v * ww for v, ww in zip(segment, w)) / wt)
    return result


def detect_anomalies(
    values: List[float],
    threshold: float = 2.0,
    method: str = "zscore",
) -> List[Tuple[int, float]]:
    """Detect anomalous values. Returns list of (index, value) tuples."""
    if len(values) < 3:
        return []

    anomalies = []
    if method == "zscore":
        m = mean(values)
        sd = std_dev(values)
        if sd == 0:
            return []
        for i, v in enumerate(values):
            z = abs((v - m) / sd)
            if z > threshold:
                anomalies.append((i, v))
    elif method == "iqr":
        q1 = percentile(values, 25)
        q3 = percentile(values, 75)
        iqr_val = q3 - q1
        lower = q1 - threshold * iqr_val
        upper = q3 + threshold * iqr_val
        for i, v in enumerate(values):
            if v < lower or v > upper:
                anomalies.append((i, v))
    elif method == "mad":
        med = median(values)
        mad = median([abs(v - med) for v in values])
        if mad == 0:
            return []
        for i, v in enumerate(values):
            if abs(v - med) / mad > threshold:
                anomalies.append((i, v))
    return anomalies


def rate_of_change(values: List[float]) -> List[float]:
    if len(values) < 2:
        return []
    result = []
    for i in range(1, len(values)):
        if values[i - 1] == 0:
            result.append(0.0)
        else:
            result.append((values[i] - values[i - 1]) / values[i - 1] * 100)
    return result


def correlation(x: List[float], y: List[float]) -> float:
    if len(x) != len(y) or len(x) < 2:
        return 0.0
    mx, my = mean(x), mean(y)
    num = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y))
    den_x = math.sqrt(sum((xi - mx) ** 2 for xi in x))
    den_y = math.sqrt(sum((yi - my) ** 2 for yi in y))
    if den_x == 0 or den_y == 0:
        return 0.0
    return num / (den_x * den_y)


def linear_regression(x: List[float], y: List[float]) -> Tuple[float, float]:
    """Returns (slope, intercept)."""
    if len(x) != len(y) or len(x) < 2:
        return 0.0, 0.0
    mx, my = mean(x), mean(y)
    num = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y))
    den = sum((xi - mx) ** 2 for xi in x)
    if den == 0:
        return 0.0, my
    slope = num / den
    intercept = my - slope * mx
    return slope, intercept


def predict_next(values: List[float], steps: int = 1) -> List[float]:
    """Simple linear prediction."""
    if len(values) < 2:
        return [values[0]] * steps if values else [0.0] * steps
    x = list(range(len(values)))
    slope, intercept = linear_regression([float(v) for v in x], values)
    predictions = []
    for i in range(steps):
        predictions.append(intercept + slope * (len(values) + i))
    return predictions


def normalize(values: List[float], min_val_target: float = 0, max_val_target: float = 1) -> List[float]:
    if not values:
        return []
    vmin, vmax = min(values), max(values)
    if vmin == vmax:
        return [(min_val_target + max_val_target) / 2] * len(values)
    return [
        min_val_target + (v - vmin) / (vmax - vmin) * (max_val_target - min_val_target)
        for v in values
    ]


def entropy(values: List[float]) -> float:
    if not values:
        return 0.0
    total = sum(abs(v) for v in values)
    if total == 0:
        return 0.0
    probs = [abs(v) / total for v in values if v != 0]
    return -sum(p * math.log2(p) for p in probs if p > 0)


def gini_coefficient(values: List[float]) -> float:
    if not values or len(values) < 2:
        return 0.0
    s = sorted(values)
    n = len(s)
    total = sum(s)
    if total == 0:
        return 0.0
    cumulative = 0.0
    gini_sum = 0.0
    for i, v in enumerate(s):
        cumulative += v
        gini_sum += (2 * (i + 1) - n - 1) * v
    return gini_sum / (n * total)


def sharpe_ratio(returns: List[float], risk_free_rate: float = 0.0) -> float:
    if len(returns) < 2:
        return 0.0
    excess = [r - risk_free_rate for r in returns]
    sd = std_dev(excess)
    if sd == 0:
        return 0.0
    return mean(excess) / sd


def max_drawdown(values: List[float]) -> float:
    if not values:
        return 0.0
    peak = values[0]
    max_dd = 0.0
    for v in values:
        if v > peak:
            peak = v
        dd = (peak - v) / peak if peak > 0 else 0
        max_dd = max(max_dd, dd)
    return max_dd
