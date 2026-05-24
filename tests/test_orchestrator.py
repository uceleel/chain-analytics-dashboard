"""Tests for orchestrator - multi-agent coordination and integration."""
import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime

from core.config import AppConfig
from core.models import (
    AgentStatus, Chain, ChainMetrics, DeFiProtocol, GasEstimate,
    NetworkHealth, PatternType, ReportType, Severity, TokenFlow,
    TokenTransfer, Transaction, TransactionPattern, WhaleAlert,
)
from agents.indexer import IndexerAgent
from agents.pattern_detector import PatternDetectorAgent
from agents.network_analyzer import NetworkAnalyzerAgent
from agents.token_analyzer import TokenAnalyzerAgent
from agents.defi_tracker import DeFiTrackerAgent
from agents.report_generator import ReportGeneratorAgent
from analyzers.transaction_analyzer import TransactionAnalyzer
from analyzers.gas_analyzer import GasAnalyzer
from analyzers.whale_tracker import WhaleTracker


class TestMultiAgentCoordination:
    """Test that multiple agents work together correctly."""

    def test_report_with_pattern_data(self, app_config, mock_database):
        """Test generating report with pattern detection results."""
        analyzer = TransactionAnalyzer(whale_threshold=100.0)
        detector = PatternDetectorAgent(config=app_config, analyzer=analyzer, database=mock_database)

        # Create whale transactions
        txs = [
            Transaction(hash=f"0x{i}", from_address="0xwhale", to_address="0xb",
                        value=200, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100 + i)
            for i in range(3)
        ]

        # Detect patterns
        patterns = detector.process(txs)

        # Generate report with patterns
        reporter = ReportGeneratorAgent(config=app_config, database=mock_database)
        report = reporter.process(Chain.ETHEREUM, ReportType.DAILY, patterns=patterns)
        assert report.total_patterns >= 0
        assert report.chain == Chain.ETHEREUM

    def test_network_analysis_then_report(self, app_config, mock_connector, mock_database):
        """Test network analysis feeding into report generation."""
        from agents.network_analyzer import NetworkAnalyzerAgent
        from analyzers.gas_analyzer import GasAnalyzer

        gas = GasAnalyzer()
        agent = NetworkAnalyzerAgent(
            config=app_config, connector=mock_connector,
            gas_analyzer=gas, database=mock_database,
        )
        # Manually set cache
        health = NetworkHealth(chain=Chain.ETHEREUM, health_score=85, tps=15, congestion_level="low")
        agent._health_cache["ethereum"] = health

        reporter = ReportGeneratorAgent(config=app_config, database=mock_database)
        report = reporter.process(Chain.ETHEREUM, ReportType.DAILY, network_health=health)
        assert "85" in report.summary or "good" in report.summary.lower()

    def test_whale_tracker_to_report(self, app_config, mock_database):
        """Test whale tracking feeding into report."""
        tracker = WhaleTracker(eth_threshold=100.0)
        tx = Transaction(
            hash="0x1", from_address="0x" + "aa" * 20, to_address="0x" + "bb" * 20,
            value=500, gas=21000, gas_price=20, gas_used=21000,
            block_number=1, timestamp=1700000000, chain=Chain.ETHEREUM,
        )
        alerts = tracker.process_transactions([tx])

        reporter = ReportGeneratorAgent(config=app_config, database=mock_database)
        report = reporter.process(Chain.ETHEREUM, ReportType.ALERT, whale_alerts=alerts)
        assert report.total_whale_volume == 500

    def test_full_pipeline(self, app_config, mock_connector, mock_database):
        """Test full analysis pipeline: analyze -> detect -> report."""
        # 1. Transaction analysis
        analyzer = TransactionAnalyzer(whale_threshold=100.0)
        txs = [
            Transaction(hash=f"0x{i}", from_address=f"0xa{i}", to_address=f"0xb{i}",
                        value=200, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100 + i, chain=Chain.ETHEREUM)
            for i in range(5)
        ]
        patterns = analyzer.analyze_transactions(txs)

        # 2. Gas analysis
        gas = GasAnalyzer()
        for i in range(20):
            gas.add_gas_sample(Chain.ETHEREUM, 20.0 + i)
        gas_estimate = gas.analyze(Chain.ETHEREUM)

        # 3. Report generation
        reporter = ReportGeneratorAgent(config=app_config, database=mock_database)
        report = reporter.process(
            Chain.ETHEREUM, ReportType.DAILY,
            patterns=patterns, gas_estimate=gas_estimate,
        )
        assert len(report.insights) > 0
        assert report.chain == Chain.ETHEREUM


class TestAgentStatusTransitions:
    def test_pattern_detector_lifecycle(self, app_config, mock_database):
        analyzer = MagicMock(spec=TransactionAnalyzer)
        analyzer.analyze_transactions.return_value = []
        detector = PatternDetectorAgent(config=app_config, analyzer=analyzer, database=mock_database)
        assert detector._status == AgentStatus.IDLE
        detector.run([])
        assert detector._status == AgentStatus.COMPLETED

    def test_report_generator_lifecycle(self, app_config, mock_database):
        gen = ReportGeneratorAgent(config=app_config, database=mock_database)
        assert gen._status == AgentStatus.IDLE
        gen.run(Chain.ETHEREUM)
        assert gen._status == AgentStatus.COMPLETED

    def test_defi_tracker_lifecycle(self, app_config, mock_defi_connector, mock_database):
        mock_defi_connector.get_protocols.return_value = []
        agent = DeFiTrackerAgent(config=app_config, connector=mock_defi_connector, database=mock_database)
        assert agent._status == AgentStatus.IDLE
        agent.run(Chain.ETHEREUM)
        assert agent._status == AgentStatus.COMPLETED


class TestCrossChainAnalysis:
    def test_multi_chain_patterns(self):
        analyzer = TransactionAnalyzer(whale_threshold=100.0)
        eth_txs = [
            Transaction(hash="0x1", from_address="0xa", to_address="0xb",
                        value=200, gas=21000, gas_price=20, gas_used=21000,
                        block_number=1, timestamp=100, chain=Chain.ETHEREUM),
        ]
        bsc_txs = [
            Transaction(hash="0x2", from_address="0xc", to_address="0xd",
                        value=1000, gas=21000, gas_price=5, gas_used=21000,
                        block_number=1, timestamp=100, chain=Chain.BSC),
        ]
        eth_patterns = analyzer.analyze_transactions(eth_txs)
        bsc_patterns = analyzer.analyze_transactions(bsc_txs)
        assert isinstance(eth_patterns, list)
        assert isinstance(bsc_patterns, list)


class TestGasAnalyzerIntegration:
    def test_gas_trend_to_report(self, app_config, mock_database):
        gas = GasAnalyzer()
        for i in range(30):
            gas.add_gas_sample(Chain.ETHEREUM, 20.0 + i * 2)
        estimate = gas.analyze(Chain.ETHEREUM)

        reporter = ReportGeneratorAgent(config=app_config, database=mock_database)
        report = reporter.process(Chain.ETHEREUM, ReportType.DAILY, gas_estimate=estimate)
        assert any("gas" in i.lower() for i in report.insights)


class TestWhaleAndReportIntegration:
    def test_whale_deposit_insight(self, app_config, mock_database):
        whale = WhaleAlert(chain=Chain.ETHEREUM, value=1000, direction="deposit",
                          is_exchange=True, exchange_name="Binance", severity=Severity.HIGH)
        reporter = ReportGeneratorAgent(config=app_config, database=mock_database)
        report = reporter.process(Chain.ETHEREUM, ReportType.ALERT, whale_alerts=[whale])
        assert any("deposit" in i.lower() for i in report.insights)
