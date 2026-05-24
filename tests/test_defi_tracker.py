"""Tests for agents.defi_tracker module."""
import pytest
from unittest.mock import MagicMock

from core.config import AppConfig
from core.models import AgentStatus, Chain, DeFiProtocol
from core.exceptions import AgentError
from agents.defi_tracker import DeFiTrackerAgent


@pytest.fixture
def defi_agent(app_config, mock_defi_connector, mock_database):
    return DeFiTrackerAgent(
        config=app_config,
        connector=mock_defi_connector,
        database=mock_database,
    )


@pytest.fixture
def defi_agent_no_db(app_config, mock_defi_connector):
    return DeFiTrackerAgent(
        config=app_config,
        connector=mock_defi_connector,
        database=None,
    )


def _make_protocols():
    return [
        DeFiProtocol(name="Uniswap", chain=Chain.ETHEREUM, protocol_type="Dex",
                     tvl=5000000, tvl_change_24h=2.5, volume_24h=1000000, apy=5),
        DeFiProtocol(name="Aave", chain=Chain.ETHEREUM, protocol_type="Lending",
                     tvl=10000000, tvl_change_24h=-1.0, volume_24h=500000, apy=8),
        DeFiProtocol(name="PancakeSwap", chain=Chain.BSC, protocol_type="Dex",
                     tvl=2000000, tvl_change_24h=5.0, volume_24h=300000, apy=12),
    ]


class TestDeFiTrackerInit:
    def test_init(self, defi_agent):
        assert defi_agent._status == AgentStatus.IDLE
        assert len(defi_agent._protocols) == 0


class TestRun:
    def test_run_success(self, defi_agent, mock_defi_connector):
        mock_defi_connector.get_protocols.return_value = _make_protocols()
        result = defi_agent.run(Chain.ETHEREUM)
        assert "protocols_tracked" in result
        assert "total_tvl" in result
        assert defi_agent._status == AgentStatus.COMPLETED

    def test_run_error(self, defi_agent, mock_defi_connector):
        mock_defi_connector.get_protocols.side_effect = Exception("fail")
        # Agent handles errors internally
        result = defi_agent.run(Chain.ETHEREUM)
        assert result["protocols_tracked"] == 0


class TestProcess:
    def test_process_with_chain(self, defi_agent, mock_defi_connector):
        mock_defi_connector.get_protocols.return_value = _make_protocols()
        protocols = defi_agent.process(Chain.ETHEREUM)
        assert len(protocols) == 2  # Uniswap and Aave

    def test_process_all(self, defi_agent, mock_defi_connector):
        mock_defi_connector.get_protocols.return_value = _make_protocols()
        protocols = defi_agent.process()
        assert len(protocols) == 3

    def test_process_error(self, defi_agent, mock_defi_connector):
        mock_defi_connector.get_protocols.side_effect = Exception("fail")
        protocols = defi_agent.process()
        assert protocols == []

    def test_process_saves_to_db(self, defi_agent, mock_defi_connector, mock_database):
        mock_defi_connector.get_protocols.return_value = _make_protocols()
        defi_agent.process(Chain.ETHEREUM)
        assert mock_database.save_defi_protocol.call_count == 2


class TestGetTVL:
    def test_get_tvl(self, defi_agent, mock_defi_connector):
        mock_defi_connector.get_tvl.return_value = 50000000.0
        tvl = defi_agent.get_tvl(Chain.ETHEREUM)
        assert tvl == 50000000.0

    def test_get_tvl_error(self, defi_agent, mock_defi_connector):
        mock_defi_connector.get_tvl.side_effect = Exception("fail")
        assert defi_agent.get_tvl() == 0.0

    def test_get_tvl_cached(self, defi_agent):
        defi_agent._tvl_cache["ethereum"] = 12345.0
        assert defi_agent.get_tvl(Chain.ETHEREUM) == 12345.0


class TestGetYields:
    def test_get_yields(self, defi_agent, mock_defi_connector):
        mock_defi_connector.get_yields.return_value = [
            {"tvlUsd": 1000000, "apy": 5.0},
            {"tvlUsd": 500000, "apy": 10.0},
        ]
        yields = defi_agent.get_yields(min_tvl=100000)
        assert len(yields) == 2

    def test_get_yields_filtered(self, defi_agent, mock_defi_connector):
        mock_defi_connector.get_yields.return_value = [
            {"tvlUsd": 1000000, "apy": 5.0},
            {"tvlUsd": 500000, "apy": 10.0},
        ]
        yields = defi_agent.get_yields(min_tvl=800000)
        assert len(yields) == 1

    def test_get_yields_error(self, defi_agent, mock_defi_connector):
        mock_defi_connector.get_yields.side_effect = Exception("fail")
        assert defi_agent.get_yields() == []


class TestGetTopProtocols:
    def test_top_protocols(self, defi_agent, mock_defi_connector):
        mock_defi_connector.get_protocols.return_value = _make_protocols()
        defi_agent.process(Chain.ETHEREUM)
        top = defi_agent.get_top_protocols(Chain.ETHEREUM, limit=1)
        assert len(top) == 1
        assert top[0].name == "Aave"


class TestProtocolSummary:
    def test_summary(self, defi_agent, mock_defi_connector):
        mock_defi_connector.get_protocols.return_value = _make_protocols()
        defi_agent.process(Chain.ETHEREUM)
        summary = defi_agent.get_protocol_summary(Chain.ETHEREUM)
        assert "protocol_count" in summary
        assert summary["protocol_count"] == 2

    def test_summary_empty(self, defi_agent):
        summary = defi_agent.get_protocol_summary(Chain.ETHEREUM)
        assert summary["protocol_count"] == 0


class TestCompareProtocols:
    def test_compare(self, defi_agent, mock_defi_connector):
        mock_defi_connector.get_protocols.return_value = _make_protocols()
        defi_agent.process()  # cache all
        results = defi_agent.compare_protocols(["Uniswap", "Aave"])
        assert len(results) == 2


class TestStatus:
    def test_status(self, defi_agent):
        status = defi_agent.status()
        assert status["agent"] == "defi_tracker"
        assert status["status"] == "idle"


class TestReset:
    def test_reset(self, defi_agent, mock_defi_connector):
        mock_defi_connector.get_protocols.return_value = _make_protocols()
        defi_agent.process()
        defi_agent.reset()
        assert len(defi_agent._protocols) == 0
        assert defi_agent._status == AgentStatus.IDLE


class TestClose:
    def test_close(self, defi_agent, mock_defi_connector):
        defi_agent.close()
        mock_defi_connector.close.assert_called_once()
