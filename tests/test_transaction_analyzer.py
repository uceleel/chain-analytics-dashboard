"""Tests for analyzers.transaction_analyzer module."""
import pytest
from unittest.mock import MagicMock

from core.models import Chain, PatternType, Severity, Transaction
from analyzers.transaction_analyzer import TransactionAnalyzer


@pytest.fixture
def analyzer():
    return TransactionAnalyzer(whale_threshold=100.0, wash_trade_window=300)


class TestTransactionAnalyzerInit:
    def test_default_init(self):
        a = TransactionAnalyzer()
        assert a.whale_threshold == 100.0
        assert a.wash_trade_window == 300

    def test_custom_init(self):
        a = TransactionAnalyzer(whale_threshold=500, wash_trade_window=600)
        assert a.whale_threshold == 500
        assert a.wash_trade_window == 600


class TestWhaleDetection:
    def test_detect_whale(self, analyzer):
        txs = [
            Transaction(hash="0x1", from_address="0xaaa", to_address="0xbbb",
                        value=200, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100),
        ]
        patterns = analyzer.detect_whale_movements(txs)
        assert len(patterns) > 0
        assert patterns[0].pattern_type == PatternType.WHALE_MOVEMENT

    def test_no_whale(self, analyzer):
        txs = [
            Transaction(hash="0x1", from_address="0xaaa", to_address="0xbbb",
                        value=10, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100),
        ]
        patterns = analyzer.detect_whale_movements(txs)
        assert len(patterns) == 0

    def test_whale_severity_critical(self, analyzer):
        txs = [
            Transaction(hash=f"0x{i}", from_address="0xaaa", to_address="0xbbb",
                        value=2000, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100)
            for i in range(5)
        ]
        patterns = analyzer.detect_whale_movements(txs)
        critical = [p for p in patterns if p.severity == Severity.CRITICAL]
        assert len(critical) > 0

    def test_whale_inflow(self, analyzer):
        txs = [
            Transaction(hash=f"0x{i}", from_address=f"0xsender{i}", to_address="0xreceiver",
                        value=200, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100)
            for i in range(3)
        ]
        patterns = analyzer.detect_whale_movements(txs)
        inflow = [p for p in patterns if p.metadata.get("direction") == "inflow"]
        assert len(inflow) > 0


class TestWashTradingDetection:
    def test_detect_wash_trading(self, analyzer):
        # 3 identical value transfers between same pair within time window
        txs = [
            Transaction(hash=f"0x{i}", from_address="0xaaa", to_address="0xbbb",
                        value=50.0, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100 + i)
            for i in range(3)
        ]
        patterns = analyzer.detect_wash_trading(txs)
        assert len(patterns) > 0
        assert patterns[0].pattern_type == PatternType.WASH_TRADING

    def test_no_wash_trading(self, analyzer):
        txs = [
            Transaction(hash="0x1", from_address="0xaaa", to_address="0xbbb",
                        value=50, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100),
            Transaction(hash="0x2", from_address="0xccc", to_address="0xddd",
                        value=50, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100),
        ]
        patterns = analyzer.detect_wash_trading(txs)
        assert len(patterns) == 0


class TestMEVDetection:
    def test_detect_mev(self, analyzer):
        # Create a sandwich pattern
        txs = [
            Transaction(hash="0x1", from_address="0xattacker", to_address="0xdex",
                        value=10, gas=21000, gas_price=100, gas_used=21000,
                        block_number=1, timestamp=100, method_id="0x38ed1739",
                        transaction_index=0),
            Transaction(hash="0x2", from_address="0xvictim", to_address="0xdex",
                        value=5, gas=21000, gas_price=50, gas_used=21000,
                        block_number=1, timestamp=100, method_id="0x12345678",
                        transaction_index=1),
            Transaction(hash="0x3", from_address="0xdex", to_address="0xattacker",
                        value=12, gas=21000, gas_price=100, gas_used=21000,
                        block_number=1, timestamp=100, method_id="0x38ed1739",
                        transaction_index=2),
        ]
        patterns = analyzer.detect_mev(txs)
        assert len(patterns) > 0

    def test_no_mev(self, analyzer):
        txs = [
            Transaction(hash="0x1", from_address="0xaaa", to_address="0xbbb",
                        value=1, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100, transaction_index=0),
        ]
        patterns = analyzer.detect_mev(txs)
        assert len(patterns) == 0


class TestFlashLoanDetection:
    def test_detect_flash_loan(self, analyzer):
        txs = [
            Transaction(hash="0x1", from_address="0xaaa", to_address="0xbbb",
                        value=1000, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100, method_id="0xab9c4b5d"),
        ]
        patterns = analyzer.detect_flash_loans(txs)
        assert len(patterns) == 1
        assert patterns[0].pattern_type == PatternType.FLASH_LOAN

    def test_no_flash_loan(self, analyzer):
        txs = [
            Transaction(hash="0x1", from_address="0xaaa", to_address="0xbbb",
                        value=1000, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100, method_id="0x12345678"),
        ]
        patterns = analyzer.detect_flash_loans(txs)
        assert len(patterns) == 0


class TestTokenDumpDetection:
    def test_detect_dump(self, analyzer):
        txs = [
            Transaction(hash=f"0x{i}", from_address="0xdumper", to_address=f"0xbuyer{i}",
                        value=200, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100 + i)
            for i in range(6)
        ]
        patterns = analyzer.detect_token_dumps(txs)
        assert len(patterns) > 0
        assert patterns[0].pattern_type == PatternType.TOKEN_DUMP

    def test_no_dump(self, analyzer):
        txs = [
            Transaction(hash="0x1", from_address="0xaaa", to_address="0xbbb",
                        value=0.001, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100),
        ]
        patterns = analyzer.detect_token_dumps(txs)
        assert len(patterns) == 0


class TestAccumulationDetection:
    def test_detect_accumulation(self, analyzer):
        txs = [
            Transaction(hash=f"0x{i}", from_address=f"0xsender{i}", to_address="0xaccumulator",
                        value=200, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100 + i)
            for i in range(12)
        ]
        patterns = analyzer.detect_accumulation(txs)
        assert len(patterns) > 0
        assert patterns[0].pattern_type == PatternType.ACCUMULATION


class TestArbitrageDetection:
    def test_detect_arbitrage(self, analyzer):
        # Two swap txs from same sender in same block
        txs = [
            Transaction(hash="0x1", from_address="0xarb", to_address="0xdex1",
                        value=10, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100, method_id="0x38ed1739",
                        transaction_index=0),
            Transaction(hash="0x2", from_address="0xarb", to_address="0xdex2",
                        value=5, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100, method_id="0x7ff36ab5",
                        transaction_index=1),
        ]
        patterns = analyzer.detect_arbitrage(txs)
        assert len(patterns) > 0
        assert patterns[0].pattern_type == PatternType.ARBITRAGE


class TestAnalyzeTransactions:
    def test_full_analysis(self, analyzer, sample_transactions):
        patterns = analyzer.analyze_transactions(sample_transactions)
        assert isinstance(patterns, list)

    def test_empty(self, analyzer):
        patterns = analyzer.analyze_transactions([])
        assert patterns == []


class TestUtilityMethods:
    def test_address_frequency(self, analyzer, sample_transactions):
        freq = analyzer.get_address_frequency(sample_transactions)
        assert isinstance(freq, dict)
        assert len(freq) > 0

    def test_method_distribution(self, analyzer, sample_transactions):
        dist = analyzer.get_method_distribution(sample_transactions)
        assert isinstance(dist, dict)

    def test_value_distribution(self, analyzer, sample_transactions):
        dist = analyzer.get_value_distribution(sample_transactions)
        assert isinstance(dist, dict)
        assert "100+" in dist
