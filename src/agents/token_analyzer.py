"""Token Analyzer Agent - Token flow analysis, holder changes, supply dynamics."""
from __future__ import annotations

import logging
import time
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional

from core.config import AppConfig, get_config
from core.exceptions import AgentError
from core.models import AgentStatus, Chain, TokenFlow, TokenTransfer
from connectors.explorer_connector import ExplorerConnector
from storage.database import Database
from utils.math_utils import mean, median, std_dev, gini_coefficient

logger = logging.getLogger(__name__)


class TokenAnalyzerAgent:
    """Token flow analysis, holder changes, supply dynamics."""

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        explorer: Optional[ExplorerConnector] = None,
        database: Optional[Database] = None,
    ):
        self.config = config or get_config()
        self.explorer = explorer or ExplorerConnector(self.config)
        self.database = database
        self._status = AgentStatus.IDLE
        self._last_error: str = ""
        self._start_time: Optional[float] = None
        self._token_flows: Dict[str, TokenFlow] = {}
        self._transfer_cache: Dict[str, List[TokenTransfer]] = {}

    def run(self, chain: Chain, address: str, token_address: Optional[str] = None) -> Dict[str, Any]:
        self._status = AgentStatus.RUNNING
        self._start_time = time.time()
        try:
            flow = self.process(chain, address, token_address)
            self._status = AgentStatus.COMPLETED
            return {
                "chain": chain.value,
                "token": flow.token_symbol,
                "net_flow": flow.net_flow,
                "transfer_count": flow.transfer_count,
                "holder_count": flow.holder_count,
                "is_accumulating": flow.is_accumulating,
                "elapsed_seconds": round(time.time() - self._start_time, 2),
            }
        except Exception as e:
            self._last_error = str(e)
            self._status = AgentStatus.ERROR
            raise AgentError(f"Token analysis failed: {e}")

    def process(self, chain: Chain, address: str, token_address: Optional[str] = None) -> TokenFlow:
        try:
            transfers = self.explorer.get_erc20_transfers(
                chain, address, contract_address=token_address
            )
            cache_key = f"{chain.value}:{address}:{token_address or 'all'}"
            self._transfer_cache[cache_key] = transfers

            flow = self._analyze_transfers(chain, transfers, token_address or "")
            self._token_flows[cache_key] = flow

            if self.database:
                self._save_token_flow(flow)

            return flow
        except Exception as e:
            logger.error(f"Token analysis error: {e}")
            return TokenFlow(
                token_address=token_address or "",
                token_symbol="UNKNOWN",
                chain=chain,
            )

    def _analyze_transfers(self, chain: Chain, transfers: List[TokenTransfer],
                           token_address: str) -> TokenFlow:
        if not transfers:
            return TokenFlow(
                token_address=token_address,
                token_symbol="UNKNOWN",
                chain=chain,
            )

        total_inflow = 0.0
        total_outflow = 0.0
        senders: set = set()
        receivers: set = set()
        values = []
        largest = 0.0
        token_symbol = transfers[0].token_symbol if transfers else ""
        token_name = transfers[0].token_name if transfers else ""

        for t in transfers:
            v = t.value_formatted
            values.append(v)
            if v > largest:
                largest = v
            senders.add(t.from_address)
            receivers.add(t.to_address)
            total_outflow += v
            total_inflow += v

        net_flow = total_inflow - total_outflow
        avg_size = mean(values) if values else 0

        flow = TokenFlow(
            token_address=token_address or transfers[0].token_address,
            token_symbol=token_symbol,
            chain=chain,
            total_inflow=total_inflow,
            total_outflow=total_outflow,
            net_flow=net_flow,
            unique_senders=len(senders),
            unique_receivers=len(receivers),
            transfer_count=len(transfers),
            avg_transfer_size=avg_size,
            largest_transfer=largest,
            supply=0,
            circulating_supply=0,
            holder_changes_24h={
                "new_holders": len(receivers - senders),
                "departed": len(senders - receivers),
                "net_change": len(receivers - senders) - len(senders - receivers),
            },
        )
        return flow

    def analyze_multiple_tokens(self, chain: Chain, address: str,
                                token_addresses: List[str]) -> List[TokenFlow]:
        flows = []
        for token_addr in token_addresses:
            try:
                flow = self.process(chain, address, token_addr)
                flows.append(flow)
            except Exception as e:
                logger.warning(f"Failed to analyze token {token_addr}: {e}")
        return flows

    def get_transfer_statistics(self, chain: Chain, address: str,
                                token_address: Optional[str] = None) -> Dict[str, Any]:
        cache_key = f"{chain.value}:{address}:{token_address or 'all'}"
        transfers = self._transfer_cache.get(cache_key, [])
        if not transfers:
            return {"transfer_count": 0}

        values = [t.value_formatted for t in transfers]
        return {
            "transfer_count": len(transfers),
            "total_volume": sum(values),
            "mean_transfer": mean(values),
            "median_transfer": median(values),
            "std_dev": std_dev(values),
            "min_transfer": min(values),
            "max_transfer": max(values),
            "unique_senders": len(set(t.from_address for t in transfers)),
            "unique_receivers": len(set(t.to_address for t in transfers)),
            "unique_tokens": len(set(t.token_address for t in transfers)),
        }

    def get_concentration_metrics(self, chain: Chain, address: str,
                                  token_address: Optional[str] = None) -> Dict[str, Any]:
        cache_key = f"{chain.value}:{address}:{token_address or 'all'}"
        transfers = self._transfer_cache.get(cache_key, [])
        if not transfers:
            return {"gini": 0, "top_holders_pct": 0}

        holder_balances: Dict[str, float] = defaultdict(float)
        for t in transfers:
            holder_balances[t.to_address] += t.value_formatted
            holder_balances[t.from_address] -= t.value_formatted

        balances = [max(0, v) for v in holder_balances.values()]
        balances.sort(reverse=True)
        total = sum(balances) if balances else 1

        top_10_pct = sum(balances[:max(1, len(balances) // 10)]) / total * 100 if total > 0 else 0
        gini = gini_coefficient(balances) if len(balances) >= 2 else 0

        return {
            "holder_count": len([b for b in balances if b > 0]),
            "gini_coefficient": gini,
            "top_10_pct": top_10_pct,
            "top_5_holders": [
                {"address": addr, "balance": max(0, bal)}
                for addr, bal in sorted(holder_balances.items(), key=lambda x: x[1], reverse=True)[:5]
            ],
        }

    def detect_unusual_flows(self, chain: Chain, threshold_std: float = 2.0) -> List[Dict[str, Any]]:
        unusual = []
        for key, flow in self._token_flows.items():
            if not key.startswith(chain.value):
                continue
            if flow.avg_transfer_size > 0 and flow.largest_transfer > flow.avg_transfer_size * threshold_std:
                unusual.append({
                    "token": flow.token_symbol,
                    "largest_transfer": flow.largest_transfer,
                    "avg_size": flow.avg_transfer_size,
                    "ratio": flow.largest_transfer / flow.avg_transfer_size if flow.avg_transfer_size > 0 else 0,
                })
        return unusual

    def _save_token_flow(self, flow: TokenFlow) -> None:
        try:
            self.database.save_token_flow({
                "token_address": flow.token_address,
                "token_symbol": flow.token_symbol,
                "chain": flow.chain.value,
                "total_inflow": flow.total_inflow,
                "total_outflow": flow.total_outflow,
                "net_flow": flow.net_flow,
                "transfer_count": flow.transfer_count,
                "holder_count": flow.holder_count,
                "supply": flow.supply,
            })
        except Exception as e:
            logger.error(f"Failed to save token flow: {e}")

    def status(self) -> Dict[str, Any]:
        elapsed = time.time() - self._start_time if self._start_time else 0
        return {
            "agent": "token_analyzer",
            "status": self._status.value,
            "cached_flows": len(self._token_flows),
            "cached_transfers": sum(len(v) for v in self._transfer_cache.values()),
            "elapsed_seconds": round(elapsed, 2),
            "last_error": self._last_error,
        }

    def get_flow(self, chain: Chain, address: str, token_address: Optional[str] = None) -> Optional[TokenFlow]:
        cache_key = f"{chain.value}:{address}:{token_address or 'all'}"
        return self._token_flows.get(cache_key)

    def get_all_flows(self) -> List[TokenFlow]:
        return list(self._token_flows.values())

    def reset(self) -> None:
        self._token_flows.clear()
        self._transfer_cache.clear()
        self._status = AgentStatus.IDLE
        self._last_error = ""

    def close(self) -> None:
        self.explorer.close()
