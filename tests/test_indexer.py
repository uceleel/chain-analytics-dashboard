"""Tests for agents.indexer module."""
import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime

from core.config import AppConfig
from core.models import AgentStatus, BlockInfo, Chain, IndexerState, Transaction
from core.exceptions import IndexerError, RPCError
from agents.indexer import IndexerAgent


@pytest.fixture
def indexer(app_config, mock_connector, mock_database):
    return IndexerAgent(
        config=app_config,
        connector=mock_connector,
        database=mock_database,
    )


@pytest.fixture
def indexer_no_db(app_config, mock_connector):
    return IndexerAgent(
        config=app_config,
        connector=mock_connector,
        database=None,
    )


class TestIndexerInit:
    def test_init_defaults(self, indexer):
        assert indexer._status == AgentStatus.IDLE
        assert indexer._processed_blocks == 0
        assert indexer._processed_txs == 0
        assert len(indexer._states) == 0

    def test_init_with_config(self, indexer, app_config):
        assert indexer.config == app_config


class TestGetState:
    def test_get_state_none(self, indexer):
        assert indexer.get_state(Chain.ETHEREUM) is None

    def test_set_and_get_state(self, indexer):
        state = IndexerState(chain=Chain.ETHEREUM, last_block=100)
        indexer.set_state(Chain.ETHEREUM, state)
        assert indexer.get_state(Chain.ETHEREUM).last_block == 100


class TestRun:
    def test_run_up_to_date(self, indexer, mock_connector):
        mock_connector.get_block_number.return_value = 18000000
        state = IndexerState(chain=Chain.ETHEREUM, last_block=18000000)
        indexer.set_state(Chain.ETHEREUM, state)
        result = indexer.run(Chain.ETHEREUM, from_block=18000000)
        assert result["chain"] == "ethereum"
        assert indexer._status == AgentStatus.COMPLETED

    def test_run_with_blocks(self, indexer, mock_connector):
        mock_connector.get_block_number.return_value = 18000002
        block = BlockInfo(
            number=18000000, hash="0x" + "ab" * 32, parent_hash="0x" + "cd" * 32,
            timestamp=1700000000, gas_used=15000000, gas_limit=30000000,
            transaction_count=5,
        )
        mock_connector.get_block_by_number.return_value = block
        mock_connector.get_block_transactions.return_value = []
        result = indexer.run(Chain.ETHEREUM, from_block=18000000, to_block=18000001, batch_size=1)
        assert result["chain"] == "ethereum"


class TestProcess:
    def test_process_blocks(self, indexer, mock_connector):
        block = BlockInfo(
            number=18000000, hash="0x" + "ab" * 32, parent_hash="0x" + "cd" * 32,
            timestamp=1700000000, gas_used=15000000, gas_limit=30000000,
            transaction_count=3,
        )
        mock_connector.get_block_by_number.return_value = block
        mock_connector.get_block_transactions.return_value = [
            Transaction(hash=f"0x{i}", from_address="0xa", to_address="0xb",
                        value=1, gas=21000, gas_price=20, gas_used=21000,
                        block_number=18000000, timestamp=1700000000)
            for i in range(3)
        ]
        result = indexer.process(Chain.ETHEREUM, 18000000, 18000000)
        assert result["blocks_processed"] == 1
        assert result["transactions_indexed"] == 3

    def test_process_rpc_error(self, indexer, mock_connector):
        mock_connector.get_block_by_number.side_effect = RPCError("fail")
        result = indexer.process(Chain.ETHEREUM, 18000000, 18000000)
        assert result["blocks_processed"] == 0

    def test_process_no_db(self, indexer_no_db, mock_connector):
        block = BlockInfo(
            number=18000000, hash="0x" + "ab" * 32, parent_hash="0x" + "cd" * 32,
            timestamp=1700000000, gas_used=15000000, gas_limit=30000000,
        )
        mock_connector.get_block_by_number.return_value = block
        mock_connector.get_block_transactions.return_value = []
        result = indexer_no_db.process(Chain.ETHEREUM, 18000000, 18000000)
        assert result["blocks_processed"] == 1


class TestStatus:
    def test_status_idle(self, indexer):
        status = indexer.status()
        assert status["agent"] == "indexer"
        assert status["status"] == "idle"
        assert status["processed_blocks"] == 0


class TestReset:
    def test_reset_all(self, indexer):
        state = IndexerState(chain=Chain.ETHEREUM)
        indexer.set_state(Chain.ETHEREUM, state)
        indexer._processed_blocks = 10
        indexer.reset()
        assert indexer._processed_blocks == 0
        assert len(indexer._states) == 0

    def test_reset_chain(self, indexer):
        indexer.set_state(Chain.ETHEREUM, IndexerState(chain=Chain.ETHEREUM))
        indexer.set_state(Chain.BSC, IndexerState(chain=Chain.BSC))
        indexer.reset(Chain.ETHEREUM)
        assert indexer.get_state(Chain.ETHEREUM) is None
        assert indexer.get_state(Chain.BSC) is not None


class TestBuildResult:
    def test_build_result(self, indexer):
        state = IndexerState(chain=Chain.ETHEREUM, last_block=100, total_blocks=50, total_transactions=500)
        result = indexer._build_result(Chain.ETHEREUM, state)
        assert result["chain"] == "ethereum"
        assert result["last_block"] == 100
        assert result["total_blocks"] == 50


class TestClose:
    def test_close(self, indexer, mock_connector):
        indexer.close()
        mock_connector.close.assert_called_once()
