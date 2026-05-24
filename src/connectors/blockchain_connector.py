"""Multi-chain blockchain RPC connector."""
from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, List, Optional

import requests

from core.config import AppConfig, ChainConfig, get_config
from core.exceptions import ConnectorError, RPCError, RateLimitError, TimeoutError
from core.models import BlockInfo, Chain, Transaction

logger = logging.getLogger(__name__)


class BlockchainConnector:
    """Connects to multiple blockchain RPC endpoints."""

    def __init__(self, config: Optional[AppConfig] = None):
        self.config = config or get_config()
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        self._request_id = 0
        self._last_request_time: Dict[str, float] = {}

    def _next_id(self) -> int:
        self._request_id += 1
        return self._request_id

    def _rate_limit(self, chain_key: str, min_interval: float = 0.1) -> None:
        now = time.time()
        last = self._last_request_time.get(chain_key, 0)
        wait = min_interval - (now - last)
        if wait > 0:
            time.sleep(wait)
        self._last_request_time[chain_key] = time.time()

    def _rpc_call(self, chain: Chain, method: str, params: List[Any] | None = None) -> Any:
        chain_config = self.config.get_chain_config(chain)
        if not chain_config:
            raise RPCError(f"No config for chain {chain.value}")
        if not chain_config.rpc_url:
            raise RPCError(f"No RPC URL for chain {chain.value}")

        self._rate_limit(chain.value)
        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params or [],
            "id": self._next_id(),
        }
        try:
            resp = self.session.post(
                chain_config.rpc_url,
                json=payload,
                timeout=self.config.request_timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            if "error" in data:
                err = data["error"]
                raise RPCError(
                    f"RPC error: {err.get('message', 'Unknown')}",
                    details={"code": err.get("code"), "method": method},
                )
            return data.get("result")
        except requests.exceptions.Timeout:
            raise TimeoutError(f"RPC timeout for {chain.value}: {method}")
        except requests.exceptions.ConnectionError as e:
            raise RPCError(f"Connection error for {chain.value}: {e}")
        except requests.exceptions.RequestException as e:
            raise RPCError(f"Request error for {chain.value}: {e}")

    def get_block_number(self, chain: Chain) -> int:
        result = self._rpc_call(chain, "eth_blockNumber")
        return int(result, 16)

    def get_block_by_number(self, chain: Chain, block_number: int, full_transactions: bool = False) -> BlockInfo:
        hex_num = hex(block_number)
        block = self._rpc_call(chain, "eth_getBlockByNumber", [hex_num, full_transactions])
        if not block:
            raise RPCError(f"Block {block_number} not found on {chain.value}")
        return self._parse_block(block, chain)

    def _parse_block(self, raw: Dict[str, Any], chain: Chain) -> BlockInfo:
        return BlockInfo(
            number=int(raw.get("number", "0x0"), 16),
            hash=raw.get("hash", ""),
            parent_hash=raw.get("parentHash", ""),
            timestamp=int(raw.get("timestamp", "0x0"), 16),
            gas_used=int(raw.get("gasUsed", "0x0"), 16),
            gas_limit=int(raw.get("gasLimit", "0x0"), 16),
            base_fee=int(raw.get("baseFeePerGas", "0x0"), 16) if "baseFeePerGas" in raw else None,
            transaction_count=len(raw.get("transactions", [])),
            chain=chain,
            miner=raw.get("miner", ""),
            extra_data=raw.get("extraData", ""),
        )

    def get_transaction_by_hash(self, chain: Chain, tx_hash: str) -> Optional[Transaction]:
        raw = self._rpc_call(chain, "eth_getTransactionByHash", [tx_hash])
        if not raw:
            return None
        receipt = self._rpc_call(chain, "eth_getTransactionReceipt", [tx_hash])
        return self._parse_transaction(raw, receipt, chain)

    def _parse_transaction(self, raw: Dict[str, Any], receipt: Dict[str, Any] | None, chain: Chain) -> Transaction:
        gas_used = 0
        status = True
        contract_address = None
        if receipt:
            gas_used = int(receipt.get("gasUsed", "0x0"), 16)
            status = int(receipt.get("status", "0x1"), 16) == 1
            contract_address = receipt.get("contractAddress")

        value = int(raw.get("value", "0x0"), 16)
        return Transaction(
            hash=raw.get("hash", ""),
            from_address=raw.get("from", ""),
            to_address=raw.get("to", "") or "",
            value=value / 1e18,
            gas=int(raw.get("gas", "0x0"), 16),
            gas_price=int(raw.get("gasPrice", "0x0"), 16),
            gas_used=gas_used,
            block_number=int(raw.get("blockNumber", "0x0"), 16),
            timestamp=0,
            chain=chain,
            status=status,
            method_id=raw.get("input", "0x")[:10] if raw.get("input") else "0x",
            nonce=int(raw.get("nonce", "0x0"), 16),
            input_data=raw.get("input", "0x"),
            transaction_index=int(raw.get("transactionIndex", "0x0"), 16),
            contract_address=contract_address,
        )

    def get_block_transactions(self, chain: Chain, block_number: int) -> List[Transaction]:
        hex_num = hex(block_number)
        block = self._rpc_call(chain, "eth_getBlockByNumber", [hex_num, True])
        if not block:
            return []
        txs_raw = block.get("transactions", [])
        timestamp = int(block.get("timestamp", "0x0"), 16)
        transactions = []
        for tx in txs_raw:
            if isinstance(tx, dict):
                t = Transaction(
                    hash=tx.get("hash", ""),
                    from_address=tx.get("from", ""),
                    to_address=tx.get("to", "") or "",
                    value=int(tx.get("value", "0x0"), 16) / 1e18,
                    gas=int(tx.get("gas", "0x0"), 16),
                    gas_price=int(tx.get("gasPrice", "0x0"), 16),
                    gas_used=0,
                    block_number=block_number,
                    timestamp=timestamp,
                    chain=chain,
                    status=True,
                    method_id=tx.get("input", "0x")[:10] if tx.get("input") else "0x",
                    nonce=int(tx.get("nonce", "0x0"), 16),
                    input_data=tx.get("input", "0x"),
                    transaction_index=int(tx.get("transactionIndex", "0x0"), 16),
                )
                transactions.append(t)
        return transactions

    def get_gas_price(self, chain: Chain) -> int:
        result = self._rpc_call(chain, "eth_gasPrice")
        return int(result, 16)

    def get_balance(self, chain: Chain, address: str) -> float:
        result = self._rpc_call(chain, "eth_getBalance", [address, "latest"])
        return int(result, 16) / 1e18

    def get_code(self, chain: Chain, address: str) -> str:
        result = self._rpc_call(chain, "eth_getCode", [address, "latest"])
        return result or "0x"

    def is_contract(self, chain: Chain, address: str) -> bool:
        code = self.get_code(chain, address)
        return code not in ("0x", "0x0", "")

    def get_pending_transaction_count(self, chain: Chain) -> int:
        try:
            result = self._rpc_call(chain, "eth_getBlockByNumber", ["pending", False])
            if result:
                return len(result.get("transactions", []))
        except Exception:
            pass
        return 0

    def get_logs(self, chain: Chain, from_block: int, to_block: int,
                 address: Optional[str] = None, topics: Optional[List[str]] = None) -> List[Dict]:
        params: Dict[str, Any] = {
            "fromBlock": hex(from_block),
            "toBlock": hex(to_block),
        }
        if address:
            params["address"] = address
        if topics:
            params["topics"] = topics
        result = self._rpc_call(chain, "eth_getLogs", [params])
        return result or []

    def get_chain_id(self, chain: Chain) -> int:
        result = self._rpc_call(chain, "eth_chainId")
        return int(result, 16)

    def get_peer_count(self, chain: Chain) -> int:
        try:
            result = self._rpc_call(chain, "net_peerCount")
            return int(result, 16)
        except Exception:
            return 0

    def estimate_block_time(self, chain: Chain, sample_blocks: int = 10) -> float:
        latest = self.get_block_number(chain)
        if latest < sample_blocks:
            return 0.0
        block1 = self.get_block_by_number(chain, latest)
        block2 = self.get_block_by_number(chain, latest - sample_blocks)
        time_diff = block1.timestamp - block2.timestamp
        if time_diff <= 0:
            return 0.0
        return time_diff / sample_blocks

    def close(self) -> None:
        self.session.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
