"""DeFi data connector (DeFiLlama, Dune Analytics)."""
from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

import requests

from core.config import AppConfig, get_config
from core.exceptions import DeFiAPIError, RateLimitError
from core.models import Chain, DeFiProtocol

logger = logging.getLogger(__name__)

CHAIN_LLAMA_MAP = {
    Chain.ETHEREUM: "Ethereum",
    Chain.BSC: "Binance",
    Chain.POLYGON: "Polygon",
    Chain.ARBITRUM: "Arbitrum",
    Chain.BASE: "Base",
    Chain.OPTIMISM: "Optimism",
}


class DeFiConnector:
    """Connector for DeFi data APIs."""

    def __init__(self, config: Optional[AppConfig] = None):
        self.config = config or get_config()
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})
        self._last_call: Dict[str, float] = {}
        self._min_interval = 0.5

    def _rate_limit(self, key: str) -> None:
        now = time.time()
        last = self._last_call.get(key, 0)
        wait = self._min_interval - (now - last)
        if wait > 0:
            time.sleep(wait)
        self._last_call[key] = time.time()

    def _llama_get(self, path: str, params: Optional[Dict] = None) -> Any:
        url = f"{self.config.defi_api_url}{path}"
        self._rate_limit("llama")
        try:
            resp = self.session.get(url, params=params, timeout=self.config.request_timeout)
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.RequestException as e:
            raise DeFiAPIError(f"DeFiLlama API error: {e}")

    def _dune_get(self, path: str, params: Optional[Dict] = None) -> Any:
        url = f"{self.config.dune_api_url}{path}"
        self._rate_limit("dune")
        headers = {}
        if self.config.dune_api_key:
            headers["X-Dune-API-Key"] = self.config.dune_api_key
        try:
            resp = self.session.get(url, params=params, headers=headers, timeout=self.config.request_timeout)
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.RequestException as e:
            raise DeFiAPIError(f"Dune API error: {e}")

    def get_protocols(self) -> List[DeFiProtocol]:
        data = self._llama_get("/protocols")
        if not isinstance(data, list):
            return []
        protocols = []
        for p in data:
            chains_raw = p.get("chains", [])
            for chain_name in chains_raw:
                chain_enum = self._llama_chain_to_enum(chain_name)
                if chain_enum:
                    tvl = p.get("chainTvls", {}).get(chain_name, 0)
                    protocols.append(DeFiProtocol(
                        name=p.get("name", ""),
                        chain=chain_enum,
                        protocol_type=p.get("category", ""),
                        tvl=tvl or 0,
                        tvl_change_24h=p.get("change_1d", 0) or 0,
                        tvl_change_7d=p.get("change_7d", 0) or 0,
                        volume_24h=p.get("dailyVolume", 0) or 0,
                        volume_7d=p.get("weeklyVolume", 0) or 0,
                        apy=p.get("apy", 0) or 0,
                        pool_count=p.get("pools", 0) or 0,
                        url=p.get("url", ""),
                        chains=chains_raw,
                    ))
        return protocols

    def get_protocol(self, slug: str) -> Dict[str, Any]:
        return self._llama_get(f"/protocol/{slug}")

    def get_tvl(self, chain: Optional[Chain] = None) -> float:
        if chain:
            chain_name = CHAIN_LLAMA_MAP.get(chain, "")
            data = self._llama_get(f"/v2/historicalChainTvl/{chain_name}")
        else:
            data = self._llama_get("/v2/historicalTvl")
        if isinstance(data, list) and data:
            return data[-1].get("tvl", 0)
        return 0

    def get_chain_tvl_history(self, chain: Chain, days: int = 30) -> List[Dict[str, Any]]:
        chain_name = CHAIN_LLAMA_MAP.get(chain, "")
        data = self._llama_get(f"/v2/historicalChainTvl/{chain_name}")
        if isinstance(data, list):
            return data[-days:]
        return []

    def get_yields(self, chain: Optional[Chain] = None) -> List[Dict[str, Any]]:
        data = self._llama_get("/pools")
        pools = data.get("data", []) if isinstance(data, dict) else []
        if chain:
            chain_name = CHAIN_LLAMA_MAP.get(chain, "")
            pools = [p for p in pools if p.get("chain", "") == chain_name]
        return pools

    def get_stablecoins(self) -> List[Dict[str, Any]]:
        data = self._llama_get("/stablecoins")
        return data.get("peggedAssets", []) if isinstance(data, dict) else []

    def get_dex_volume(self, chain: Optional[Chain] = None) -> List[Dict[str, Any]]:
        data = self._llama_get("/overview/dexs")
        dexs = data.get("protocols", []) if isinstance(data, dict) else []
        if chain:
            chain_name = CHAIN_LLAMA_MAP.get(chain, "")
            dexs = [d for d in dexs if chain_name in d.get("chains", [])]
        return dexs

    def get_fees(self, chain: Optional[Chain] = None) -> List[Dict[str, Any]]:
        data = self._llama_get("/overview/fees")
        protocols = data.get("protocols", []) if isinstance(data, dict) else []
        if chain:
            chain_name = CHAIN_LLAMA_MAP.get(chain, "")
            protocols = [p for p in protocols if chain_name in p.get("chains", [])]
        return protocols

    def get_tvl_ranking(self, chain: Optional[Chain] = None, limit: int = 50) -> List[Dict[str, Any]]:
        protocols = self.get_protocols()
        if chain:
            protocols = [p for p in protocols if p.chain == chain]
        protocols.sort(key=lambda p: p.tvl, reverse=True)
        return [
            {"name": p.name, "tvl": p.tvl, "chain": p.chain.value, "type": p.protocol_type}
            for p in protocols[:limit]
        ]

    def get_dune_query_result(self, query_id: int) -> Dict[str, Any]:
        return self._dune_get(f"/query/{query_id}/results")

    def _llama_chain_to_enum(self, chain_name: str) -> Optional[Chain]:
        reverse = {v: k for k, v in CHAIN_LLAMA_MAP.items()}
        return reverse.get(chain_name)

    def close(self) -> None:
        self.session.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
