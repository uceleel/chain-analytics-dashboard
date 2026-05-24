"""Gas price trend analysis and prediction."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from core.models import Chain, GasEstimate
from utils.math_utils import (
    exponential_moving_average,
    linear_regression,
    mean,
    median,
    predict_next,
    std_dev,
    moving_average,
    detect_anomalies,
    percentile,
)

logger = logging.getLogger(__name__)


class GasAnalyzer:
    """Analyzes gas price trends and generates predictions."""

    def __init__(self, history_size: int = 100):
        self.history_size = history_size
        self._gas_history: Dict[str, List[Tuple[datetime, float]]] = {}
        self._base_fee_history: Dict[str, List[Tuple[datetime, float]]] = {}

    def add_gas_sample(self, chain: Chain, gas_price: float, timestamp: Optional[datetime] = None) -> None:
        key = chain.value
        if key not in self._gas_history:
            self._gas_history[key] = []
        self._gas_history[key].append((timestamp or datetime.utcnow(), gas_price))
        if len(self._gas_history[key]) > self.history_size:
            self._gas_history[key] = self._gas_history[key][-self.history_size:]

    def add_base_fee_sample(self, chain: Chain, base_fee: float, timestamp: Optional[datetime] = None) -> None:
        key = chain.value
        if key not in self._base_fee_history:
            self._base_fee_history[key] = []
        self._base_fee_history[key].append((timestamp or datetime.utcnow(), base_fee))
        if len(self._base_fee_history[key]) > self.history_size:
            self._base_fee_history[key] = self._base_fee_history[key][-self.history_size:]

    def get_gas_prices(self, chain: Chain) -> List[float]:
        key = chain.value
        return [p for _, p in self._gas_history.get(key, [])]

    def get_base_fees(self, chain: Chain) -> List[float]:
        key = chain.value
        return [f for _, f in self._base_fee_history.get(key, [])]

    def get_timestamps(self, chain: Chain) -> List[datetime]:
        key = chain.value
        return [t for t, _ in self._gas_history.get(key, [])]

    def analyze(self, chain: Chain) -> GasEstimate:
        prices = self.get_gas_prices(chain)
        base_fees = self.get_base_fees(chain)

        if not prices:
            return GasEstimate(chain=chain)

        current = prices[-1]
        safe_low = percentile(prices, 10) if len(prices) >= 5 else min(prices)
        standard = median(prices)
        fast = percentile(prices, 80) if len(prices) >= 5 else max(prices)
        instant = max(prices)
        base_fee = base_fees[-1] if base_fees else 0.0
        priority_fee = max(0, current - base_fee) if base_fee > 0 else 0.0

        trend = self._determine_trend(prices)
        pred_1h = self._predict(chain, steps=5)
        pred_4h = self._predict(chain, steps=20)
        pred_24h = self._predict(chain, steps=120)

        return GasEstimate(
            chain=chain,
            safe_low=safe_low,
            standard=standard,
            fast=fast,
            instant=instant,
            base_fee=base_fee,
            priority_fee=priority_fee,
            prediction_1h=pred_1h,
            prediction_4h=pred_4h,
            prediction_24h=pred_24h,
            trend=trend,
            confidence=self._calculate_confidence(prices),
        )

    def _determine_trend(self, prices: List[float]) -> str:
        if len(prices) < 3:
            return "stable"
        recent = prices[-min(10, len(prices)):]
        older = prices[-min(20, len(prices)):-min(10, len(prices))] if len(prices) > 10 else prices[:len(prices)//2]
        if not older:
            return "stable"
        recent_avg = mean(recent)
        older_avg = mean(older)
        if older_avg == 0:
            return "stable"
        change_pct = (recent_avg - older_avg) / older_avg * 100
        if change_pct > 20:
            return "rising"
        elif change_pct < -20:
            return "falling"
        return "stable"

    def _predict(self, chain: Chain, steps: int = 1) -> float:
        prices = self.get_gas_prices(chain)
        if len(prices) < 2:
            return prices[-1] if prices else 0.0
        predictions = predict_next(prices, steps)
        return max(0, predictions[-1])

    def _calculate_confidence(self, prices: List[float]) -> float:
        if len(prices) < 3:
            return 0.0
        sd = std_dev(prices)
        m = mean(prices)
        if m == 0:
            return 0.0
        cv = sd / m  # coefficient of variation
        data_score = min(1.0, len(prices) / 50)
        stability_score = max(0.0, 1.0 - cv)
        return round((data_score * 0.4 + stability_score * 0.6), 2)

    def detect_gas_spikes(self, chain: Chain, threshold: float = 2.0) -> List[Tuple[int, float]]:
        prices = self.get_gas_prices(chain)
        return detect_anomalies(prices, threshold=threshold)

    def get_gas_statistics(self, chain: Chain) -> Dict[str, float]:
        prices = self.get_gas_prices(chain)
        if not prices:
            return {}
        return {
            "current": prices[-1],
            "mean": mean(prices),
            "median": median(prices),
            "std_dev": std_dev(prices),
            "min": min(prices),
            "max": max(prices),
            "p10": percentile(prices, 10),
            "p25": percentile(prices, 25),
            "p75": percentile(prices, 75),
            "p90": percentile(prices, 90),
            "samples": len(prices),
        }

    def get_optimal_gas_price(self, chain: Chain, urgency: str = "standard") -> float:
        prices = self.get_gas_prices(chain)
        if not prices:
            return 0.0
        if urgency == "safe_low":
            return percentile(prices, 10)
        elif urgency == "standard":
            return median(prices)
        elif urgency == "fast":
            return percentile(prices, 80)
        elif urgency == "instant":
            return max(prices)
        return median(prices)

    def get_congestion_estimate(self, chain: Chain) -> str:
        prices = self.get_gas_prices(chain)
        if not prices:
            return "unknown"
        current = prices[-1]
        p25 = percentile(prices, 25) if len(prices) >= 4 else min(prices)
        p75 = percentile(prices, 75) if len(prices) >= 4 else max(prices)
        if current <= p25:
            return "low"
        elif current >= p75:
            return "high"
        return "moderate"

    def get_hourly_average(self, chain: Chain) -> Dict[int, float]:
        key = chain.value
        history = self._gas_history.get(key, [])
        if not history:
            return {}
        hourly: Dict[int, List[float]] = {}
        for ts, price in history:
            h = ts.hour
            if h not in hourly:
                hourly[h] = []
            hourly[h].append(price)
        return {h: mean(prices) for h, prices in hourly.items()}

    def reset(self, chain: Optional[Chain] = None) -> None:
        if chain:
            self._gas_history.pop(chain.value, None)
            self._base_fee_history.pop(chain.value, None)
        else:
            self._gas_history.clear()
            self._base_fee_history.clear()
