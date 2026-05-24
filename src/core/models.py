"""Core data models for ChainAnalyticsDashboard."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class Chain(Enum):
    ETHEREUM = "ethereum"
    BSC = "bsc"
    POLYGON = "polygon"
    ARBITRUM = "arbitrum"
    BASE = "base"
    OPTIMISM = "optimism"


class PatternType(Enum):
    WHALE_MOVEMENT = "whale_movement"
    WASH_TRADING = "wash_trading"
    MEV = "mev"
    ARBITRAGE = "arbitrage"
    FLASH_LOAN = "flash_loan"
    SANDWICH = "sandwich"
    TOKEN_DUMP = "token_dump"
    ACCUMULATION = "accumulation"


class AgentStatus(Enum):
    IDLE = "idle"
    RUNNING = "running"
    COMPLETED = "completed"
    ERROR = "error"
    PAUSED = "paused"


class ReportType(Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    CUSTOM = "custom"
    ALERT = "alert"


class Severity(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class BlockInfo:
    """Represents a blockchain block."""
    number: int
    hash: str
    parent_hash: str
    timestamp: int
    gas_used: int
    gas_limit: int
    base_fee: Optional[int] = None
    transaction_count: int = 0
    chain: Chain = Chain.ETHEREUM
    miner: str = ""
    extra_data: str = ""

    @property
    def datetime(self) -> datetime:
        return datetime.fromtimestamp(self.timestamp)

    @property
    def gas_utilization(self) -> float:
        if self.gas_limit == 0:
            return 0.0
        return self.gas_used / self.gas_limit


@dataclass
class Transaction:
    """Represents a blockchain transaction."""
    hash: str
    from_address: str
    to_address: str
    value: float
    gas: int
    gas_price: int
    gas_used: int
    block_number: int
    timestamp: int
    chain: Chain = Chain.ETHEREUM
    status: bool = True
    method_id: str = ""
    nonce: int = 0
    input_data: str = "0x"
    transaction_index: int = 0
    contract_address: Optional[str] = None

    @property
    def gas_fee(self) -> float:
        return (self.gas_used * self.gas_price) / 1e18

    @property
    def value_eth(self) -> float:
        return self.value / 1e18

    @property
    def datetime(self) -> datetime:
        return datetime.fromtimestamp(self.timestamp)


@dataclass
class TokenTransfer:
    """Represents a token transfer event."""
    token_address: str
    from_address: str
    to_address: str
    value: float
    token_symbol: str = ""
    token_name: str = ""
    token_decimals: int = 18
    transaction_hash: str = ""
    block_number: int = 0
    timestamp: int = 0
    chain: Chain = Chain.ETHEREUM

    @property
    def value_formatted(self) -> float:
        return self.value / (10 ** self.token_decimals)


@dataclass
class ChainMetrics:
    """Aggregated metrics for a blockchain."""
    chain: Chain
    block_number: int = 0
    block_time: float = 0.0
    tps: float = 0.0
    gas_price: float = 0.0
    base_fee: float = 0.0
    pending_transactions: int = 0
    total_transactions_24h: int = 0
    unique_addresses_24h: int = 0
    timestamp: datetime = field(default_factory=datetime.utcnow)
    network_hashrate: Optional[float] = None
    difficulty: Optional[float] = None
    total_supply: Optional[float] = None
    market_cap: Optional[float] = None

    @property
    def health_score(self) -> float:
        score = 100.0
        if self.block_time > 15:
            score -= min(30, (self.block_time - 15) * 3)
        if self.gas_price > 100:
            score -= min(20, (self.gas_price - 100) * 0.2)
        if self.pending_transactions > 10000:
            score -= min(20, (self.pending_transactions - 10000) * 0.002)
        return max(0.0, min(100.0, score))


@dataclass
class TransactionPattern:
    """Detected transaction pattern."""
    pattern_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    pattern_type: PatternType = PatternType.WHALE_MOVEMENT
    chain: Chain = Chain.ETHEREUM
    description: str = ""
    severity: Severity = Severity.LOW
    transactions: List[str] = field(default_factory=list)
    addresses: List[str] = field(default_factory=list)
    total_value: float = 0.0
    confidence: float = 0.0
    detected_at: datetime = field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = field(default_factory=dict)
    block_numbers: List[int] = field(default_factory=list)

    @property
    def is_critical(self) -> bool:
        return self.severity in (Severity.HIGH, Severity.CRITICAL)


@dataclass
class NetworkHealth:
    """Network health assessment."""
    chain: Chain
    health_score: float = 0.0
    tps: float = 0.0
    avg_block_time: float = 0.0
    avg_gas_price: float = 0.0
    congestion_level: str = "low"
    pending_tx_count: int = 0
    mempool_size: int = 0
    uncle_rate: float = 0.0
    validator_count: int = 0
    network_uptime: float = 100.0
    latency_ms: float = 0.0
    last_block_time: datetime = field(default_factory=datetime.utcnow)
    gas_trend: str = "stable"
    tps_trend: str = "stable"
    recommendations: List[str] = field(default_factory=list)

    @property
    def is_healthy(self) -> bool:
        return self.health_score >= 70.0

    @property
    def status_label(self) -> str:
        if self.health_score >= 90:
            return "excellent"
        elif self.health_score >= 70:
            return "good"
        elif self.health_score >= 50:
            return "degraded"
        return "critical"


@dataclass
class TokenFlow:
    """Token flow analysis."""
    token_address: str
    token_symbol: str
    chain: Chain
    total_inflow: float = 0.0
    total_outflow: float = 0.0
    net_flow: float = 0.0
    unique_senders: int = 0
    unique_receivers: int = 0
    transfer_count: int = 0
    avg_transfer_size: float = 0.0
    largest_transfer: float = 0.0
    holder_count: int = 0
    top_holders: List[Dict[str, Any]] = field(default_factory=list)
    supply: float = 0.0
    circulating_supply: float = 0.0
    holder_changes_24h: Dict[str, int] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.utcnow)

    @property
    def flow_ratio(self) -> float:
        if self.total_outflow == 0:
            return float("inf") if self.total_inflow > 0 else 0.0
        return self.total_inflow / self.total_outflow

    @property
    def is_accumulating(self) -> bool:
        return self.net_flow > 0 and self.unique_senders < self.unique_receivers


@dataclass
class DeFiProtocol:
    """DeFi protocol metrics."""
    name: str
    chain: Chain
    protocol_type: str = ""
    tvl: float = 0.0
    tvl_change_24h: float = 0.0
    tvl_change_7d: float = 0.0
    volume_24h: float = 0.0
    volume_7d: float = 0.0
    apy: float = 0.0
    apy_base: float = 0.0
    apy_reward: float = 0.0
    pool_count: int = 0
    user_count: int = 0
    total_borrowed: float = 0.0
    total_supplied: float = 0.0
    utilization_rate: float = 0.0
    fee_volume_24h: float = 0.0
    revenue_24h: float = 0.0
    url: str = ""
    logo: str = ""
    chains: List[str] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.utcnow)

    @property
    def is_growing(self) -> bool:
        return self.tvl_change_24h > 0 and self.volume_24h > 0

    @property
    def risk_score(self) -> float:
        score = 0.0
        if self.tvl < 1_000_000:
            score += 30
        elif self.tvl < 10_000_000:
            score += 15
        if self.utilization_rate > 0.9:
            score += 25
        if self.apy > 100:
            score += 20
        if self.user_count < 100:
            score += 15
        return min(100.0, score)


@dataclass
class GasEstimate:
    """Gas price estimation."""
    chain: Chain
    safe_low: float = 0.0
    standard: float = 0.0
    fast: float = 0.0
    instant: float = 0.0
    base_fee: float = 0.0
    priority_fee: float = 0.0
    timestamp: datetime = field(default_factory=datetime.utcnow)
    prediction_1h: float = 0.0
    prediction_4h: float = 0.0
    prediction_24h: float = 0.0
    trend: str = "stable"
    confidence: float = 0.0


@dataclass
class WhaleAlert:
    """Whale transaction alert."""
    alert_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    chain: Chain = Chain.ETHEREUM
    address: str = ""
    transaction_hash: str = ""
    value: float = 0.0
    direction: str = ""  # "in" or "out"
    counterparty: str = ""
    token: str = ""
    timestamp: datetime = field(default_factory=datetime.utcnow)
    is_exchange: bool = False
    exchange_name: str = ""
    severity: Severity = Severity.MEDIUM
    context: str = ""


@dataclass
class AnalyticsReport:
    """Generated analytics report."""
    report_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    report_type: ReportType = ReportType.DAILY
    chain: Chain = Chain.ETHEREUM
    title: str = ""
    summary: str = ""
    chain_metrics: Optional[ChainMetrics] = None
    network_health: Optional[NetworkHealth] = None
    patterns: List[TransactionPattern] = field(default_factory=list)
    token_flows: List[TokenFlow] = field(default_factory=list)
    defi_protocols: List[DeFiProtocol] = field(default_factory=list)
    whale_alerts: List[WhaleAlert] = field(default_factory=list)
    gas_estimate: Optional[GasEstimate] = None
    insights: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    generated_at: datetime = field(default_factory=datetime.utcnow)
    period_start: Optional[datetime] = None
    period_end: Optional[datetime] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def total_patterns(self) -> int:
        return len(self.patterns)

    @property
    def critical_alerts(self) -> List[TransactionPattern]:
        return [p for p in self.patterns if p.is_critical]

    @property
    def total_whale_volume(self) -> float:
        return sum(a.value for a in self.whale_alerts)

    @property
    def total_tvl(self) -> float:
        return sum(p.tvl for p in self.defi_protocols)


@dataclass
class IndexerState:
    """Tracks indexer progress."""
    chain: Chain
    last_block: int = 0
    last_sync: datetime = field(default_factory=datetime.utcnow)
    total_transactions: int = 0
    total_blocks: int = 0
    status: AgentStatus = AgentStatus.IDLE
    errors: int = 0
    last_error: str = ""

    @property
    def blocks_behind(self) -> int:
        """Estimated blocks behind (requires current block)."""
        return 0  # Calculated externally

    def advance(self, block_number: int, tx_count: int = 0) -> None:
        self.last_block = block_number
        self.last_sync = datetime.utcnow()
        self.total_transactions += tx_count
        self.total_blocks += 1


@dataclass
class DashboardData:
    """Data for the web dashboard."""
    chains: List[ChainMetrics] = field(default_factory=list)
    health: List[NetworkHealth] = field(default_factory=list)
    patterns: List[TransactionPattern] = field(default_factory=list)
    tokens: List[TokenFlow] = field(default_factory=list)
    defi: List[DeFiProtocol] = field(default_factory=list)
    alerts: List[WhaleAlert] = field(default_factory=list)
    reports: List[AnalyticsReport] = field(default_factory=list)
    last_updated: datetime = field(default_factory=datetime.utcnow)

    @property
    def active_chains(self) -> int:
        return len([h for h in self.health if h.is_healthy])

    @property
    def total_alerts(self) -> int:
        return len(self.alerts) + len([p for p in self.patterns if p.is_critical])
