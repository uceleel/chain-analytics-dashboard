"""Tests for agents.token_analyzer module."""
import pytest
from unittest.mock import MagicMock

from core.config import AppConfig
from core.models import AgentStatus, Chain, TokenFlow, TokenTransfer
from core.exceptions import AgentError
from agents.token_analyzer import TokenAnalyzerAgent


@pytest.fixture
def token_agent(app_config, mock_explorer, mock_database):
    return TokenAnalyzerAgent(
        config=app_config,
        explorer=mock_explorer,
        database=mock_database,
    )


@pytest.fixture
def token_agent_no_db(app_config, mock_explorer):
    return TokenAnalyzerAgent(
        config=app_config,
        explorer=mock_explorer,
        database=None,
    )


def _make_transfers(n=5):
    return [
        TokenTransfer(
            token_address="0x" + "dd" * 20,
            from_address=f"0x{'a' * 39}{i % 3}",
            to_address=f"0x{'b' * 39}{(i + 1) % 3}",
            value=(i + 1) * 1e18,
            token_symbol="TEST",
            token_name="TestToken",
            token_decimals=18,
            transaction_hash=f"0x{i:064x}",
            block_number=18000000 + i,
            timestamp=1700000000 + i * 12,
        )
        for i in range(n)
    ]


class TestTokenAnalyzerInit:
    def test_init(self, token_agent):
        assert token_agent._status == AgentStatus.IDLE
        assert len(token_agent._token_flows) == 0


class TestRun:
    def test_run_success(self, token_agent, mock_explorer):
        mock_explorer.get_erc20_transfers.return_value = _make_transfers(5)
        result = token_agent.run(Chain.ETHEREUM, "0x" + "11" * 20)
        assert "chain" in result
        assert "net_flow" in result
        assert token_agent._status == AgentStatus.COMPLETED

    def test_run_error(self, token_agent, mock_explorer):
        mock_explorer.get_erc20_transfers.side_effect = Exception("fail")
        # Agent catches errors in process(), returns default TokenFlow
        result = token_agent.run(Chain.ETHEREUM, "0x" + "11" * 20)
        assert result["transfer_count"] == 0


class TestProcess:
    def test_process_with_transfers(self, token_agent, mock_explorer):
        mock_explorer.get_erc20_transfers.return_value = _make_transfers(5)
        flow = token_agent.process(Chain.ETHEREUM, "0x" + "11" * 20)
        assert isinstance(flow, TokenFlow)
        assert flow.transfer_count == 5

    def test_process_no_transfers(self, token_agent, mock_explorer):
        mock_explorer.get_erc20_transfers.return_value = []
        flow = token_agent.process(Chain.ETHEREUM, "0x" + "11" * 20)
        assert flow.token_symbol == "UNKNOWN"

    def test_process_with_token_address(self, token_agent, mock_explorer):
        mock_explorer.get_erc20_transfers.return_value = _make_transfers(3)
        flow = token_agent.process(Chain.ETHEREUM, "0x" + "11" * 20, "0x" + "dd" * 20)
        assert flow.transfer_count == 3

    def test_process_saves_to_db(self, token_agent, mock_explorer, mock_database):
        mock_explorer.get_erc20_transfers.return_value = _make_transfers(3)
        token_agent.process(Chain.ETHEREUM, "0x" + "11" * 20)
        mock_database.save_token_flow.assert_called_once()


class TestAnalyzeTransfers:
    def test_analyze(self, token_agent):
        transfers = _make_transfers(5)
        flow = token_agent._analyze_transfers(Chain.ETHEREUM, transfers, "0x" + "dd" * 20)
        assert flow.transfer_count == 5
        assert flow.total_inflow > 0
        assert flow.total_outflow > 0
        assert flow.unique_senders > 0

    def test_analyze_empty(self, token_agent):
        flow = token_agent._analyze_transfers(Chain.ETHEREUM, [], "")
        assert flow.token_symbol == "UNKNOWN"


class TestMultipleTokens:
    def test_analyze_multiple(self, token_agent, mock_explorer):
        mock_explorer.get_erc20_transfers.return_value = _make_transfers(3)
        flows = token_agent.analyze_multiple_tokens(
            Chain.ETHEREUM, "0x" + "11" * 20, ["0x" + "aa" * 20, "0x" + "bb" * 20]
        )
        assert len(flows) == 2


class TestTransferStatistics:
    def test_stats(self, token_agent, mock_explorer):
        mock_explorer.get_erc20_transfers.return_value = _make_transfers(5)
        token_agent.process(Chain.ETHEREUM, "0x" + "11" * 20)
        stats = token_agent.get_transfer_statistics(Chain.ETHEREUM, "0x" + "11" * 20)
        assert "transfer_count" in stats
        assert stats["transfer_count"] == 5

    def test_stats_empty(self, token_agent):
        stats = token_agent.get_transfer_statistics(Chain.ETHEREUM, "0x" + "11" * 20)
        assert stats["transfer_count"] == 0


class TestConcentrationMetrics:
    def test_concentration(self, token_agent, mock_explorer):
        mock_explorer.get_erc20_transfers.return_value = _make_transfers(10)
        token_agent.process(Chain.ETHEREUM, "0x" + "11" * 20)
        metrics = token_agent.get_concentration_metrics(Chain.ETHEREUM, "0x" + "11" * 20)
        assert "gini_coefficient" in metrics
        assert "top_10_pct" in metrics

    def test_concentration_empty(self, token_agent):
        metrics = token_agent.get_concentration_metrics(Chain.ETHEREUM, "0x" + "11" * 20)
        assert metrics["gini"] == 0


class TestUnusualFlows:
    def test_detect_unusual(self, token_agent):
        flow = TokenFlow(
            token_address="0x" + "dd" * 20, token_symbol="TEST", chain=Chain.ETHEREUM,
            avg_transfer_size=100, largest_transfer=1000,
        )
        token_agent._token_flows["ethereum:0xaddr:all"] = flow
        unusual = token_agent.detect_unusual_flows(Chain.ETHEREUM)
        assert len(unusual) > 0


class TestGetFlow:
    def test_get_flow_none(self, token_agent):
        assert token_agent.get_flow(Chain.ETHEREUM, "0x" + "11" * 20) is None

    def test_get_all_flows(self, token_agent):
        assert token_agent.get_all_flows() == []


class TestStatus:
    def test_status(self, token_agent):
        status = token_agent.status()
        assert status["agent"] == "token_analyzer"
        assert status["status"] == "idle"


class TestReset:
    def test_reset(self, token_agent, mock_explorer):
        mock_explorer.get_erc20_transfers.return_value = _make_transfers(3)
        token_agent.process(Chain.ETHEREUM, "0x" + "11" * 20)
        token_agent.reset()
        assert len(token_agent._token_flows) == 0
        assert token_agent._status == AgentStatus.IDLE
