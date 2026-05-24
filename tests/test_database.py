"""Tests for storage.database module."""
import pytest
from datetime import datetime

from core.models import Chain
from core.config import DatabaseConfig
from storage.database import (
    Database, BlockRecord, TransactionRecord, PatternRecord,
    WhaleAlertRecord, NetworkHealthRecord, TokenFlowRecord,
    DeFiProtocolRecord, ReportRecord, GasRecord, IndexerStateRecord,
)


@pytest.fixture
def db(db_url):
    """Create a fresh database for each test."""
    config = DatabaseConfig(url=db_url)
    database = Database(config)
    yield database
    database.close()


@pytest.fixture
def sample_block_data():
    return {
        "chain": "ethereum",
        "block_number": 18000000,
        "block_hash": "0x" + "ab" * 32,
        "parent_hash": "0x" + "cd" * 32,
        "timestamp": datetime.utcnow(),
        "gas_used": 15000000,
        "gas_limit": 30000000,
        "base_fee": 20000000000,
        "transaction_count": 150,
        "miner": "0x" + "11" * 20,
    }


@pytest.fixture
def sample_tx_data():
    return {
        "chain": "ethereum",
        "tx_hash": "0x" + "aa" * 32,
        "from_address": "0x" + "11" * 20,
        "to_address": "0x" + "22" * 20,
        "value": 1.5,
        "gas": 21000,
        "gas_price": 20000000000,
        "gas_used": 21000,
        "block_number": 18000000,
        "timestamp": datetime.utcnow(),
        "status": True,
        "method_id": "0x",
        "nonce": 42,
        "transaction_index": 0,
        "contract_address": None,
    }


@pytest.fixture
def sample_pattern_data():
    return {
        "pattern_id": "test-pattern-001",
        "pattern_type": "whale_movement",
        "chain": "ethereum",
        "description": "Test pattern",
        "severity": "high",
        "total_value": 500.0,
        "confidence": 0.85,
        "detected_at": datetime.utcnow(),
        "transactions": "['0x1', '0x2']",
        "addresses": "['0xa']",
        "metadata_json": "{}",
        "block_numbers": "[18000000]",
    }


class TestDatabaseInit:
    def test_init_memory(self, db):
        assert db is not None
        assert db.engine is not None

    def test_get_session(self, db):
        session = db.get_session()
        assert session is not None
        session.close()


class TestBlockOperations:
    def test_save_block(self, db, sample_block_data):
        db.save_block(sample_block_data)
        block = db.get_latest_block("ethereum")
        assert block is not None
        assert block.block_number == 18000000

    def test_get_latest_block_none(self, db):
        assert db.get_latest_block("ethereum") is None

    def test_get_blocks(self, db, sample_block_data):
        db.save_block(sample_block_data)
        sample_block_data["block_number"] = 18000001
        sample_block_data["block_hash"] = "0x" + "ff" * 32
        db.save_block(sample_block_data)
        blocks = db.get_blocks("ethereum", 18000000, 18000001)
        assert len(blocks) == 2


class TestTransactionOperations:
    def test_save_transaction(self, db, sample_tx_data):
        db.save_transaction(sample_tx_data)
        count = db.get_transaction_count("ethereum")
        assert count == 1

    def test_save_batch(self, db, sample_tx_data):
        tx_list = []
        for i in range(5):
            d = sample_tx_data.copy()
            d["tx_hash"] = f"0x{i:064x}"
            d["block_number"] = 18000000 + i
            tx_list.append(d)
        result = db.save_transactions_batch(tx_list)
        assert result == 5

    def test_get_transactions_by_address(self, db, sample_tx_data):
        db.save_transaction(sample_tx_data)
        txs = db.get_transactions_by_address("ethereum", "0x" + "11" * 20)
        assert len(txs) == 1

    def test_get_large_transactions(self, db, sample_tx_data):
        db.save_transaction(sample_tx_data)
        txs = db.get_large_transactions("ethereum", 1.0)
        assert len(txs) == 1
        txs = db.get_large_transactions("ethereum", 100.0)
        assert len(txs) == 0

    def test_transaction_count_empty(self, db):
        assert db.get_transaction_count("ethereum") == 0


class TestPatternOperations:
    def test_save_pattern(self, db, sample_pattern_data):
        db.save_pattern(sample_pattern_data)
        patterns = db.get_patterns(chain="ethereum")
        assert len(patterns) == 1

    def test_get_patterns_filtered(self, db, sample_pattern_data):
        db.save_pattern(sample_pattern_data)
        assert len(db.get_patterns(pattern_type="whale_movement")) == 1
        assert len(db.get_patterns(pattern_type="mev")) == 0

    def test_get_patterns_empty(self, db):
        assert db.get_patterns() == []


class TestWhaleAlertOperations:
    def test_save_whale_alert(self, db):
        db.save_whale_alert({
            "alert_id": "test-alert-001",
            "chain": "ethereum",
            "address": "0x" + "11" * 20,
            "tx_hash": "0x" + "aa" * 32,
            "value": 500.0,
            "direction": "deposit",
            "severity": "high",
        })
        alerts = db.get_whale_alerts(chain="ethereum")
        assert len(alerts) == 1


class TestNetworkHealthOperations:
    def test_save_health(self, db):
        db.save_network_health({
            "chain": "ethereum",
            "health_score": 85.0,
            "tps": 15.0,
            "avg_block_time": 12.0,
            "avg_gas_price": 30.0,
            "congestion_level": "low",
            "pending_tx_count": 5000,
            "gas_trend": "stable",
            "tps_trend": "stable",
        })
        health = db.get_latest_network_health("ethereum")
        assert health is not None
        assert health.health_score == 85.0

    def test_get_health_history(self, db):
        db.save_network_health({
            "chain": "ethereum", "health_score": 85.0, "tps": 15.0,
            "avg_block_time": 12.0, "avg_gas_price": 30.0,
            "congestion_level": "low", "pending_tx_count": 5000,
            "gas_trend": "stable", "tps_trend": "stable",
        })
        history = db.get_network_health_history("ethereum")
        assert len(history) == 1


class TestTokenFlowOperations:
    def test_save_token_flow(self, db):
        db.save_token_flow({
            "token_address": "0x" + "dd" * 20,
            "token_symbol": "TEST",
            "chain": "ethereum",
            "total_inflow": 1000,
            "total_outflow": 800,
            "net_flow": 200,
            "transfer_count": 50,
            "holder_count": 100,
            "supply": 1000000,
        })
        flows = db.get_token_flows(chain="ethereum")
        assert len(flows) == 1


class TestDeFiProtocolOperations:
    def test_save_defi_protocol(self, db):
        db.save_defi_protocol({
            "name": "Uniswap",
            "chain": "ethereum",
            "protocol_type": "Dex",
            "tvl": 5000000,
            "tvl_change_24h": 2.5,
            "volume_24h": 1000000,
            "apy": 5.0,
            "pool_count": 100,
            "user_count": 50000,
            "utilization_rate": 0.6,
        })
        protocols = db.get_defi_protocols(chain="ethereum")
        assert len(protocols) == 1


class TestReportOperations:
    def test_save_report(self, db):
        db.save_report({
            "report_id": "test-report-001",
            "report_type": "daily",
            "chain": "ethereum",
            "title": "Test Report",
            "summary": "Test summary",
            "insights": '["insight1"]',
            "recommendations": '["rec1"]',
            "generated_at": datetime.utcnow(),
        })
        reports = db.get_reports(chain="ethereum")
        assert len(reports) == 1


class TestGasOperations:
    def test_save_gas_price(self, db):
        db.save_gas_price({
            "chain": "ethereum",
            "safe_low": 10.0,
            "standard": 20.0,
            "fast": 30.0,
            "instant": 50.0,
            "base_fee": 15.0,
        })
        history = db.get_gas_history("ethereum")
        assert len(history) == 1


class TestIndexerStateOperations:
    def test_save_and_get(self, db):
        db.save_indexer_state({
            "chain": "ethereum",
            "last_block": 18000000,
            "total_transactions": 500,
            "total_blocks": 100,
        })
        state = db.get_indexer_state("ethereum")
        assert state is not None
        assert state.last_block == 18000000

    def test_update_existing(self, db):
        db.save_indexer_state({"chain": "ethereum", "last_block": 18000000})
        db.save_indexer_state({"chain": "ethereum", "last_block": 18000010})
        state = db.get_indexer_state("ethereum")
        assert state.last_block == 18000010


class TestStats:
    def test_stats(self, db):
        stats = db.get_stats()
        assert "blocks" in stats
        assert "transactions" in stats
        assert "patterns" in stats


class TestClearAll:
    def test_clear_all(self, db, sample_block_data):
        db.save_block(sample_block_data)
        db.clear_all()
        assert db.get_latest_block("ethereum") is None


class TestContextManager:
    def test_context_manager(self, db_url):
        config = DatabaseConfig(url=db_url)
        with Database(config) as db:
            assert db is not None


class TestRecordRepr:
    def test_block_record_repr(self):
        r = BlockRecord(chain="ethereum", block_number=18000000,
                        block_hash="0x", parent_hash="0x", timestamp=datetime.utcnow())
        assert "ethereum" in repr(r)

    def test_transaction_record_repr(self):
        r = TransactionRecord(chain="ethereum", tx_hash="0x" + "aa" * 32,
                              from_address="0x", to_address="0x",
                              block_number=1, timestamp=datetime.utcnow())
        assert "ethereum" in repr(r)
