"""Tests for analyzers.gas_analyzer module."""
import pytest
from datetime import datetime, timedelta

from core.models import Chain, GasEstimate
from analyzers.gas_analyzer import GasAnalyzer


@pytest.fixture
def analyzer():
    return GasAnalyzer(history_size=50)


@pytest.fixture
def analyzer_with_data():
    a = GasAnalyzer(history_size=100)
    base_ts = datetime(2024, 1, 1)
    for i in range(30):
        a.add_gas_sample(Chain.ETHEREUM, 20.0 + i * 0.5, base_ts + timedelta(minutes=i))
        a.add_base_fee_sample(Chain.ETHEREUM, 15.0 + i * 0.3, base_ts + timedelta(minutes=i))
    return a


class TestGasAnalyzerInit:
    def test_default_init(self):
        a = GasAnalyzer()
        assert a.history_size == 100

    def test_custom_init(self, analyzer):
        assert analyzer.history_size == 50


class TestAddSamples:
    def test_add_gas_sample(self, analyzer):
        analyzer.add_gas_sample(Chain.ETHEREUM, 25.0)
        assert len(analyzer.get_gas_prices(Chain.ETHEREUM)) == 1

    def test_add_base_fee_sample(self, analyzer):
        analyzer.add_base_fee_sample(Chain.ETHEREUM, 18.0)
        assert len(analyzer.get_base_fees(Chain.ETHEREUM)) == 1

    def test_history_size_limit(self):
        a = GasAnalyzer(history_size=5)
        for i in range(10):
            a.add_gas_sample(Chain.ETHEREUM, float(i))
        assert len(a.get_gas_prices(Chain.ETHEREUM)) == 5

    def test_add_with_timestamp(self, analyzer):
        ts = datetime(2024, 1, 1)
        analyzer.add_gas_sample(Chain.ETHEREUM, 30.0, ts)
        timestamps = analyzer.get_timestamps(Chain.ETHEREUM)
        assert timestamps[0] == ts


class TestGetPrices:
    def test_get_gas_prices(self, analyzer_with_data):
        prices = analyzer_with_data.get_gas_prices(Chain.ETHEREUM)
        assert len(prices) == 30

    def test_get_base_fees(self, analyzer_with_data):
        fees = analyzer_with_data.get_base_fees(Chain.ETHEREUM)
        assert len(fees) == 30

    def test_empty_prices(self, analyzer):
        assert analyzer.get_gas_prices(Chain.BSC) == []


class TestAnalyze:
    def test_analyze_basic(self, analyzer_with_data):
        result = analyzer_with_data.analyze(Chain.ETHEREUM)
        assert isinstance(result, GasEstimate)
        assert result.chain == Chain.ETHEREUM
        assert result.safe_low > 0
        assert result.standard > 0
        assert result.fast > 0

    def test_analyze_empty(self, analyzer):
        result = analyzer.analyze(Chain.ETHEREUM)
        assert isinstance(result, GasEstimate)
        assert result.safe_low == 0.0

    def test_analyze_trend(self, analyzer_with_data):
        result = analyzer_with_data.analyze(Chain.ETHEREUM)
        assert result.trend in ("rising", "falling", "stable")


class TestTrendDetection:
    def test_stable(self, analyzer):
        for i in range(15):
            analyzer.add_gas_sample(Chain.ETHEREUM, 20.0)
        trend = analyzer._determine_trend(analyzer.get_gas_prices(Chain.ETHEREUM))
        assert trend == "stable"

    def test_rising(self, analyzer):
        for i in range(20):
            analyzer.add_gas_sample(Chain.ETHEREUM, 10.0 + i * 5.0)
        trend = analyzer._determine_trend(analyzer.get_gas_prices(Chain.ETHEREUM))
        assert trend == "rising"

    def test_falling(self, analyzer):
        for i in range(20):
            analyzer.add_gas_sample(Chain.ETHEREUM, 100.0 - i * 5.0)
        trend = analyzer._determine_trend(analyzer.get_gas_prices(Chain.ETHEREUM))
        assert trend in ("falling", "stable")

    def test_short_data(self, analyzer):
        analyzer.add_gas_sample(Chain.ETHEREUM, 20.0)
        analyzer.add_gas_sample(Chain.ETHEREUM, 22.0)
        trend = analyzer._determine_trend(analyzer.get_gas_prices(Chain.ETHEREUM))
        assert trend == "stable"


class TestConfidence:
    def test_confidence(self, analyzer_with_data):
        result = analyzer_with_data.analyze(Chain.ETHEREUM)
        assert 0 <= result.confidence <= 1

    def test_confidence_few_samples(self, analyzer):
        analyzer.add_gas_sample(Chain.ETHEREUM, 20.0)
        analyzer.add_gas_sample(Chain.ETHEREUM, 22.0)
        conf = analyzer._calculate_confidence(analyzer.get_gas_prices(Chain.ETHEREUM))
        assert conf == 0.0  # < 3 samples


class TestGasSpikes:
    def test_detect_spikes(self, analyzer):
        # Normal data + spike
        for i in range(20):
            analyzer.add_gas_sample(Chain.ETHEREUM, 20.0)
        analyzer.add_gas_sample(Chain.ETHEREUM, 200.0)
        spikes = analyzer.detect_gas_spikes(Chain.ETHEREUM, threshold=2.0)
        assert len(spikes) >= 1

    def test_no_spikes(self, analyzer):
        for i in range(20):
            analyzer.add_gas_sample(Chain.ETHEREUM, 20.0)
        spikes = analyzer.detect_gas_spikes(Chain.ETHEREUM, threshold=3.0)
        assert len(spikes) == 0


class TestGasStatistics:
    def test_statistics(self, analyzer_with_data):
        stats = analyzer_with_data.get_gas_statistics(Chain.ETHEREUM)
        assert "current" in stats
        assert "mean" in stats
        assert "median" in stats
        assert "min" in stats
        assert "max" in stats

    def test_empty_statistics(self, analyzer):
        stats = analyzer.get_gas_statistics(Chain.ETHEREUM)
        assert stats == {}


class TestOptimalGas:
    def test_optimal_standard(self, analyzer_with_data):
        result = analyzer_with_data.get_optimal_gas_price(Chain.ETHEREUM, "standard")
        assert result > 0

    def test_optimal_safe_low(self, analyzer_with_data):
        result = analyzer_with_data.get_optimal_gas_price(Chain.ETHEREUM, "safe_low")
        assert result > 0

    def test_optimal_fast(self, analyzer_with_data):
        result = analyzer_with_data.get_optimal_gas_price(Chain.ETHEREUM, "fast")
        assert result > 0

    def test_optimal_instant(self, analyzer_with_data):
        result = analyzer_with_data.get_optimal_gas_price(Chain.ETHEREUM, "instant")
        assert result > 0

    def test_optimal_empty(self, analyzer):
        assert analyzer.get_optimal_gas_price(Chain.ETHEREUM) == 0.0


class TestCongestionEstimate:
    def test_congestion(self, analyzer_with_data):
        result = analyzer_with_data.get_congestion_estimate(Chain.ETHEREUM)
        assert result in ("low", "moderate", "high")

    def test_congestion_empty(self, analyzer):
        assert analyzer.get_congestion_estimate(Chain.ETHEREUM) == "unknown"


class TestHourlyAverage:
    def test_hourly(self, analyzer_with_data):
        result = analyzer_with_data.get_hourly_average(Chain.ETHEREUM)
        assert isinstance(result, dict)

    def test_hourly_empty(self, analyzer):
        assert analyzer.get_hourly_average(Chain.ETHEREUM) == {}


class TestReset:
    def test_reset_chain(self, analyzer_with_data):
        analyzer_with_data.reset(Chain.ETHEREUM)
        assert analyzer_with_data.get_gas_prices(Chain.ETHEREUM) == []

    def test_reset_all(self, analyzer_with_data):
        analyzer_with_data.reset()
        assert analyzer_with_data.get_gas_prices(Chain.ETHEREUM) == []
