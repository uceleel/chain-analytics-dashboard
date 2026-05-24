"""Pattern Detector Agent - Detects transaction patterns."""
from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from core.config import AppConfig, get_config
from core.exceptions import PatternDetectionError
from core.models import AgentStatus, Chain, Transaction, TransactionPattern, PatternType
from analyzers.transaction_analyzer import TransactionAnalyzer
from storage.database import Database

logger = logging.getLogger(__name__)


class PatternDetectorAgent:
    """Detects patterns: whale movements, wash trading, MEV, arbitrage."""

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        analyzer: Optional[TransactionAnalyzer] = None,
        database: Optional[Database] = None,
    ):
        self.config = config or get_config()
        self.analyzer = analyzer or TransactionAnalyzer(
            whale_threshold=self.config.alerts.whale_threshold_eth,
            wash_trade_window=self.config.alerts.wash_trade_window,
        )
        self.database = database
        self._status = AgentStatus.IDLE
        self._detected_patterns: List[TransactionPattern] = []
        self._last_error: str = ""
        self._start_time: Optional[float] = None
        self._scan_count: int = 0

    def run(self, transactions: List[Transaction], chain: Optional[Chain] = None) -> Dict[str, Any]:
        self._status = AgentStatus.RUNNING
        self._start_time = time.time()
        try:
            patterns = self.process(transactions, chain)
            self._status = AgentStatus.COMPLETED
            return {
                "patterns_detected": len(patterns),
                "pattern_types": self._count_pattern_types(patterns),
                "total_value": sum(p.total_value for p in patterns),
                "critical_count": len([p for p in patterns if p.is_critical]),
                "elapsed_seconds": round(time.time() - self._start_time, 2),
            }
        except Exception as e:
            self._last_error = str(e)
            self._status = AgentStatus.ERROR
            raise PatternDetectionError(f"Pattern detection failed: {e}")

    def process(self, transactions: List[Transaction], chain: Optional[Chain] = None) -> List[TransactionPattern]:
        self._scan_count += 1
        if not transactions:
            return []

        try:
            patterns = self.analyzer.analyze_transactions(transactions)
        except Exception as e:
            logger.error(f"Analysis error: {e}")
            return []

        if chain:
            for p in patterns:
                p.chain = chain

        self._detected_patterns.extend(patterns)

        if self.database:
            for pattern in patterns:
                self._save_pattern(pattern)

        logger.info(f"Detected {len(patterns)} patterns from {len(transactions)} transactions")
        return patterns

    def _save_pattern(self, pattern: TransactionPattern) -> None:
        try:
            self.database.save_pattern({
                "pattern_id": pattern.pattern_id,
                "pattern_type": pattern.pattern_type.value,
                "chain": pattern.chain.value,
                "description": pattern.description,
                "severity": pattern.severity.value,
                "total_value": pattern.total_value,
                "confidence": pattern.confidence,
                "detected_at": pattern.detected_at,
                "transactions": str(pattern.transactions),
                "addresses": str(pattern.addresses),
                "metadata_json": str(pattern.metadata),
                "block_numbers": str(pattern.block_numbers),
            })
        except Exception as e:
            logger.error(f"Failed to save pattern {pattern.pattern_id}: {e}")

    def status(self) -> Dict[str, Any]:
        elapsed = time.time() - self._start_time if self._start_time else 0
        return {
            "agent": "pattern_detector",
            "status": self._status.value,
            "total_patterns": len(self._detected_patterns),
            "scan_count": self._scan_count,
            "elapsed_seconds": round(elapsed, 2),
            "last_error": self._last_error,
            "pattern_breakdown": self._count_pattern_types(self._detected_patterns),
        }

    def _count_pattern_types(self, patterns: List[TransactionPattern]) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for p in patterns:
            key = p.pattern_type.value
            counts[key] = counts.get(key, 0) + 1
        return counts

    def get_patterns(self, pattern_type: Optional[PatternType] = None,
                     chain: Optional[Chain] = None, limit: int = 100) -> List[TransactionPattern]:
        result = self._detected_patterns
        if pattern_type:
            result = [p for p in result if p.pattern_type == pattern_type]
        if chain:
            result = [p for p in result if p.chain == chain]
        return result[:limit]

    def get_critical_patterns(self) -> List[TransactionPattern]:
        return [p for p in self._detected_patterns if p.is_critical]

    def get_whale_movements(self) -> List[TransactionPattern]:
        return [p for p in self._detected_patterns if p.pattern_type == PatternType.WHALE_MOVEMENT]

    def get_wash_trading_alerts(self) -> List[TransactionPattern]:
        return [p for p in self._detected_patterns if p.pattern_type == PatternType.WASH_TRADING]

    def get_mev_alerts(self) -> List[TransactionPattern]:
        return [p for p in self._detected_patterns if p.pattern_type == PatternType.MEV]

    def get_summary(self) -> Dict[str, Any]:
        return {
            "total_patterns": len(self._detected_patterns),
            "by_type": self._count_pattern_types(self._detected_patterns),
            "by_severity": self._count_severity(),
            "total_value_affected": sum(p.total_value for p in self._detected_patterns),
            "unique_addresses": len(set(a for p in self._detected_patterns for a in p.addresses)),
            "unique_transactions": len(set(t for p in self._detected_patterns for t in p.transactions)),
        }

    def _count_severity(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for p in self._detected_patterns:
            key = p.severity.value
            counts[key] = counts.get(key, 0) + 1
        return counts

    def reset(self) -> None:
        self._detected_patterns.clear()
        self._scan_count = 0
        self._status = AgentStatus.IDLE
        self._last_error = ""
