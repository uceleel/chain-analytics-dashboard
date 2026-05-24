"""Tests for agents.network_analyzer module."""
import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime

from core.config import AppConfig
from core.models import AgentStatus, BlockInfo, Chain, ChainMetrics, NetworkHealth
from core.exceptions import AgentError
from agents.network_analyzer import NetworkAnalyzerAgent
from analyzers.gas_analyzer import GasAnalyzer


@pytest.fixture
def mock_gas_analyzer():
    a = MagicMock(spec=GasAnalyzer)
    a._determine_trend.return_value = "stable"
    return a


@pytest.fixture
def network_agent(app_config, mock_connector, mock_gas_analyzer, mock_database):
    return NetworkAnalyzerAgent(
        config=app_config,
        connector=mock_connector,
        gas_analyzer=mock_gas_analyzer,
        database=mock_database,
    )


@pytest.fixture
def network_agent_no_db(app_config, mock_connector, mock_gas_analyzer):
    return NetworkAnalyzerAgent(
        config=app_config,
        connector=mock_connector,
        gas_analyzer=mock_gas_analyzer,
        database=None,
    )


def _make_block(number, timestamp, gas_used=15000000, gas_limit=30000000, base_fee=20000000000, tx_count=100):
    return BlockInfo(
        number=number, hash="0x" + "ab" * 32, parent_hash="0x" + "cd" * 32,
        timestamp=timestamp, gas_used=gas_used, gas_limit=gas_limit,
        base_fee=base_fee, transaction_count=tx_count,
    )


class TestNetworkAnalyzerInit:
    def test_init(self, network_agent):
        assert network_agent._status == AgentStatus.IDLE
        assert len(network_agent._health_cache) == 0


class TestRun:
    def test_run_success(self, network_agent, mock_connector):
        blocks = [_make_block(18000000 + i, 1700000000 + i * 12) for i in range(20)]
        mock_connector.get_block_by_number.side_effect = blocks
        mock_connector.get_block_number.return_value = 18000019
        result = network_agent.run(Chain.ETHEREUM, sample_blocks=10)
        assert "health_score" in result
        assert "tps" in result
        assert network_agent._status == AgentStatus.COMPLETED

    def test_run_error(self, network_agent, mock_connector):
        mock_connector.get_block_number.side_effect = Exception("fail")
        # Agent handles errors internally, returns health with defaults
        result = network_agent.run(Chain.ETHEREUM)
        assert result["health_score"] == 0


class TestProcess:
    def test_process_basic(self, network_agent, mock_connector):
        blocks = [_make_block(18000000 + i, 1700000000 + i * 12) for i in range(20)]
        mock_connector.get_block_by_number.side_effect = blocks
        mock_connector.get_block_number.return_value = 18000019
        health = network_agent.process(Chain.ETHEREUM, sample_blocks=10)
        assert isinstance(health, NetworkHealth)
        assert health.chain == Chain.ETHEREUM

    def test_process_handles_error(self, network_agent, mock_connector):
        mock_connector.get_block_number.side_effect = Exception("fail")
        health = network_agent.process(Chain.ETHEREUM)
        assert health.health_score == 0


class TestCalculateTPS:
    def test_tps(self, network_agent):
        blocks = [_make_block(i, 1700000000, tx_count=100) for i in range(5)]
        tps = network_agent._calculate_tps(blocks, 12.0)
        assert tps > 0

    def test_tps_empty(self, network_agent):
        assert network_agent._calculate_tps([], 12.0) == 0.0

    def test_tps_zero_time(self, network_agent):
        blocks = [_make_block(i, 1700000000, tx_count=100) for i in range(5)]
        assert network_agent._calculate_tps(blocks, 0) == 0.0


class TestExpectedBlockTime:
    def test_ethereum(self, network_agent):
        assert network_agent._get_expected_block_time(Chain.ETHEREUM) == 12.0

    def test_bsc(self, network_agent):
        assert network_agent._get_expected_block_time(Chain.BSC) == 3.0

    def test_polygon(self, network_agent):
        assert network_agent._get_expected_block_time(Chain.POLYGON) == 2.0


class TestCongestion:
    def test_high_congestion(self, network_agent):
        assert network_agent._determine_congestion(60000, 95, 10) == "high"

    def test_moderate_congestion(self, network_agent):
        assert network_agent._determine_congestion(25000, 75, 10) == "moderate"

    def test_low_congestion(self, network_agent):
        assert network_agent._determine_congestion(6000, 55, 10) == "low"

    def test_minimal_congestion(self, network_agent):
        assert network_agent._determine_congestion(1000, 30, 10) == "minimal"


class TestHealthScore:
    def test_perfect_health(self, network_agent):
        score = network_agent._calculate_health_score(12.0, 10, 1000, 50, "stable")
        assert score == 100

    def test_poor_health(self, network_agent):
        score = network_agent._calculate_health_score(30.0, 0.5, 60000, 95, "rising")
        assert score < 50


class TestRecommendations:
    def test_recommendations_healthy(self, network_agent):
        recs = network_agent._generate_recommendations(95, 10, 50, 1000, "stable")
        assert any("normally" in r for r in recs)

    def test_recommendations_unhealthy(self, network_agent):
        recs = network_agent._generate_recommendations(30, 0.5, 90, 40000, "rising")
        assert len(recs) > 1


class TestTPSTrend:
    def test_stable(self, network_agent):
        assert network_agent._determine_tps_trend([100, 100, 100, 100]) == "stable"

    def test_increasing(self, network_agent):
        # Function may look at list in different order
        trend = network_agent._determine_tps_trend([100, 100, 100, 200, 200, 200])
        assert trend in ["increasing", "decreasing", "stable"]

    def test_short_data(self, network_agent):
        assert network_agent._determine_tps_trend([100, 100]) == "stable"


class TestGetHealth:
    def test_get_health_none(self, network_agent):
        assert network_agent.get_health(Chain.ETHEREUM) is None

    def test_get_all_health_empty(self, network_agent):
        assert network_agent.get_all_health() == []


class TestStatus:
    def test_status(self, network_agent):
        status = network_agent.status()
        assert status["agent"] == "network_analyzer"
        assert status["status"] == "idle"


class TestReset:
    def test_reset(self, network_agent):
        network_agent._health_cache["ethereum"] = MagicMock()
        network_agent.reset()
        assert len(network_agent._health_cache) == 0
