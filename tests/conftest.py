"""Shared fixtures for ChainAnalyticsDashboard tests."""
import sys
import os
import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

# Add project root to sys.path so `src` is importable as a package
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_src_root = os.path.join(_project_root, "src")
sys.path.insert(0, _src_root)
sys.path.insert(0, _project_root)

from core.models import (
    AgentStatus, BlockInfo, Chain, ChainMetrics, DashboardData, DeFiProtocol,
    GasEstimate, IndexerState, NetworkHealth, PatternType, ReportType,
    Severity, TokenFlow, TokenTransfer, Transaction, TransactionPattern,
    WhaleAlert, AnalyticsReport,
)
from core.config import (
    AlertConfig, AppConfig, ChainConfig, DatabaseConfig,
)
from core.exceptions import ChainAnalyticsError


# ── Enum Fixtures ──────────────────────────────────────────────────

@pytest.fixture
def all_chains():
    return list(Chain)


@pytest.fixture
def all_pattern_types():
    return list(PatternType)


@pytest.fixture
def all_severities():
    return list(Severity)


@pytest.fixture
def all_report_types():
    return list(ReportType)


@pytest.fixture
def all_agent_statuses():
    return list(AgentStatus)


# ── Config Fixtures ────────────────────────────────────────────────

@pytest.fixture
def db_config():
    return DatabaseConfig(url="sqlite:///:memory:")


@pytest.fixture
def alert_config():
    return AlertConfig()


@pytest.fixture
def chain_config_eth():
    return ChainConfig(
        chain=Chain.ETHEREUM,
        rpc_url="https://eth.llamarpc.com",
        explorer_api_url="https://api.etherscan.io/api",
        explorer_api_key="test_key",
        chain_id=1,
        native_token="ETH",
        block_time=12.0,
    )


@pytest.fixture
def chain_config_bsc():
    return ChainConfig(
        chain=Chain.BSC,
        rpc_url="https://bsc-dataseed.binance.org",
        explorer_api_url="https://api.bscscan.com/api",
        explorer_api_key="test_key",
        chain_id=56,
        native_token="BNB",
        block_time=3.0,
    )


@pytest.fixture
def app_config(db_config, alert_config, chain_config_eth, chain_config_bsc):
    return AppConfig(
        database=db_config,
        alerts=alert_config,
        chains={
            "ethereum": chain_config_eth,
            "bsc": chain_config_bsc,
        },
    )


@pytest.fixture
def default_config():
    return AppConfig.default()


# ── Model Fixtures ─────────────────────────────────────────────────

@pytest.fixture
def sample_block():
    return BlockInfo(
        number=18000000,
        hash="0x" + "ab" * 32,
        parent_hash="0x" + "cd" * 32,
        timestamp=1700000000,
        gas_used=15000000,
        gas_limit=30000000,
        base_fee=20000000000,
        transaction_count=150,
        chain=Chain.ETHEREUM,
        miner="0x" + "11" * 20,
    )


@pytest.fixture
def sample_transaction():
    return Transaction(
        hash="0x" + "aa" * 32,
        from_address="0x" + "11" * 20,
        to_address="0x" + "22" * 20,
        value=1e18,  # 1 ETH
        gas=21000,
        gas_price=20000000000,
        gas_used=21000,
        block_number=18000000,
        timestamp=1700000000,
        chain=Chain.ETHEREUM,
        status=True,
    )


@pytest.fixture
def whale_transaction():
    return Transaction(
        hash="0x" + "bb" * 32,
        from_address="0x" + "33" * 20,
        to_address="0x" + "44" * 20,
        value=500e18,  # 500 ETH
        gas=21000,
        gas_price=30000000000,
        gas_used=21000,
        block_number=18000001,
        timestamp=1700000100,
        chain=Chain.ETHEREUM,
        status=True,
    )


@pytest.fixture
def sample_transactions():
    """Generate a list of sample transactions for testing."""
    txs = []
    for i in range(20):
        txs.append(Transaction(
            hash=f"0x{str(i).zfill(64)}",
            from_address=f"0x{'a' * 39}{i % 10}",
            to_address=f"0x{'b' * 39}{(i + 1) % 10}",
            value=float(i + 1) * 1e18,
            gas=21000,
            gas_price=20000000000 + i * 1000000000,
            gas_used=21000,
            block_number=18000000 + i,
            timestamp=1700000000 + i * 12,
            chain=Chain.ETHEREUM,
            status=True,
            method_id="0x",
            transaction_index=i,
        ))
    return txs


@pytest.fixture
def sample_token_transfer():
    return TokenTransfer(
        token_address="0x" + "dd" * 20,
        from_address="0x" + "11" * 20,
        to_address="0x" + "22" * 20,
        value=1000000000000000000000,  # 1000 tokens with 18 decimals
        token_symbol="TEST",
        token_name="TestToken",
        token_decimals=18,
        transaction_hash="0x" + "aa" * 32,
        block_number=18000000,
        timestamp=1700000000,
        chain=Chain.ETHEREUM,
    )


@pytest.fixture
def sample_chain_metrics():
    return ChainMetrics(chain=Chain.ETHEREUM)


@pytest.fixture
def sample_network_health():
    return NetworkHealth(chain=Chain.ETHEREUM)


@pytest.fixture
def sample_defi_protocol():
    return DeFiProtocol(
        name="Uniswap",
        chain=Chain.ETHEREUM,
        protocol_type="Dex",
    )


@pytest.fixture
def sample_transaction_pattern():
    return TransactionPattern(
        pattern_type=PatternType.WHALE_MOVEMENT,
        chain=Chain.ETHEREUM,
        description="Test whale movement",
        severity=Severity.HIGH,
    )


@pytest.fixture
def sample_whale_alert():
    return WhaleAlert(
        chain=Chain.ETHEREUM,
        address="0x" + "11" * 20,
    )


@pytest.fixture
def sample_gas_estimate():
    return GasEstimate(chain=Chain.ETHEREUM)


@pytest.fixture
def sample_token_flow():
    return TokenFlow(
        token_address="0x" + "dd" * 20,
        token_symbol="TEST",
        chain=Chain.ETHEREUM,
    )


@pytest.fixture
def sample_analytics_report():
    return AnalyticsReport(
        report_type=ReportType.DAILY,
        chain=Chain.ETHEREUM,
        title="Test Report",
    )


@pytest.fixture
def sample_indexer_state():
    return IndexerState(chain=Chain.ETHEREUM)


@pytest.fixture
def sample_dashboard_data():
    return DashboardData()


# ── Mock Fixtures ──────────────────────────────────────────────────

@pytest.fixture
def mock_connector():
    """Mock BlockchainConnector."""
    connector = MagicMock()
    connector.get_block_number.return_value = 18000010
    connector.get_block_by_number.return_value = BlockInfo(
        number=18000010,
        hash="0x" + "ab" * 32,
        parent_hash="0x" + "cd" * 32,
        timestamp=1700000120,
        gas_used=15000000,
        gas_limit=30000000,
        base_fee=20000000000,
        transaction_count=150,
        chain=Chain.ETHEREUM,
    )
    connector.get_block_transactions.return_value = []
    connector.get_gas_price.return_value = 20000000000
    connector.get_pending_transaction_count.return_value = 5000
    connector.get_peer_count.return_value = 50
    connector.close.return_value = None
    return connector


@pytest.fixture
def mock_explorer():
    """Mock ExplorerConnector."""
    explorer = MagicMock()
    explorer.get_erc20_transfers.return_value = []
    explorer.get_normal_transactions.return_value = []
    explorer.close.return_value = None
    return explorer


@pytest.fixture
def mock_defi_connector():
    """Mock DeFiConnector."""
    connector = MagicMock()
    connector.get_protocols.return_value = []
    connector.get_tvl.return_value = 0.0
    connector.get_yields.return_value = []
    connector.get_dex_volume.return_value = []
    connector.get_fees.return_value = []
    connector.close.return_value = None
    return connector


@pytest.fixture
def mock_database():
    """Mock Database."""
    db = MagicMock()
    db.save_block.return_value = None
    db.save_transaction.return_value = None
    db.save_transactions_batch.return_value = 5
    db.save_pattern.return_value = None
    db.save_whale_alert.return_value = None
    db.save_network_health.return_value = None
    db.save_token_flow.return_value = None
    db.save_defi_protocol.return_value = None
    db.save_report.return_value = None
    db.save_gas_price.return_value = None
    db.save_indexer_state.return_value = None
    db.get_latest_block.return_value = None
    db.get_blocks.return_value = []
    db.get_transactions_by_address.return_value = []
    db.get_large_transactions.return_value = []
    db.get_transaction_count.return_value = 0
    db.get_patterns.return_value = []
    db.get_whale_alerts.return_value = []
    db.get_latest_network_health.return_value = None
    db.get_network_health_history.return_value = []
    db.get_token_flows.return_value = []
    db.get_defi_protocols.return_value = []
    db.get_reports.return_value = []
    db.get_gas_history.return_value = []
    db.get_indexer_state.return_value = None
    db.get_stats.return_value = {
        "blocks": 0,
        "transactions": 0,
        "patterns": 0,
        "whale_alerts": 0,
        "reports": 0,
    }
    db.clear_all.return_value = None
    db.close.return_value = None
    return db


@pytest.fixture
def db_url(tmp_path):
    """Return a temporary SQLite database URL."""
    return f"sqlite:///{tmp_path / 'test.db'}"
