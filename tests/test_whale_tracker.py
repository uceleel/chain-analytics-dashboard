"""Tests for analyzers.whale_tracker module."""
import pytest
from datetime import datetime

from core.models import Chain, Severity, Transaction, WhaleAlert
from analyzers.whale_tracker import WhaleTracker, KNOWN_EXCHANGES


@pytest.fixture
def tracker():
    return WhaleTracker(eth_threshold=100.0, bsc_threshold=500.0, polygon_threshold=10000.0)


@pytest.fixture
def whale_tx():
    return Transaction(
        hash="0x" + "aa" * 32,
        from_address="0x" + "11" * 20,
        to_address="0x" + "22" * 20,
        value=200,  # 200 ETH above threshold
        gas=21000, gas_price=20, gas_used=21000,
        block_number=1, timestamp=1700000000,
        chain=Chain.ETHEREUM,
    )


@pytest.fixture
def exchange_deposit_tx():
    return Transaction(
        hash="0x" + "bb" * 32,
        from_address="0x" + "ee" * 20,
        to_address="0x28c6c06298d514db089934071355e5743bf21d60",  # Binance
        value=500,
        gas=21000, gas_price=20, gas_used=21000,
        block_number=1, timestamp=1700000000,
        chain=Chain.ETHEREUM,
    )


class TestWhaleTrackerInit:
    def test_default_init(self):
        t = WhaleTracker()
        assert t.thresholds[Chain.ETHEREUM] == 100.0
        assert t.thresholds[Chain.BSC] == 500.0

    def test_custom_init(self, tracker):
        assert tracker.thresholds[Chain.POLYGON] == 10000.0


class TestThreshold:
    def test_get_threshold(self, tracker):
        assert tracker.get_threshold(Chain.ETHEREUM) == 100.0
        assert tracker.get_threshold(Chain.BSC) == 500.0

    def test_set_threshold(self, tracker):
        tracker.set_threshold(Chain.ETHEREUM, 200.0)
        assert tracker.get_threshold(Chain.ETHEREUM) == 200.0

    def test_default_threshold_unknown(self, tracker):
        # For chains without explicit threshold, default 100.0 is used
        assert tracker.get_threshold(Chain.ARBITRUM) == 100.0


class TestAddressTracking:
    def test_track_address(self, tracker):
        tracker.track_address("0xABC", label="Whale1")
        assert "0xabc" in tracker.get_tracked_addresses()

    def test_untrack_address(self, tracker):
        tracker.track_address("0xABC")
        tracker.untrack_address("0xABC")
        assert "0xabc" not in tracker.get_tracked_addresses()

    def test_tracked_addresses_copy(self, tracker):
        tracker.track_address("0xABC")
        addrs = tracker.get_tracked_addresses()
        addrs.add("0xDEF")
        assert "0xdef" not in tracker.get_tracked_addresses()


class TestProcessTransactions:
    def test_whale_alert(self, tracker, whale_tx):
        alerts = tracker.process_transactions([whale_tx])
        assert len(alerts) == 1
        assert isinstance(alerts[0], WhaleAlert)

    def test_no_alert_small_tx(self, tracker):
        tx = Transaction(
            hash="0x1", from_address="0xa", to_address="0xb",
            value=10, gas=21000, gas_price=20, gas_used=21000,
            block_number=1, timestamp=100,
        )
        alerts = tracker.process_transactions([tx])
        assert len(alerts) == 0

    def test_tracked_address_alert(self, tracker):
        tracker.track_address("0xtracked")
        tx = Transaction(
            hash="0x1", from_address="0xtracked", to_address="0xb",
            value=1, gas=21000, gas_price=20, gas_used=21000,
            block_number=1, timestamp=100,
        )
        alerts = tracker.process_transactions([tx])
        assert len(alerts) == 1


class TestExchangeDetection:
    def test_exchange_deposit(self, tracker, exchange_deposit_tx):
        alerts = tracker.process_transactions([exchange_deposit_tx])
        assert len(alerts) == 1
        assert alerts[0].direction == "deposit"
        assert alerts[0].is_exchange is True

    def test_exchange_withdrawal(self, tracker):
        tx = Transaction(
            hash="0x1",
            from_address="0x28c6c06298d514db089934071355e5743bf21d60",  # Binance
            to_address="0x" + "aa" * 20,
            value=500,
            gas=21000, gas_price=20, gas_used=21000,
            block_number=1, timestamp=100,
            chain=Chain.ETHEREUM,
        )
        alerts = tracker.process_transactions([tx])
        assert len(alerts) == 1
        assert alerts[0].direction == "withdrawal"


class TestSeverity:
    def test_severity_low(self, tracker):
        tx = Transaction(
            hash="0x1", from_address="0xa", to_address="0xb",
            value=100, gas=21000, gas_price=20, gas_used=21000,
            block_number=1, timestamp=100, chain=Chain.ETHEREUM,
        )
        alerts = tracker.process_transactions([tx])
        assert alerts[0].severity == Severity.LOW

    def test_severity_critical(self, tracker):
        tx = Transaction(
            hash="0x1", from_address="0xa", to_address="0xb",
            value=10000, gas=21000, gas_price=20, gas_used=21000,
            block_number=1, timestamp=100, chain=Chain.ETHEREUM,
        )
        alerts = tracker.process_transactions([tx])
        assert alerts[0].severity == Severity.CRITICAL


class TestGetAlerts:
    def test_get_alerts(self, tracker, whale_tx):
        tracker.process_transactions([whale_tx])
        alerts = tracker.get_alerts()
        assert len(alerts) == 1

    def test_get_alerts_by_chain(self, tracker, whale_tx):
        tracker.process_transactions([whale_tx])
        assert len(tracker.get_alerts(chain=Chain.BSC)) == 0
        assert len(tracker.get_alerts(chain=Chain.ETHEREUM)) == 1

    def test_get_alerts_by_severity(self, tracker, whale_tx):
        tracker.process_transactions([whale_tx])
        assert len(tracker.get_alerts(severity=Severity.LOW)) == 1


class TestAddressHistory:
    def test_address_history(self, tracker, whale_tx):
        tracker.process_transactions([whale_tx])
        history = tracker.get_address_history(whale_tx.from_address)
        assert len(history) >= 1


class TestWhaleSummary:
    def test_summary(self, tracker, whale_tx):
        tracker.process_transactions([whale_tx])
        summary = tracker.get_whale_summary()
        assert summary["total_alerts"] == 1
        assert summary["total_value"] == 200

    def test_summary_empty(self, tracker):
        summary = tracker.get_whale_summary()
        assert summary["total_alerts"] == 0


class TestActiveWhales:
    def test_no_active_whales(self, tracker, whale_tx):
        tracker.process_transactions([whale_tx])
        whales = tracker.get_active_whales(min_alerts=3)
        assert len(whales) == 0


class TestReset:
    def test_reset(self, tracker, whale_tx):
        tracker.process_transactions([whale_tx])
        tracker.reset()
        assert len(tracker.get_alerts()) == 0
