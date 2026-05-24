"""Tests for agents.pattern_detector module."""
import pytest
from unittest.mock import MagicMock

from core.config import AppConfig
from core.models import AgentStatus, Chain, PatternType, Severity, Transaction, TransactionPattern
from core.exceptions import PatternDetectionError
from agents.pattern_detector import PatternDetectorAgent
from analyzers.transaction_analyzer import TransactionAnalyzer


@pytest.fixture
def mock_analyzer():
    a = MagicMock(spec=TransactionAnalyzer)
    a.analyze_transactions.return_value = []
    return a


@pytest.fixture
def detector(app_config, mock_analyzer, mock_database):
    return PatternDetectorAgent(
        config=app_config,
        analyzer=mock_analyzer,
        database=mock_database,
    )


@pytest.fixture
def detector_no_db(app_config, mock_analyzer):
    return PatternDetectorAgent(
        config=app_config,
        analyzer=mock_analyzer,
        database=None,
    )


class TestPatternDetectorInit:
    def test_init(self, detector):
        assert detector._status == AgentStatus.IDLE
        assert len(detector._detected_patterns) == 0
        assert detector._scan_count == 0


class TestRun:
    def test_run_success(self, detector, mock_analyzer):
        mock_analyzer.analyze_transactions.return_value = []
        result = detector.run([MagicMock()])
        assert "patterns_detected" in result
        assert detector._status == AgentStatus.COMPLETED

    def test_run_with_patterns(self, detector, mock_analyzer):
        pattern = TransactionPattern(
            pattern_type=PatternType.WHALE_MOVEMENT,
            severity=Severity.HIGH,
            total_value=500,
        )
        mock_analyzer.analyze_transactions.return_value = [pattern]
        result = detector.run([MagicMock()])
        assert result["patterns_detected"] == 1
        assert result["critical_count"] == 1

    def test_run_error(self, detector, mock_analyzer):
        mock_analyzer.analyze_transactions.side_effect = Exception("fail")
        # Agent catches errors internally in process(), returns empty list
        result = detector.run([MagicMock()])
        assert result["patterns_detected"] == 0


class TestProcess:
    def test_process_empty(self, detector):
        patterns = detector.process([])
        assert patterns == []

    def test_process_with_chain(self, detector, mock_analyzer):
        pattern = TransactionPattern(pattern_type=PatternType.WASH_TRADING)
        mock_analyzer.analyze_transactions.return_value = [pattern]
        patterns = detector.process([MagicMock()], chain=Chain.BSC)
        assert patterns[0].chain == Chain.BSC

    def test_process_saves_to_db(self, detector, mock_analyzer, mock_database):
        pattern = TransactionPattern(pattern_type=PatternType.MEV)
        mock_analyzer.analyze_transactions.return_value = [pattern]
        detector.process([MagicMock()])
        mock_database.save_pattern.assert_called_once()

    def test_process_no_db(self, detector_no_db, mock_analyzer):
        pattern = TransactionPattern(pattern_type=PatternType.MEV)
        mock_analyzer.analyze_transactions.return_value = [pattern]
        detector_no_db.process([MagicMock()])
        assert len(detector_no_db._detected_patterns) == 1


class TestStatus:
    def test_status(self, detector):
        status = detector.status()
        assert status["agent"] == "pattern_detector"
        assert status["status"] == "idle"
        assert status["total_patterns"] == 0
        assert status["scan_count"] == 0


class TestGetPatterns:
    def test_get_patterns_empty(self, detector):
        assert detector.get_patterns() == []

    def test_get_patterns_filtered(self, detector):
        detector._detected_patterns = [
            TransactionPattern(pattern_type=PatternType.WHALE_MOVEMENT, chain=Chain.ETHEREUM),
            TransactionPattern(pattern_type=PatternType.WASH_TRADING, chain=Chain.BSC),
        ]
        result = detector.get_patterns(pattern_type=PatternType.WHALE_MOVEMENT)
        assert len(result) == 1
        result = detector.get_patterns(chain=Chain.BSC)
        assert len(result) == 1


class TestCriticalPatterns:
    def test_get_critical(self, detector):
        detector._detected_patterns = [
            TransactionPattern(severity=Severity.HIGH),
            TransactionPattern(severity=Severity.LOW),
            TransactionPattern(severity=Severity.CRITICAL),
        ]
        assert len(detector.get_critical_patterns()) == 2


class TestFilterMethods:
    def test_whale_movements(self, detector):
        detector._detected_patterns = [
            TransactionPattern(pattern_type=PatternType.WHALE_MOVEMENT),
            TransactionPattern(pattern_type=PatternType.MEV),
        ]
        assert len(detector.get_whale_movements()) == 1

    def test_wash_trading_alerts(self, detector):
        detector._detected_patterns = [
            TransactionPattern(pattern_type=PatternType.WASH_TRADING),
        ]
        assert len(detector.get_wash_trading_alerts()) == 1

    def test_mev_alerts(self, detector):
        detector._detected_patterns = [
            TransactionPattern(pattern_type=PatternType.MEV),
        ]
        assert len(detector.get_mev_alerts()) == 1


class TestSummary:
    def test_summary(self, detector):
        detector._detected_patterns = [
            TransactionPattern(
                pattern_type=PatternType.WHALE_MOVEMENT,
                severity=Severity.HIGH,
                total_value=500,
                addresses=["0xa", "0xb"],
                transactions=["0x1"],
            ),
        ]
        summary = detector.get_summary()
        assert summary["total_patterns"] == 1
        assert summary["total_value_affected"] == 500


class TestReset:
    def test_reset(self, detector):
        detector._detected_patterns = [TransactionPattern()]
        detector._scan_count = 5
        detector.reset()
        assert len(detector._detected_patterns) == 0
        assert detector._scan_count == 0
        assert detector._status == AgentStatus.IDLE


class TestCountPatternTypes:
    def test_count(self, detector):
        patterns = [
            TransactionPattern(pattern_type=PatternType.WHALE_MOVEMENT),
            TransactionPattern(pattern_type=PatternType.WHALE_MOVEMENT),
            TransactionPattern(pattern_type=PatternType.MEV),
        ]
        counts = detector._count_pattern_types(patterns)
        assert counts["whale_movement"] == 2
        assert counts["mev"] == 1
