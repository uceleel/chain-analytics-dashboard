"""Indexer Agent - Indexes blockchain transactions and events."""
from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from core.config import AppConfig, get_config
from core.exceptions import IndexerError, RPCError
from core.models import AgentStatus, BlockInfo, Chain, IndexerState, Transaction
from connectors.blockchain_connector import BlockchainConnector
from storage.database import Database

logger = logging.getLogger(__name__)


class IndexerAgent:
    """Indexes blockchain blocks and transactions into the local database."""

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        connector: Optional[BlockchainConnector] = None,
        database: Optional[Database] = None,
    ):
        self.config = config or get_config()
        self.connector = connector or BlockchainConnector(self.config)
        self.database = database
        self._states: Dict[str, IndexerState] = {}
        self._status = AgentStatus.IDLE
        self._last_error: str = ""
        self._processed_blocks: int = 0
        self._processed_txs: int = 0
        self._start_time: Optional[float] = None

    def run(self, chain: Chain, from_block: Optional[int] = None, to_block: Optional[int] = None,
            batch_size: Optional[int] = None) -> Dict[str, Any]:
        self._status = AgentStatus.RUNNING
        self._start_time = time.time()
        batch_size = batch_size or self.config.indexing_batch_size
        chain_key = chain.value

        try:
            if chain_key not in self._states:
                self._states[chain_key] = IndexerState(chain=chain)
            state = self._states[chain_key]
            state.status = AgentStatus.RUNNING

            current_block = self.connector.get_block_number(chain)
            start_block = from_block or state.last_block + 1
            end_block = to_block or current_block

            if start_block > end_block:
                logger.info(f"Chain {chain_key} already up to date at block {start_block}")
                state.status = AgentStatus.COMPLETED
                self._status = AgentStatus.COMPLETED
                return self._build_result(chain, state)

            logger.info(f"Indexing {chain_key}: blocks {start_block} to {end_block}")

            indexed_count = 0
            for block_num in range(start_block, end_block + 1, batch_size):
                batch_end = min(block_num + batch_size - 1, end_block)
                result = self.process(chain, block_num, batch_end)
                indexed_count += result.get("blocks_processed", 0)

                if state.errors >= 10:
                    logger.error(f"Too many errors on {chain_key}, stopping")
                    break

            state.status = AgentStatus.COMPLETED
            self._status = AgentStatus.COMPLETED
            return self._build_result(chain, state)

        except Exception as e:
            self._last_error = str(e)
            self._status = AgentStatus.ERROR
            if chain_key in self._states:
                self._states[chain_key].status = AgentStatus.ERROR
                self._states[chain_key].last_error = str(e)
                self._states[chain_key].errors += 1
            raise IndexerError(f"Indexing failed for {chain_key}: {e}")

    def process(self, chain: Chain, from_block: int, to_block: int) -> Dict[str, Any]:
        chain_key = chain.value
        state = self._states.get(chain_key, IndexerState(chain=chain))
        blocks_processed = 0
        tx_count = 0

        for block_num in range(from_block, to_block + 1):
            try:
                block = self.connector.get_block_by_number(chain, block_num)
                transactions = self.connector.get_block_transactions(chain, block_num)

                if self.database:
                    self._save_block(block)
                    self._save_transactions(transactions, block)

                state.advance(block_num, len(transactions))
                blocks_processed += 1
                tx_count += len(transactions)
                self._processed_blocks += 1
                self._processed_txs += len(transactions)

                logger.debug(
                    f"Indexed block {block_num} on {chain_key}: {len(transactions)} txs"
                )
            except RPCError as e:
                state.errors += 1
                state.last_error = str(e)
                logger.warning(f"Error indexing block {block_num} on {chain_key}: {e}")
                continue
            except Exception as e:
                state.errors += 1
                state.last_error = str(e)
                logger.error(f"Unexpected error at block {block_num} on {chain_key}: {e}")
                continue

        self._states[chain_key] = state
        return {
            "chain": chain_key,
            "blocks_processed": blocks_processed,
            "transactions_indexed": tx_count,
            "from_block": from_block,
            "to_block": to_block,
        }

    def _save_block(self, block: BlockInfo) -> None:
        if not self.database:
            return
        try:
            self.database.save_block({
                "chain": block.chain.value,
                "block_number": block.number,
                "block_hash": block.hash,
                "parent_hash": block.parent_hash,
                "timestamp": block.datetime,
                "gas_used": block.gas_used,
                "gas_limit": block.gas_limit,
                "base_fee": block.base_fee,
                "transaction_count": block.transaction_count,
                "miner": block.miner,
            })
        except Exception as e:
            logger.error(f"Failed to save block {block.number}: {e}")

    def _save_transactions(self, transactions: List[Transaction], block: BlockInfo) -> None:
        if not self.database or not transactions:
            return
        tx_list = []
        for tx in transactions:
            tx_list.append({
                "chain": tx.chain.value,
                "tx_hash": tx.hash,
                "from_address": tx.from_address,
                "to_address": tx.to_address,
                "value": tx.value,
                "gas": tx.gas,
                "gas_price": tx.gas_price,
                "gas_used": tx.gas_used,
                "block_number": tx.block_number,
                "timestamp": block.datetime,
                "status": tx.status,
                "method_id": tx.method_id,
                "nonce": tx.nonce,
                "transaction_index": tx.transaction_index,
                "contract_address": tx.contract_address,
            })
        try:
            self.database.save_transactions_batch(tx_list)
        except Exception as e:
            logger.error(f"Failed to save transactions for block {block.number}: {e}")

    def status(self) -> Dict[str, Any]:
        elapsed = time.time() - self._start_time if self._start_time else 0
        return {
            "agent": "indexer",
            "status": self._status.value,
            "processed_blocks": self._processed_blocks,
            "processed_transactions": self._processed_txs,
            "elapsed_seconds": round(elapsed, 2),
            "blocks_per_second": round(self._processed_blocks / elapsed, 2) if elapsed > 0 else 0,
            "last_error": self._last_error,
            "chain_states": {
                k: {
                    "last_block": s.last_block,
                    "total_blocks": s.total_blocks,
                    "total_transactions": s.total_transactions,
                    "errors": s.errors,
                    "status": s.status.value,
                }
                for k, s in self._states.items()
            },
        }

    def get_state(self, chain: Chain) -> Optional[IndexerState]:
        return self._states.get(chain.value)

    def set_state(self, chain: Chain, state: IndexerState) -> None:
        self._states[chain.value] = state

    def _build_result(self, chain: Chain, state: IndexerState) -> Dict[str, Any]:
        return {
            "chain": chain.value,
            "last_block": state.last_block,
            "total_blocks": state.total_blocks,
            "total_transactions": state.total_transactions,
            "errors": state.errors,
            "elapsed_seconds": round(time.time() - self._start_time, 2) if self._start_time else 0,
        }

    def reset(self, chain: Optional[Chain] = None) -> None:
        if chain:
            self._states.pop(chain.value, None)
        else:
            self._states.clear()
        self._processed_blocks = 0
        self._processed_txs = 0
        self._status = AgentStatus.IDLE
        self._last_error = ""

    def close(self) -> None:
        self.connector.close()
