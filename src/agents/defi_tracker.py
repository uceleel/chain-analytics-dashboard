"""DeFi Tracker Agent - Tracks DeFi protocol metrics."""
from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from core.config import AppConfig, get_config
from core.exceptions import AgentError
from core.models import AgentStatus, Chain, DeFiProtocol
from connectors.defi_connector import DeFiConnector, CHAIN_LLAMA_MAP
from storage.database import Database
from utils.math_utils import mean, percentile

logger = logging.getLogger(__name__)


class DeFiTrackerAgent:
    """Tracks DeFi protocol metrics: TVL, volume, yields."""

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        connector: Optional[DeFiConnector] = None,
        database: Optional[Database] = None,
    ):
        self.config = config or get_config()
        self.connector = connector or DeFiConnector(self.config)
        self.database = database
        self._status = AgentStatus.IDLE
        self._last_error: str = ""
        self._start_time: Optional[float] = None
        self._protocols: Dict[str, List[DeFiProtocol]] = {}
        self._yields_cache: Dict[str, List[Dict]] = {}
        self._tvl_cache: Dict[str, float] = {}

    def run(self, chain: Optional[Chain] = None) -> Dict[str, Any]:
        self._status = AgentStatus.RUNNING
        self._start_time = time.time()
        try:
            protocols = self.process(chain)
            self._status = AgentStatus.COMPLETED
            return {
                "chain": chain.value if chain else "all",
                "protocols_tracked": len(protocols),
                "total_tvl": sum(p.tvl for p in protocols),
                "total_volume_24h": sum(p.volume_24h for p in protocols),
                "avg_apy": mean([p.apy for p in protocols if p.apy > 0]) if protocols else 0,
                "elapsed_seconds": round(time.time() - self._start_time, 2),
            }
        except Exception as e:
            self._last_error = str(e)
            self._status = AgentStatus.ERROR
            raise AgentError(f"DeFi tracking failed: {e}")

    def process(self, chain: Optional[Chain] = None) -> List[DeFiProtocol]:
        try:
            all_protocols = self.connector.get_protocols()
            if chain:
                protocols = [p for p in all_protocols if p.chain == chain]
            else:
                protocols = all_protocols

            cache_key = chain.value if chain else "all"
            self._protocols[cache_key] = protocols

            if self.database:
                for p in protocols[:100]:
                    self._save_protocol(p)

            return protocols
        except Exception as e:
            logger.error(f"DeFi tracking error: {e}")
            return []

    def get_tvl(self, chain: Optional[Chain] = None) -> float:
        cache_key = chain.value if chain else "total"
        if cache_key in self._tvl_cache:
            return self._tvl_cache[cache_key]
        try:
            tvl = self.connector.get_tvl(chain)
            self._tvl_cache[cache_key] = tvl
            return tvl
        except Exception as e:
            logger.error(f"TVL fetch error: {e}")
            return 0.0

    def get_yields(self, chain: Optional[Chain] = None, min_tvl: float = 0,
                   min_apy: float = 0, limit: int = 50) -> List[Dict[str, Any]]:
        try:
            cache_key = chain.value if chain else "all"
            if cache_key not in self._yields_cache:
                self._yields_cache[cache_key] = self.connector.get_yields(chain)
            pools = self._yields_cache[cache_key]
            filtered = pools
            if min_tvl > 0:
                filtered = [p for p in filtered if (p.get("tvlUsd", 0) or 0) >= min_tvl]
            if min_apy > 0:
                filtered = [p for p in filtered if (p.get("apy", 0) or 0) >= min_apy]
            filtered.sort(key=lambda p: p.get("tvlUsd", 0) or 0, reverse=True)
            return filtered[:limit]
        except Exception as e:
            logger.error(f"Yield fetch error: {e}")
            return []

    def get_top_protocols(self, chain: Optional[Chain] = None, limit: int = 20) -> List[DeFiProtocol]:
        cache_key = chain.value if chain else "all"
        protocols = self._protocols.get(cache_key, [])
        protocols.sort(key=lambda p: p.tvl, reverse=True)
        return protocols[:limit]

    def get_protocol_summary(self, chain: Optional[Chain] = None) -> Dict[str, Any]:
        cache_key = chain.value if chain else "all"
        protocols = self._protocols.get(cache_key, [])
        if not protocols:
            return {"protocol_count": 0}

        tvls = [p.tvl for p in protocols]
        volumes = [p.volume_24h for p in protocols if p.volume_24h > 0]
        apys = [p.apy for p in protocols if p.apy > 0]

        categories: Dict[str, int] = {}
        for p in protocols:
            cat = p.protocol_type or "unknown"
            categories[cat] = categories.get(cat, 0) + 1

        return {
            "protocol_count": len(protocols),
            "total_tvl": sum(tvls),
            "avg_tvl": mean(tvls),
            "median_tvl": percentile(tvls, 50) if tvls else 0,
            "total_volume_24h": sum(volumes),
            "avg_volume": mean(volumes) if volumes else 0,
            "avg_apy": mean(apys) if apys else 0,
            "top_protocol": max(protocols, key=lambda p: p.tvl).name if protocols else "",
            "categories": categories,
            "growing_count": len([p for p in protocols if p.is_growing]),
            "high_risk_count": len([p for p in protocols if p.risk_score > 50]),
        }

    def get_dex_volume(self, chain: Optional[Chain] = None) -> List[Dict[str, Any]]:
        try:
            return self.connector.get_dex_volume(chain)
        except Exception as e:
            logger.error(f"DEX volume fetch error: {e}")
            return []

    def get_fees(self, chain: Optional[Chain] = None) -> List[Dict[str, Any]]:
        try:
            return self.connector.get_fees(chain)
        except Exception as e:
            logger.error(f"Fees fetch error: {e}")
            return []

    def compare_protocols(self, names: List[str]) -> List[Dict[str, Any]]:
        results = []
        all_protocols = self._protocols.get("all", [])
        for name in names:
            matches = [p for p in all_protocols if p.name.lower() == name.lower()]
            if matches:
                total_tvl = sum(p.tvl for p in matches)
                total_volume = sum(p.volume_24h for p in matches)
                chains = list(set(p.chain.value for p in matches))
                results.append({
                    "name": name,
                    "total_tvl": total_tvl,
                    "total_volume_24h": total_volume,
                    "chains": chains,
                    "avg_apy": mean([p.apy for p in matches if p.apy > 0]),
                    "protocol_type": matches[0].protocol_type,
                })
        return results

    def _save_protocol(self, protocol: DeFiProtocol) -> None:
        try:
            self.database.save_defi_protocol({
                "name": protocol.name,
                "chain": protocol.chain.value,
                "protocol_type": protocol.protocol_type,
                "tvl": protocol.tvl,
                "tvl_change_24h": protocol.tvl_change_24h,
                "volume_24h": protocol.volume_24h,
                "apy": protocol.apy,
                "pool_count": protocol.pool_count,
                "user_count": protocol.user_count,
                "utilization_rate": protocol.utilization_rate,
            })
        except Exception as e:
            logger.error(f"Failed to save protocol {protocol.name}: {e}")

    def status(self) -> Dict[str, Any]:
        elapsed = time.time() - self._start_time if self._start_time else 0
        return {
            "agent": "defi_tracker",
            "status": self._status.value,
            "cached_protocols": sum(len(v) for v in self._protocols.values()),
            "cached_chains": list(self._protocols.keys()),
            "elapsed_seconds": round(elapsed, 2),
            "last_error": self._last_error,
        }

    def reset(self) -> None:
        self._protocols.clear()
        self._yields_cache.clear()
        self._tvl_cache.clear()
        self._status = AgentStatus.IDLE
        self._last_error = ""

    def close(self) -> None:
        self.connector.close()
