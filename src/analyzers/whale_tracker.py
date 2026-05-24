"""Large transaction monitoring (whale tracker)."""
from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Set

from core.models import Chain, Severity, Transaction, WhaleAlert

logger = logging.getLogger(__name__)

KNOWN_EXCHANGES = {
    "0x28c6c06298d514db089934071355e5743bf21d60": "Binance",
    "0x21a31ee1afc51d94c2efccaa2092ad1028285549": "Binance",
    "0xdfd5293d8e347dfe59e90efd55b2956a1343963d": "Binance",
    "0x56eddb7aa87536c09ccc2793473599fd21a8b17f": "Binance",
    "0x2faf487a248463b6ce0203db1212b0b43b7f9254": "FTX",
    "0xa7efae728d2936e78bda97dc267687568dd593f3": "Coinbase",
    "0x71660c4005ba85c37ccec55d0c4493e66fe775d3": "Coinbase",
    "0x503828976d22510aad0201ac7ec88293211d23da": "Coinbase",
    "0x267be1c1d684f78cb4f6a176c4911b741e4ffdc0": "Kraken",
    "0x2910543af39aba0cd09dbb2d50200b3e800a63d2": "Kraken",
    "0x1151314c646ce4e0efd76d1af4760ae66a9fe30f": "Bitfinex",
    "0x742d35cc6634c0532925a3b844bc9e7595f2bd3e": "Bitfinex",
    "0x47ac0fb4f2d84898e4d9e7b4dab3c24507a6d503": "Justin Sun",
    "0x176f3dab24a159341c0509bb36b833e7fdd0a132": "Jump Trading",
}

EXCHANGE_PATTERNS = {
    "deposit": "Exchange deposit detected",
    "withdrawal": "Exchange withdrawal detected",
    "internal": "Exchange internal transfer",
}


class WhaleTracker:
    """Monitors and tracks large (whale) transactions."""

    def __init__(
        self,
        eth_threshold: float = 100.0,
        bsc_threshold: float = 500.0,
        polygon_threshold: float = 10000.0,
        track_addresses: Optional[Set[str]] = None,
    ):
        self.thresholds = {
            Chain.ETHEREUM: eth_threshold,
            Chain.BSC: bsc_threshold,
            Chain.POLYGON: polygon_threshold,
            Chain.ARBITRUM: eth_threshold,
            Chain.BASE: eth_threshold,
            Chain.OPTIMISM: eth_threshold,
        }
        self._tracked_addresses: Set[str] = set(t.lower() for t in (track_addresses or set()))
        self._whale_addresses: Dict[str, Dict[str, Any]] = {}
        self._alerts: List[WhaleAlert] = []
        self._address_history: Dict[str, List[WhaleAlert]] = defaultdict(list)
        self._exchange_balances: Dict[str, float] = {}

    def get_threshold(self, chain: Chain) -> float:
        return self.thresholds.get(chain, 100.0)

    def set_threshold(self, chain: Chain, threshold: float) -> None:
        self.thresholds[chain] = threshold

    def track_address(self, address: str, label: str = "") -> None:
        self._tracked_addresses.add(address.lower())
        if label:
            self._whale_addresses[address.lower()] = {"label": label, "first_seen": datetime.utcnow()}

    def untrack_address(self, address: str) -> None:
        self._tracked_addresses.discard(address.lower())

    def get_tracked_addresses(self) -> Set[str]:
        return self._tracked_addresses.copy()

    def process_transactions(self, transactions: List[Transaction]) -> List[WhaleAlert]:
        alerts = []
        for tx in transactions:
            alert = self._check_transaction(tx)
            if alert:
                alerts.append(alert)
                self._alerts.append(alert)
                self._address_history[tx.from_address].append(alert)
                if tx.to_address:
                    self._address_history[tx.to_address].append(alert)
        return alerts

    def _check_transaction(self, tx: Transaction) -> Optional[WhaleAlert]:
        threshold = self.get_threshold(tx.chain)
        is_whale = tx.value >= threshold
        is_tracked = tx.from_address.lower() in self._tracked_addresses or (
            tx.to_address and tx.to_address.lower() in self._tracked_addresses
        )
        if not is_whale and not is_tracked:
            return None

        is_exchange_from = self._is_exchange(tx.from_address)
        is_exchange_to = self._is_exchange(tx.to_address) if tx.to_address else False
        exchange_name = ""
        direction = ""
        counterparty = ""
        context = ""

        if is_exchange_from:
            exchange_name = KNOWN_EXCHANGES.get(tx.from_address.lower(), "Unknown Exchange")
            direction = "withdrawal"
            counterparty = tx.to_address or ""
            context = f"Whale withdrawal from {exchange_name}"
        elif is_exchange_to:
            exchange_name = KNOWN_EXCHANGES.get(tx.to_address.lower(), "Unknown Exchange")
            direction = "deposit"
            counterparty = tx.from_address
            context = f"Whale deposit to {exchange_name}"
        elif tx.value >= threshold * 5:
            direction = "transfer"
            counterparty = tx.to_address or ""
            context = f"Very large transfer: {tx.value:.2f} {tx.chain.value}"
        else:
            direction = "transfer"
            counterparty = tx.to_address or ""
            context = f"Large transfer: {tx.value:.2f} {tx.chain.value}"

        severity = self._determine_severity(tx, threshold)

        return WhaleAlert(
            chain=tx.chain,
            address=tx.from_address,
            transaction_hash=tx.hash,
            value=tx.value,
            direction=direction,
            counterparty=counterparty,
            token=tx.chain.value.upper(),
            timestamp=tx.datetime,
            is_exchange=is_exchange_from or is_exchange_to,
            exchange_name=exchange_name,
            severity=severity,
            context=context,
        )

    def _is_exchange(self, address: str) -> bool:
        return address.lower() in KNOWN_EXCHANGES

    def _determine_severity(self, tx: Transaction, threshold: float) -> Severity:
        ratio = tx.value / threshold if threshold > 0 else 0
        if ratio >= 50:
            return Severity.CRITICAL
        elif ratio >= 20:
            return Severity.HIGH
        elif ratio >= 5:
            return Severity.MEDIUM
        return Severity.LOW

    def get_alerts(self, chain: Optional[Chain] = None, severity: Optional[Severity] = None,
                   limit: int = 100) -> List[WhaleAlert]:
        alerts = self._alerts
        if chain:
            alerts = [a for a in alerts if a.chain == chain]
        if severity:
            alerts = [a for a in alerts if a.severity == severity]
        return alerts[:limit]

    def get_address_history(self, address: str) -> List[WhaleAlert]:
        return self._address_history.get(address.lower(), [])

    def get_whale_summary(self, chain: Optional[Chain] = None) -> Dict[str, Any]:
        alerts = self._alerts
        if chain:
            alerts = [a for a in alerts if a.chain == chain]
        if not alerts:
            return {"total_alerts": 0}

        total_value = sum(a.value for a in alerts)
        deposits = [a for a in alerts if a.direction == "deposit"]
        withdrawals = [a for a in alerts if a.direction == "withdrawal"]
        transfers = [a for a in alerts if a.direction == "transfer"]

        severity_counts = defaultdict(int)
        for a in alerts:
            severity_counts[a.severity.value] += 1

        return {
            "total_alerts": len(alerts),
            "total_value": total_value,
            "deposit_count": len(deposits),
            "withdrawal_count": len(withdrawals),
            "transfer_count": len(transfers),
            "deposit_value": sum(a.value for a in deposits),
            "withdrawal_value": sum(a.value for a in withdrawals),
            "exchange_transactions": sum(1 for a in alerts if a.is_exchange),
            "severity_distribution": dict(severity_counts),
            "unique_addresses": len(set(a.address for a in alerts)),
            "largest_transaction": max(a.value for a in alerts),
        }

    def get_active_whales(self, min_alerts: int = 3) -> List[Dict[str, Any]]:
        whales = []
        for address, alerts in self._address_history.items():
            if len(alerts) >= min_alerts:
                total_value = sum(a.value for a in alerts)
                whales.append({
                    "address": address,
                    "alert_count": len(alerts),
                    "total_value": total_value,
                    "chains": list(set(a.chain.value for a in alerts)),
                    "latest_alert": max(a.timestamp for a in alerts),
                    "exchange_count": sum(1 for a in alerts if a.is_exchange),
                })
        whales.sort(key=lambda w: w["total_value"], reverse=True)
        return whales

    def get_flow_analysis(self, address: str, chain: Optional[Chain] = None) -> Dict[str, Any]:
        alerts = self.get_address_history(address)
        if chain:
            alerts = [a for a in alerts if a.chain == chain]
        if not alerts:
            return {"address": address, "total_inflow": 0, "total_outflow": 0}

        inflow = sum(a.value for a in alerts if a.direction in ("deposit", "withdrawal") and a.counterparty == address)
        outflow = sum(a.value for a in alerts if a.direction in ("deposit", "withdrawal") and a.address == address)
        transfer = sum(a.value for a in alerts if a.direction == "transfer")

        return {
            "address": address,
            "total_inflow": inflow,
            "total_outflow": outflow,
            "net_flow": inflow - outflow,
            "transfer_volume": transfer,
            "alert_count": len(alerts),
            "exchange_interactions": sum(1 for a in alerts if a.is_exchange),
        }

    def detect_accumulation_pattern(self, address: str, min_deposits: int = 5) -> bool:
        history = self.get_address_history(address)
        recent = [a for a in history if a.direction == "deposit" and a.address != address]
        return len(recent) >= min_deposits

    def detect_distribution_pattern(self, address: str, min_withdrawals: int = 5) -> bool:
        history = self.get_address_history(address)
        recent = [a for a in history if a.direction == "withdrawal" and a.address == address]
        return len(recent) >= min_withdrawals

    def reset(self) -> None:
        self._alerts.clear()
        self._address_history.clear()
        self._exchange_balances.clear()
