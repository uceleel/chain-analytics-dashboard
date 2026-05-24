"""Configuration for ChainAnalyticsDashboard."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.models import Chain


@dataclass
class ChainConfig:
    """Configuration for a single chain."""
    chain: Chain
    rpc_url: str = ""
    explorer_api_url: str = ""
    explorer_api_key: str = ""
    ws_url: str = ""
    chain_id: int = 0
    native_token: str = ""
    block_time: float = 0.0
    confirmations_required: int = 12
    enabled: bool = True

    @property
    def has_explorer(self) -> bool:
        return bool(self.explorer_api_url and self.explorer_api_key)


@dataclass
class DatabaseConfig:
    """Database configuration."""
    url: str = "sqlite:///chain_analytics.db"
    echo: bool = False
    pool_size: int = 5
    max_overflow: int = 10

    @property
    def is_sqlite(self) -> bool:
        return self.url.startswith("sqlite")


@dataclass
class AlertConfig:
    """Alert thresholds configuration."""
    whale_threshold_eth: float = 100.0
    whale_threshold_bnb: float = 500.0
    whale_threshold_matic: float = 10000.0
    gas_alert_multiplier: float = 2.0
    tps_alert_minimum: float = 1.0
    wash_trade_min_transfers: int = 5
    wash_trade_time_window: int = 300  # seconds
    mev_value_threshold: float = 1.0
    congestion_alert_pending: int = 50000

    def get_whale_threshold(self, chain: Chain) -> float:
        thresholds = {
            Chain.ETHEREUM: self.whale_threshold_eth,
            Chain.BSC: self.whale_threshold_bnb,
            Chain.POLYGON: self.whale_threshold_matic,
            Chain.ARBITRUM: self.whale_threshold_eth,
            Chain.BASE: self.whale_threshold_eth,
            Chain.OPTIMISM: self.whale_threshold_eth,
        }
        return thresholds.get(chain, self.whale_threshold_eth)


@dataclass
class AppConfig:
    """Main application configuration."""
    app_name: str = "ChainAnalyticsDashboard"
    version: str = "1.0.0"
    debug: bool = False
    log_level: str = "INFO"
    web_host: str = "0.0.0.0"
    web_port: int = 5000
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    alerts: AlertConfig = field(default_factory=AlertConfig)
    chains: Dict[str, ChainConfig] = field(default_factory=dict)
    defi_api_url: str = "https://api.llama.fi"
    dune_api_url: str = "https://api.dune.com/api/v1"
    dune_api_key: str = ""
    indexing_batch_size: int = 100
    max_concurrent_requests: int = 10
    request_timeout: int = 30
    retry_attempts: int = 3
    retry_delay: float = 1.0
    report_interval: int = 3600
    monitor_interval: int = 60

    @classmethod
    def default(cls) -> AppConfig:
        config = cls()
        default_chains = {
            "ethereum": ChainConfig(
                chain=Chain.ETHEREUM,
                rpc_url=os.getenv("ETH_RPC_URL", "https://eth.llamarpc.com"),
                explorer_api_url="https://api.etherscan.io/api",
                explorer_api_key=os.getenv("ETHERSCAN_API_KEY", ""),
                chain_id=1,
                native_token="ETH",
                block_time=12.0,
            ),
            "bsc": ChainConfig(
                chain=Chain.BSC,
                rpc_url=os.getenv("BSC_RPC_URL", "https://bsc-dataseed.binance.org"),
                explorer_api_url="https://api.bscscan.com/api",
                explorer_api_key=os.getenv("BSCSCAN_API_KEY", ""),
                chain_id=56,
                native_token="BNB",
                block_time=3.0,
            ),
            "polygon": ChainConfig(
                chain=Chain.POLYGON,
                rpc_url=os.getenv("POLYGON_RPC_URL", "https://polygon-rpc.com"),
                explorer_api_url="https://api.polygonscan.com/api",
                explorer_api_key=os.getenv("POLYGONSCAN_API_KEY", ""),
                chain_id=137,
                native_token="MATIC",
                block_time=2.0,
            ),
            "arbitrum": ChainConfig(
                chain=Chain.ARBITRUM,
                rpc_url=os.getenv("ARBITRUM_RPC_URL", "https://arb1.arbitrum.io/rpc"),
                explorer_api_url="https://api.arbiscan.io/api",
                explorer_api_key=os.getenv("ARBISCAN_API_KEY", ""),
                chain_id=42161,
                native_token="ETH",
                block_time=0.25,
            ),
            "base": ChainConfig(
                chain=Chain.BASE,
                rpc_url=os.getenv("BASE_RPC_URL", "https://mainnet.base.org"),
                explorer_api_url="https://api.basescan.org/api",
                explorer_api_key=os.getenv("BASESCAN_API_KEY", ""),
                chain_id=8453,
                native_token="ETH",
                block_time=2.0,
            ),
            "optimism": ChainConfig(
                chain=Chain.OPTIMISM,
                rpc_url=os.getenv("OPTIMISM_RPC_URL", "https://mainnet.optimism.io"),
                explorer_api_url="https://api-optimistic.etherscan.io/api",
                explorer_api_key=os.getenv("OPTIMISM_API_KEY", ""),
                chain_id=10,
                native_token="ETH",
                block_time=2.0,
            ),
        }
        config.chains = default_chains
        return config

    def get_chain_config(self, chain: Chain) -> Optional[ChainConfig]:
        for cfg in self.chains.values():
            if cfg.chain == chain:
                return cfg
        return None

    def get_enabled_chains(self) -> List[ChainConfig]:
        return [c for c in self.chains.values() if c.enabled]


# Global config singleton
_config: Optional[AppConfig] = None


def get_config() -> AppConfig:
    global _config
    if _config is None:
        _config = AppConfig.default()
    return _config


def set_config(config: AppConfig) -> None:
    global _config
    _config = config


def reset_config() -> None:
    global _config
    _config = None
