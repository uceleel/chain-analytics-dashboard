"""Tests for core.models module."""
import pytest
import uuid
from datetime import datetime

from core.models import (
    AgentStatus, AnalyticsReport, BlockInfo, Chain, ChainMetrics,
    DashboardData, DeFiProtocol, GasEstimate, IndexerState,
    NetworkHealth, PatternType, ReportType, Severity, TokenFlow,
    TokenTransfer, Transaction, TransactionPattern, WhaleAlert,
)


class TestChainEnum:
    def test_chain_values(self, all_chains):
        expected = ["ethereum", "bsc", "polygon", "arbitrum", "base", "optimism"]
        assert [c.value for c in all_chains] == expected

    def test_chain_from_value(self):
        assert Chain("ethereum") == Chain.ETHEREUM
        assert Chain("bsc") == Chain.BSC

    def test_chain_invalid(self):
        with pytest.raises(ValueError):
            Chain("invalid_chain")


class TestPatternTypeEnum:
    def test_pattern_types(self, all_pattern_types):
        assert len(all_pattern_types) == 8
        assert PatternType.WHALE_MOVEMENT.value == "whale_movement"
        assert PatternType.WASH_TRADING.value == "wash_trading"
        assert PatternType.MEV.value == "mev"
        assert PatternType.FLASH_LOAN.value == "flash_loan"


class TestSeverityEnum:
    def test_severity_values(self, all_severities):
        assert len(all_severities) == 4
        assert Severity.LOW.value == "low"
        assert Severity.CRITICAL.value == "critical"


class TestAgentStatusEnum:
    def test_agent_statuses(self, all_agent_statuses):
        assert len(all_agent_statuses) == 5
        assert AgentStatus.IDLE.value == "idle"
        assert AgentStatus.RUNNING.value == "running"


class TestReportTypeEnum:
    def test_report_types(self, all_report_types):
        assert len(all_report_types) == 5
        assert ReportType.DAILY.value == "daily"
        assert ReportType.ALERT.value == "alert"


class TestBlockInfo:
    def test_creation(self, sample_block):
        assert sample_block.number == 18000000
        assert sample_block.chain == Chain.ETHEREUM
        assert sample_block.transaction_count == 150

    def test_datetime_property(self, sample_block):
        dt = sample_block.datetime
        assert isinstance(dt, datetime)
        assert dt.year > 2000

    def test_gas_utilization(self, sample_block):
        assert sample_block.gas_utilization == 0.5  # 15M / 30M

    def test_gas_utilization_zero_limit(self):
        block = BlockInfo(number=1, hash="0x", parent_hash="0x", timestamp=0, gas_used=100, gas_limit=0)
        assert block.gas_utilization == 0.0

    def test_defaults(self):
        block = BlockInfo(number=1, hash="0x", parent_hash="0x", timestamp=0, gas_used=0, gas_limit=0)
        assert block.base_fee is None
        assert block.chain == Chain.ETHEREUM
        assert block.miner == ""


class TestTransaction:
    def test_creation(self, sample_transaction):
        assert sample_transaction.value == 1e18
        assert sample_transaction.gas == 21000
        assert sample_transaction.chain == Chain.ETHEREUM

    def test_gas_fee(self, sample_transaction):
        expected = (21000 * 20000000000) / 1e18
        assert abs(sample_transaction.gas_fee - expected) < 1e-10

    def test_value_eth(self, sample_transaction):
        assert sample_transaction.value_eth == 1.0

    def test_datetime_property(self, sample_transaction):
        dt = sample_transaction.datetime
        assert isinstance(dt, datetime)

    def test_defaults(self):
        tx = Transaction(
            hash="0x", from_address="0x", to_address="0x",
            value=0, gas=0, gas_price=0, gas_used=0,
            block_number=0, timestamp=0,
        )
        assert tx.status is True
        assert tx.nonce == 0
        assert tx.input_data == "0x"
        assert tx.contract_address is None


class TestTokenTransfer:
    def test_creation(self, sample_token_transfer):
        assert sample_token_transfer.token_symbol == "TEST"
        assert sample_token_transfer.token_decimals == 18

    def test_value_formatted(self, sample_token_transfer):
        # value / 10^18 = 1000
        assert sample_token_transfer.value_formatted == 1000.0

    def test_value_formatted_custom_decimals(self):
        t = TokenTransfer(
            token_address="0x", from_address="0x", to_address="0x",
            value=1000000, token_decimals=6,
        )
        assert t.value_formatted == 1.0


class TestChainMetrics:
    def test_creation(self, sample_chain_metrics):
        assert sample_chain_metrics.chain == Chain.ETHEREUM

    def test_health_score_healthy(self):
        m = ChainMetrics(chain=Chain.ETHEREUM, block_time=12, gas_price=50, pending_transactions=1000)
        assert m.health_score == 100.0

    def test_health_score_degraded(self):
        m = ChainMetrics(chain=Chain.ETHEREUM, block_time=30, gas_price=200, pending_transactions=20000)
        assert m.health_score < 100.0

    def test_health_score_clamped(self):
        m = ChainMetrics(chain=Chain.ETHEREUM, block_time=100, gas_price=500, pending_transactions=100000)
        assert m.health_score >= 0.0


class TestTransactionPattern:
    def test_creation(self, sample_transaction_pattern):
        assert sample_transaction_pattern.pattern_type == PatternType.WHALE_MOVEMENT
        assert sample_transaction_pattern.severity == Severity.HIGH

    def test_is_critical_high(self):
        p = TransactionPattern(severity=Severity.HIGH)
        assert p.is_critical is True

    def test_is_critical_critical(self):
        p = TransactionPattern(severity=Severity.CRITICAL)
        assert p.is_critical is True

    def test_is_critical_low(self):
        p = TransactionPattern(severity=Severity.LOW)
        assert p.is_critical is False

    def test_unique_id(self):
        p1 = TransactionPattern()
        p2 = TransactionPattern()
        assert p1.pattern_id != p2.pattern_id


class TestNetworkHealth:
    def test_creation(self, sample_network_health):
        assert sample_network_health.chain == Chain.ETHEREUM

    def test_is_healthy(self):
        h = NetworkHealth(chain=Chain.ETHEREUM, health_score=80)
        assert h.is_healthy is True

    def test_is_not_healthy(self):
        h = NetworkHealth(chain=Chain.ETHEREUM, health_score=50)
        assert h.is_healthy is False

    def test_status_labels(self):
        assert NetworkHealth(chain=Chain.ETHEREUM, health_score=95).status_label == "excellent"
        assert NetworkHealth(chain=Chain.ETHEREUM, health_score=75).status_label == "good"
        assert NetworkHealth(chain=Chain.ETHEREUM, health_score=55).status_label == "degraded"
        assert NetworkHealth(chain=Chain.ETHEREUM, health_score=30).status_label == "critical"


class TestTokenFlow:
    def test_creation(self, sample_token_flow):
        assert sample_token_flow.token_symbol == "TEST"

    def test_flow_ratio(self):
        flow = TokenFlow(token_address="0x", token_symbol="T", chain=Chain.ETHEREUM,
                         total_inflow=100, total_outflow=50)
        assert flow.flow_ratio == 2.0

    def test_flow_ratio_zero_outflow(self):
        flow = TokenFlow(token_address="0x", token_symbol="T", chain=Chain.ETHEREUM,
                         total_inflow=100, total_outflow=0)
        assert flow.flow_ratio == float("inf")

    def test_flow_ratio_zero_both(self):
        flow = TokenFlow(token_address="0x", token_symbol="T", chain=Chain.ETHEREUM,
                         total_inflow=0, total_outflow=0)
        assert flow.flow_ratio == 0.0

    def test_is_accumulating(self):
        flow = TokenFlow(token_address="0x", token_symbol="T", chain=Chain.ETHEREUM,
                         net_flow=100, unique_senders=5, unique_receivers=10)
        assert flow.is_accumulating is True

    def test_is_not_accumulating_negative_flow(self):
        flow = TokenFlow(token_address="0x", token_symbol="T", chain=Chain.ETHEREUM,
                         net_flow=-100, unique_senders=5, unique_receivers=10)
        assert flow.is_accumulating is False


class TestDeFiProtocol:
    def test_creation(self, sample_defi_protocol):
        assert sample_defi_protocol.name == "Uniswap"
        assert sample_defi_protocol.protocol_type == "Dex"

    def test_is_growing(self):
        p = DeFiProtocol(name="Test", chain=Chain.ETHEREUM, tvl_change_24h=5.0, volume_24h=1000)
        assert p.is_growing is True

    def test_is_not_growing(self):
        p = DeFiProtocol(name="Test", chain=Chain.ETHEREUM, tvl_change_24h=-5.0, volume_24h=1000)
        assert p.is_growing is False

    def test_risk_score_low_tvl(self):
        p = DeFiProtocol(name="Test", chain=Chain.ETHEREUM, tvl=500000, utilization_rate=0.5, apy=10, user_count=1000)
        assert p.risk_score >= 30

    def test_risk_score_high_utilization(self):
        p = DeFiProtocol(name="Test", chain=Chain.ETHEREUM, tvl=50000000, utilization_rate=0.95, apy=10, user_count=1000)
        assert p.risk_score >= 25

    def test_risk_score_high_apy(self):
        p = DeFiProtocol(name="Test", chain=Chain.ETHEREUM, tvl=50000000, utilization_rate=0.5, apy=150, user_count=1000)
        assert p.risk_score >= 20

    def test_risk_score_few_users(self):
        p = DeFiProtocol(name="Test", chain=Chain.ETHEREUM, tvl=50000000, utilization_rate=0.5, apy=10, user_count=50)
        assert p.risk_score >= 15


class TestGasEstimate:
    def test_creation(self, sample_gas_estimate):
        assert sample_gas_estimate.chain == Chain.ETHEREUM
        assert sample_gas_estimate.trend == "stable"


class TestWhaleAlert:
    def test_creation(self, sample_whale_alert):
        assert sample_whale_alert.chain == Chain.ETHEREUM
        assert sample_whale_alert.severity == Severity.MEDIUM

    def test_unique_id(self):
        a1 = WhaleAlert()
        a2 = WhaleAlert()
        assert a1.alert_id != a2.alert_id


class TestAnalyticsReport:
    def test_creation(self, sample_analytics_report):
        assert sample_analytics_report.title == "Test Report"
        assert sample_analytics_report.report_type == ReportType.DAILY

    def test_total_patterns(self, sample_analytics_report):
        assert sample_analytics_report.total_patterns == 0

    def test_critical_alerts(self, sample_analytics_report):
        assert sample_analytics_report.critical_alerts == []

    def test_total_whale_volume(self, sample_analytics_report):
        assert sample_analytics_report.total_whale_volume == 0.0

    def test_total_tvl(self, sample_analytics_report):
        assert sample_analytics_report.total_tvl == 0.0


class TestIndexerState:
    def test_creation(self, sample_indexer_state):
        assert sample_indexer_state.chain == Chain.ETHEREUM
        assert sample_indexer_state.last_block == 0
        assert sample_indexer_state.status == AgentStatus.IDLE

    def test_advance(self, sample_indexer_state):
        sample_indexer_state.advance(100, 5)
        assert sample_indexer_state.last_block == 100
        assert sample_indexer_state.total_transactions == 5
        assert sample_indexer_state.total_blocks == 1


class TestDashboardData:
    def test_creation(self, sample_dashboard_data):
        assert sample_dashboard_data.active_chains == 0
        assert sample_dashboard_data.total_alerts == 0
