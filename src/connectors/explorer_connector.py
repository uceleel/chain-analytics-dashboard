"""Blockchain explorer API connector (Etherscan, BscScan, PolygonScan, etc.)."""
from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

import requests

from core.config import AppConfig, get_config
from core.exceptions import ExplorerAPIError, RateLimitError
from core.models import Chain, TokenTransfer

logger = logging.getLogger(__name__)

EXPLORER_MAP = {
    Chain.ETHEREUM: ("ethereum", "ETHERSCAN_API_KEY"),
    Chain.BSC: ("bsc", "BSCSCAN_API_KEY"),
    Chain.POLYGON: ("polygon", "POLYGONSCAN_API_KEY"),
    Chain.ARBITRUM: ("arbitrum", "ARBISCAN_API_KEY"),
    Chain.BASE: ("base", "BASESCAN_API_KEY"),
    Chain.OPTIMISM: ("optimism", "OPTIMISM_API_KEY"),
}


class ExplorerConnector:
    """Connector for blockchain explorer APIs."""

    def __init__(self, config: Optional[AppConfig] = None):
        self.config = config or get_config()
        self.session = requests.Session()
        self._last_call: Dict[str, float] = {}
        self._min_interval = 0.25  # rate limit

    def _get_chain_config(self, chain: Chain):
        return self.config.get_chain_config(chain)

    def _rate_limit(self, chain_key: str) -> None:
        now = time.time()
        last = self._last_call.get(chain_key, 0)
        wait = self._min_interval - (now - last)
        if wait > 0:
            time.sleep(wait)
        self._last_call[chain_key] = time.time()

    def _api_call(self, chain: Chain, params: Dict[str, Any]) -> Any:
        chain_config = self._get_chain_config(chain)
        if not chain_config or not chain_config.explorer_api_url:
            raise ExplorerAPIError(f"No explorer configured for {chain.value}")

        self._rate_limit(chain.value)
        if chain_config.explorer_api_key:
            params["apikey"] = chain_config.explorer_api_key

        try:
            resp = self.session.get(
                chain_config.explorer_api_url,
                params=params,
                timeout=self.config.request_timeout,
            )
            resp.raise_for_status()
            data = resp.json()

            if data.get("status") == "0" and "rate limit" in data.get("message", "").lower():
                raise RateLimitError(f"Rate limited on {chain.value} explorer")
            return data
        except requests.exceptions.RequestException as e:
            raise ExplorerAPIError(f"Explorer API error: {e}")

    def get_normal_transactions(
        self,
        chain: Chain,
        address: str,
        start_block: int = 0,
        end_block: int = 99999999,
        page: int = 1,
        offset: int = 100,
        sort: str = "desc",
    ) -> List[Dict[str, Any]]:
        params = {
            "module": "account",
            "action": "txlist",
            "address": address,
            "startblock": start_block,
            "endblock": end_block,
            "page": page,
            "offset": offset,
            "sort": sort,
        }
        data = self._api_call(chain, params)
        return data.get("result", []) if isinstance(data.get("result"), list) else []

    def get_internal_transactions(
        self,
        chain: Chain,
        address: str,
        start_block: int = 0,
        end_block: int = 99999999,
        page: int = 1,
        offset: int = 100,
    ) -> List[Dict[str, Any]]:
        params = {
            "module": "account",
            "action": "txlistinternal",
            "address": address,
            "startblock": start_block,
            "endblock": end_block,
            "page": page,
            "offset": offset,
        }
        data = self._api_call(chain, params)
        return data.get("result", []) if isinstance(data.get("result"), list) else []

    def get_erc20_transfers(
        self,
        chain: Chain,
        address: str,
        contract_address: Optional[str] = None,
        start_block: int = 0,
        end_block: int = 99999999,
        page: int = 1,
        offset: int = 100,
    ) -> List[TokenTransfer]:
        params = {
            "module": "account",
            "action": "tokentx",
            "address": address,
            "startblock": start_block,
            "endblock": end_block,
            "page": page,
            "offset": offset,
        }
        if contract_address:
            params["contractaddress"] = contract_address
        data = self._api_call(chain, params)
        results = data.get("result", [])
        if not isinstance(results, list):
            return []
        transfers = []
        for r in results:
            try:
                transfers.append(TokenTransfer(
                    token_address=r.get("contractAddress", ""),
                    from_address=r.get("from", ""),
                    to_address=r.get("to", ""),
                    value=float(r.get("value", 0)),
                    token_symbol=r.get("tokenSymbol", ""),
                    token_name=r.get("tokenName", ""),
                    token_decimals=int(r.get("tokenDecimal", 18)),
                    transaction_hash=r.get("hash", ""),
                    block_number=int(r.get("blockNumber", 0)),
                    timestamp=int(r.get("timeStamp", 0)),
                    chain=chain,
                ))
            except (ValueError, TypeError):
                continue
        return transfers

    def get_erc721_transfers(
        self,
        chain: Chain,
        address: str,
        contract_address: Optional[str] = None,
        start_block: int = 0,
        end_block: int = 99999999,
        page: int = 1,
        offset: int = 100,
    ) -> List[Dict[str, Any]]:
        params = {
            "module": "account",
            "action": "tokennfttx",
            "address": address,
            "startblock": start_block,
            "endblock": end_block,
            "page": page,
            "offset": offset,
        }
        if contract_address:
            params["contractaddress"] = contract_address
        data = self._api_call(chain, params)
        return data.get("result", []) if isinstance(data.get("result"), list) else []

    def get_gas_price(self, chain: Chain) -> Dict[str, Any]:
        params = {"module": "gastracker", "action": "gasoracle"}
        data = self._api_call(chain, params)
        result = data.get("result", {})
        if isinstance(result, dict):
            return {
                "safe_low": float(result.get("SafeGasPrice", 0)),
                "standard": float(result.get("ProposeGasPrice", 0)),
                "fast": float(result.get("FastGasPrice", 0)),
                "base_fee": float(result.get("suggestBaseFee", 0)),
            }
        return {"safe_low": 0, "standard": 0, "fast": 0, "base_fee": 0}

    def get_eth_supply(self, chain: Chain) -> Optional[float]:
        params = {"module": "stats", "action": "ethsupply"}
        data = self._api_call(chain, params)
        result = data.get("result")
        if isinstance(result, str):
            return float(result) / 1e18
        return None

    def get_eth_price(self, chain: Chain) -> Dict[str, float]:
        params = {"module": "stats", "action": "ethprice"}
        data = self._api_call(chain, params)
        result = data.get("result", {})
        if isinstance(result, dict):
            return {
                "ethusd": float(result.get("ethusd", 0)),
                "ethbtc": float(result.get("ethbtc", 0)),
            }
        return {"ethusd": 0, "ethbtc": 0}

    def get_contract_abi(self, chain: Chain, address: str) -> Optional[str]:
        params = {"module": "contract", "action": "getabi", "address": address}
        data = self._api_call(chain, params)
        if data.get("status") == "1":
            return data.get("result")
        return None

    def get_block_countdown(self, chain: Chain, block_number: int) -> Dict[str, Any]:
        params = {"module": "block", "action": "getblockcountdown", "blockno": block_number}
        data = self._api_call(chain, params)
        result = data.get("result", {})
        if isinstance(result, dict):
            return {
                "current_block": int(result.get("CurrentBlock", 0)),
                "countdown_block": int(result.get("CountdownBlock", 0)),
                "remaining": int(result.get("RemainingBlock", 0)),
                "estimate_time_in_sec": int(result.get("EstimateTimeInSec", 0)),
            }
        return {}

    def get_logs_by_topic(
        self,
        chain: Chain,
        address: str,
        topic0: str,
        from_block: int = 0,
        to_block: int = 99999999,
        page: int = 1,
        offset: int = 100,
    ) -> List[Dict[str, Any]]:
        params = {
            "module": "logs",
            "action": "getLogs",
            "address": address,
            "topic0": topic0,
            "fromBlock": from_block,
            "toBlock": to_block,
            "page": page,
            "offset": offset,
        }
        data = self._api_call(chain, params)
        return data.get("result", []) if isinstance(data.get("result"), list) else []

    def get_token_info(self, chain: Chain, contract_address: str) -> Dict[str, Any]:
        params = {
            "module": "token",
            "action": "tokeninfo",
            "contractaddress": contract_address,
        }
        try:
            data = self._api_call(chain, params)
            result = data.get("result", [])
            if isinstance(result, list) and result:
                return result[0]
        except Exception:
            pass
        return {}

    def get_daily_tx_count(self, chain: Chain, start_date: str, end_date: str, sort: str = "asc") -> List[Dict]:
        params = {
            "module": "stats",
            "action": "dailytx",
            "startdate": start_date,
            "enddate": end_date,
            "sort": sort,
        }
        data = self._api_call(chain, params)
        return data.get("result", []) if isinstance(data.get("result"), list) else []

    def close(self) -> None:
        self.session.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
