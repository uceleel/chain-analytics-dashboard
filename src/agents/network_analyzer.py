"""Network Analyzer Agent - Analyzes network health metrics."""
from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from core.config import AppConfig, get_config
from core.exceptions import AgentError
from core.models import AgentStatus, BlockInfo, Chain, ChainMetrics, NetworkHealth
from connectors.blockchain_connector import BlockchainConnector
from analyzers.gas_analyzer import GasAnalyzer
from storage.database import Database
from utils.math_utils import mean, std_dev, detect_anomalies

logger = logging.getLogger(__name__)


class NetworkAnalyzerAgent:
    """Analyzes network health: TPS, gas trends, congestion."""

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        connector: Optional[BlockchainConnector] = None,
        gas_analyzer: Optional[GasAnalyzer] = None,
        database: Optional[Database] = None,
    ):
        self.config = config or get_config()
        self.connector = connector or BlockchainConnector(self.config)
        self.gas_analyzer = gas_analyzer or GasAnalyzer()
        self.database = database
        self._status = AgentStatus.IDLE
        self._last_error: str = ""
        self._start_time: Optional[float] = None
        self._health_cache: Dict[str, NetworkHealth] = {}
        self._metrics_cache: Dict[str, ChainMetrics] = {}

    def run(self, chain: Chain, sample_blocks: int = 50) -> Dict[str, Any]:
        self._status = AgentStatus.RUNNING
        self._start_time = time.time()
        try:
            health = self.process(chain, sample_blocks)
            metrics = self._collect_metrics(chain)
            self._status = AgentStatus.COMPLETED
            return {
                "chain": chain.value,
                "health_score": health.health_score,
                "tps": health.tps,
                "avg_block_time": health.avg_block_time,
                "congestion": health.congestion_level,
                "gas_trend": health.gas_trend,
                "recommendations": len(health.recommendations),
                "elapsed_seconds": round(time.time() - self._start_time, 2),
            }
        except Exception as e:
            self._last_error = str(e)
            self._status = AgentStatus.ERROR
            raise AgentError(f"Network analysis failed for {chain.value}: {e}")

    def process(self, chain: Chain, sample_blocks: int = 50) -> NetworkHealth:
        try:
            latest_block = self.connector.get_block_number(chain)
            blocks = []
            gas_prices = []
            block_times = []
            tx_counts = []

            for i in range(min(sample_blocks, 20)):
                block_num = latest_block - i
                try:
                    block = self.connector.get_block_by_number(chain, block_num)
                    blocks.append(block)
                    if block.base_fee:
                        self.gas_analyzer.add_base_fee_sample(chain, block.base_fee, block.datetime)

                    gas_used_ratio = block.gas_used / block.gas_limit if block.gas_limit > 0 else 0
                    gas_prices.append(gas_used_ratio * 100)
                    tx_counts.append(block.transaction_count)
                except Exception as e:
                    logger.warning(f"Error fetching block {block_num}: {e}")
                    continue

            if len(blocks) >= 2:
                for i in range(1, len(blocks)):
                    dt = blocks[i - 1].timestamp - blocks[i].timestamp
                    if dt > 0:
                        block_times.append(dt)

            avg_block_time = mean(block_times) if block_times else self._get_expected_block_time(chain)
            tps = self._calculate_tps(blocks, avg_block_time)
            avg_gas = mean(gas_prices) if gas_prices else 0
            pending = self.connector.get_pending_transaction_count(chain)

            for gp in gas_prices:
                self.gas_analyzer.add_gas_sample(chain, gp)

            gas_trend = self.gas_analyzer._determine_trend(gas_prices) if len(gas_prices) >= 3 else "stable"
            congestion = self._determine_congestion(pending, avg_gas, tps)

            health_score = self._calculate_health_score(avg_block_time, tps, pending, avg_gas, gas_trend)
            recommendations = self._generate_recommendations(health_score, tps, avg_gas, pending, gas_trend)

            health = NetworkHealth(
                chain=chain,
                health_score=health_score,
                tps=tps,
                avg_block_time=avg_block_time,
                avg_gas_price=avg_gas,
                congestion_level=congestion,
                pending_tx_count=pending,
                gas_trend=gas_trend,
                tps_trend=self._determine_tps_trend(tx_counts),
                last_block_time=datetime.utcnow(),
                recommendations=recommendations,
                latency_ms=0,
                network_uptime=100.0,
            )

            self._health_cache[chain.value] = health

            if self.database:
                self._save_health(health)

            return health
        except Exception as e:
            logger.error(f"Network analysis error for {chain.value}: {e}")
            return NetworkHealth(chain=chain, health_score=0, congestion_level="unknown")

    def _collect_metrics(self, chain: Chain) -> ChainMetrics:
        try:
            latest_block = self.connector.get_block_number(chain)
            block = self.connector.get_block_by_number(chain, latest_block)
            gas_price = self.connector.get_gas_price(chain) / 1e9
            peer_count = self.connector.get_peer_count(chain)

            metrics = ChainMetrics(
                chain=chain,
                block_number=latest_block,
                block_time=self._get_expected_block_time(chain),
                tps=0,
                gas_price=gas_price,
                base_fee=block.base_fee / 1e9 if block.base_fee else 0,
                pending_transactions=self.connector.get_pending_transaction_count(chain),
                timestamp=datetime.utcnow(),
            )
            self._metrics_cache[chain.value] = metrics
            return metrics
        except Exception as e:
            logger.error(f"Metrics collection failed for {chain.value}: {e}")
            return ChainMetrics(chain=chain)

    def _calculate_tps(self, blocks: List[BlockInfo], avg_block_time: float) -> float:
        if not blocks or avg_block_time <= 0:
            return 0.0
        total_txs = sum(b.transaction_count for b in blocks)
        total_time = avg_block_time * len(blocks)
        return total_txs / total_time if total_time > 0 else 0.0

    def _get_expected_block_time(self, chain: Chain) -> float:
        times = {
            Chain.ETHEREUM: 12.0,
            Chain.BSC: 3.0,
            Chain.POLYGON: 2.0,
            Chain.ARBITRUM: 0.25,
            Chain.BASE: 2.0,
            Chain.OPTIMISM: 2.0,
        }
        return times.get(chain, 12.0)

    def _determine_congestion(self, pending: int, gas_usage_pct: float, tps: float) -> str:
        if pending > 50000 or gas_usage_pct > 90:
            return "high"
        elif pending > 20000 or gas_usage_pct > 70:
            return "moderate"
        elif pending > 5000 or gas_usage_pct > 50:
            return "low"
        return "minimal"

    def _calculate_health_score(self, block_time: float, tps: float, pending: int,
                                gas_pct: float, gas_trend: str) -> float:
        score = 100.0
        expected = 12.0
        if block_time > expected * 2:
            score -= 25
        elif block_time > expected * 1.5:
            score -= 15
        if pending > 50000:
            score -= 20
        elif pending > 20000:
            score -= 10
        if gas_pct > 90:
            score -= 15
        elif gas_pct > 80:
            score -= 10
        if gas_trend == "rising":
            score -= 10
        if tps < 1:
            score -= 10
        return max(0, min(100, score))

    def _determine_tps_trend(self, tx_counts: List[int]) -> str:
        if len(tx_counts) < 3:
            return "stable"
        recent = mean([float(x) for x in tx_counts[:len(tx_counts)//2]])
        older = mean([float(x) for x in tx_counts[len(tx_counts)//2:]])
        if older == 0:
            return "stable"
        change = (recent - older) / older * 100
        if change > 20:
            return "increasing"
        elif change < -20:
            return "decreasing"
        return "stable"

    def _generate_recommendations(self, health_score: float, tps: float,
                                  gas_pct: float, pending: int, gas_trend: str) -> List[str]:
        recs = []
        if health_score < 50:
            recs.append("Network health is critical - monitor closely")
        if gas_pct > 80:
            recs.append("Gas utilization high - expect increased fees")
        if pending > 30000:
            recs.append("Large mempool - transactions may be delayed")
        if gas_trend == "rising":
            recs.append("Gas prices trending upward - consider delaying non-urgent txs")
        if tps < 1:
            recs.append("Low throughput detected - possible network issues")
        if health_score >= 90:
            recs.append("Network operating normally")
        return recs

    def _save_health(self, health: NetworkHealth) -> None:
        try:
            self.database.save_network_health({
                "chain": health.chain.value,
                "health_score": health.health_score,
                "tps": health.tps,
                "avg_block_time": health.avg_block_time,
                "avg_gas_price": health.avg_gas_price,
                "congestion_level": health.congestion_level,
                "pending_tx_count": health.pending_tx_count,
                "gas_trend": health.gas_trend,
                "tps_trend": health.tps_trend,
            })
        except Exception as e:
            logger.error(f"Failed to save health: {e}")

    def status(self) -> Dict[str, Any]:
        elapsed = time.time() - self._start_time if self._start_time else 0
        return {
            "agent": "network_analyzer",
            "status": self._status.value,
            "cached_chains": list(self._health_cache.keys()),
            "elapsed_seconds": round(elapsed, 2),
            "last_error": self._last_error,
        }

    def get_health(self, chain: Chain) -> Optional[NetworkHealth]:
        return self._health_cache.get(chain.value)

    def get_metrics(self, chain: Chain) -> Optional[ChainMetrics]:
        return self._metrics_cache.get(chain.value)

    def get_all_health(self) -> List[NetworkHealth]:
        return list(self._health_cache.values())

    def reset(self) -> None:
        self._health_cache.clear()
        self._metrics_cache.clear()
        self._status = AgentStatus.IDLE
        self._last_error = ""
        self.gas_analyzer.reset()

    def close(self) -> None:
        self.connector.close()
