"""Transaction pattern recognition analyzer."""
from __future__ import annotations

import logging
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from core.models import Chain, PatternType, Severity, Transaction, TransactionPattern

logger = logging.getLogger(__name__)


class TransactionAnalyzer:
    """Analyzes transactions for patterns and anomalies."""

    def __init__(self, whale_threshold: float = 100.0, wash_trade_window: int = 300):
        self.whale_threshold = whale_threshold
        self.wash_trade_window = wash_trade_window
        self._address_frequency: Counter = Counter()
        self._address_pairs: Dict[Tuple[str, str], List[int]] = defaultdict(list)

    def analyze_transactions(self, transactions: List[Transaction]) -> List[TransactionPattern]:
        patterns = []
        patterns.extend(self.detect_whale_movements(transactions))
        patterns.extend(self.detect_wash_trading(transactions))
        patterns.extend(self.detect_mev(transactions))
        patterns.extend(self.detect_arbitrage(transactions))
        patterns.extend(self.detect_flash_loans(transactions))
        patterns.extend(self.detect_token_dumps(transactions))
        patterns.extend(self.detect_accumulation(transactions))
        return patterns

    def detect_whale_movements(self, transactions: List[Transaction]) -> List[TransactionPattern]:
        patterns = []
        whale_txs = [tx for tx in transactions if tx.value >= self.whale_threshold]
        if not whale_txs:
            return patterns

        address_totals: Dict[str, float] = defaultdict(float)
        address_txs: Dict[str, List[str]] = defaultdict(list)
        for tx in whale_txs:
            address_totals[tx.from_address] += tx.value
            address_txs[tx.from_address].append(tx.hash)

        for address, total in address_totals.items():
            if total >= self.whale_threshold:
                severity = Severity.LOW
                if total >= self.whale_threshold * 10:
                    severity = Severity.CRITICAL
                elif total >= self.whale_threshold * 5:
                    severity = Severity.HIGH
                elif total >= self.whale_threshold * 2:
                    severity = Severity.MEDIUM

                patterns.append(TransactionPattern(
                    pattern_type=PatternType.WHALE_MOVEMENT,
                    chain=whale_txs[0].chain,
                    description=f"Whale movement: {total:.2f} from {address[:10]}...",
                    severity=severity,
                    transactions=address_txs[address],
                    addresses=[address],
                    total_value=total,
                    confidence=min(0.95, 0.5 + total / (self.whale_threshold * 20)),
                    detected_at=datetime.utcnow(),
                    metadata={"direction": "outflow", "tx_count": len(address_txs[address])},
                ))

        address_inflow: Dict[str, float] = defaultdict(float)
        address_in_txs: Dict[str, List[str]] = defaultdict(list)
        for tx in whale_txs:
            if tx.to_address:
                address_inflow[tx.to_address] += tx.value
                address_in_txs[tx.to_address].append(tx.hash)

        for address, total in address_inflow.items():
            if total >= self.whale_threshold and address not in address_totals:
                patterns.append(TransactionPattern(
                    pattern_type=PatternType.WHALE_MOVEMENT,
                    chain=whale_txs[0].chain,
                    description=f"Whale inflow: {total:.2f} to {address[:10]}...",
                    severity=Severity.MEDIUM,
                    transactions=address_in_txs[address],
                    addresses=[address],
                    total_value=total,
                    confidence=0.7,
                    metadata={"direction": "inflow"},
                ))
        return patterns

    def detect_wash_trading(self, transactions: List[Transaction]) -> List[TransactionPattern]:
        patterns = []
        pair_txs: Dict[Tuple[str, str], List[Transaction]] = defaultdict(list)

        for tx in transactions:
            if tx.from_address and tx.to_address:
                pair = tuple(sorted([tx.from_address, tx.to_address]))
                pair_txs[pair].append(tx)

        for pair, txs in pair_txs.items():
            if len(txs) < 3:
                continue
            values = [tx.value for tx in txs]
            if len(set(round(v, 4) for v in values)) == 1 and values[0] > 0:
                time_span = max(tx.timestamp for tx in txs) - min(tx.timestamp for tx in txs)
                if time_span <= self.wash_trade_window:
                    confidence = min(0.95, 0.5 + len(txs) * 0.05)
                    patterns.append(TransactionPattern(
                        pattern_type=PatternType.WASH_TRADING,
                        chain=txs[0].chain,
                        description=f"Wash trading: {len(txs)} identical transfers between {pair[0][:10]}... and {pair[1][:10]}...",
                        severity=Severity.HIGH if len(txs) >= 10 else Severity.MEDIUM,
                        transactions=[tx.hash for tx in txs],
                        addresses=list(pair),
                        total_value=sum(values),
                        confidence=confidence,
                        metadata={"transfer_count": len(txs), "time_span_sec": time_span},
                    ))
            elif len(txs) >= 5:
                amounts = [round(tx.value, 2) for tx in txs]
                if amounts == amounts[::-1] or len(set(amounts)) <= 2:
                    patterns.append(TransactionPattern(
                        pattern_type=PatternType.WASH_TRADING,
                        chain=txs[0].chain,
                        description=f"Suspected wash trading: {len(txs)} round-trip transfers",
                        severity=Severity.MEDIUM,
                        transactions=[tx.hash for tx in txs],
                        addresses=list(pair),
                        total_value=sum(tx.value for tx in txs),
                        confidence=0.6,
                        metadata={"transfer_count": len(txs), "pattern": "round_trip"},
                    ))
        return patterns

    def detect_mev(self, transactions: List[Transaction]) -> List[TransactionPattern]:
        patterns = []
        by_block: Dict[int, List[Transaction]] = defaultdict(list)
        for tx in transactions:
            by_block[tx.block_number].append(tx)

        for block, block_txs in by_block.items():
            if len(block_txs) < 3:
                continue
            sorted_txs = sorted(block_txs, key=lambda t: t.transaction_index)
            for i in range(len(sorted_txs) - 2):
                tx1 = sorted_txs[i]
                tx2 = sorted_txs[i + 1]
                tx3 = sorted_txs[i + 2]
                if (tx1.to_address == tx3.from_address and
                        tx1.method_id == tx3.method_id and
                        tx1.method_id != "0x" and
                        tx2.from_address != tx1.from_address):
                    profit = abs(tx3.value - tx1.value)
                    patterns.append(TransactionPattern(
                        pattern_type=PatternType.MEV,
                        chain=tx1.chain,
                        description=f"MEV detected: sandwich attack in block {block}",
                        severity=Severity.HIGH if profit > 1 else Severity.MEDIUM,
                        transactions=[tx1.hash, tx2.hash, tx3.hash],
                        addresses=[tx1.from_address, tx2.from_address],
                        total_value=profit,
                        confidence=0.75,
                        block_numbers=[block],
                        metadata={"type": "sandwich", "profit": profit},
                    ))

            gas_prices = sorted([tx.gas_price for tx in block_txs], reverse=True)
            if len(gas_prices) >= 3:
                top_gas = gas_prices[0]
                avg_gas = sum(gas_prices[1:]) / len(gas_prices[1:]) if len(gas_prices) > 1 else 0
                if avg_gas > 0 and top_gas > avg_gas * 3:
                    high_gas_tx = max(block_txs, key=lambda t: t.gas_price)
                    patterns.append(TransactionPattern(
                        pattern_type=PatternType.MEV,
                        chain=high_gas_tx.chain,
                        description=f"Potential MEV: abnormally high gas ({top_gas}) in block {block}",
                        severity=Severity.MEDIUM,
                        transactions=[high_gas_tx.hash],
                        addresses=[high_gas_tx.from_address],
                        total_value=high_gas_tx.value,
                        confidence=0.5,
                        block_numbers=[block],
                        metadata={"type": "priority_gas", "gas_price": top_gas},
                    ))
        return patterns

    def detect_arbitrage(self, transactions: List[Transaction]) -> List[TransactionPattern]:
        patterns = []
        sender_txs: Dict[str, List[Transaction]] = defaultdict(list)
        for tx in transactions:
            if tx.method_id in ("0x38ed1739", "0x7ff36ab5", "0x5c11d795", "0x12aa3caf"):
                sender_txs[tx.from_address].append(tx)

        for sender, txs in sender_txs.items():
            if len(txs) >= 2:
                same_block = [tx for tx in txs if tx.block_number == txs[0].block_number]
                if len(same_block) >= 2:
                    patterns.append(TransactionPattern(
                        pattern_type=PatternType.ARBITRAGE,
                        chain=txs[0].chain,
                        description=f"Arbitrage: {len(same_block)} swaps in same block by {sender[:10]}...",
                        severity=Severity.LOW,
                        transactions=[tx.hash for tx in same_block],
                        addresses=[sender],
                        total_value=sum(tx.value for tx in same_block),
                        confidence=0.6,
                        block_numbers=[txs[0].block_number],
                    ))
        return patterns

    def detect_flash_loans(self, transactions: List[Transaction]) -> List[TransactionPattern]:
        patterns = []
        flash_loan_methods = {"0xab9c4b5d", "0x5cffe9de", "0xe0232b42"}
        for tx in transactions:
            if tx.method_id in flash_loan_methods:
                patterns.append(TransactionPattern(
                    pattern_type=PatternType.FLASH_LOAN,
                    chain=tx.chain,
                    description=f"Flash loan: tx {tx.hash[:16]}...",
                    severity=Severity.MEDIUM,
                    transactions=[tx.hash],
                    addresses=[tx.from_address],
                    total_value=tx.value,
                    confidence=0.8,
                    block_numbers=[tx.block_number],
                ))
        return patterns

    def detect_token_dumps(self, transactions: List[Transaction]) -> List[TransactionPattern]:
        patterns = []
        sender_totals: Dict[str, float] = defaultdict(float)
        sender_txs: Dict[str, List[str]] = defaultdict(list)
        for tx in transactions:
            if tx.value > 0:
                sender_totals[tx.from_address] += tx.value
                sender_txs[tx.from_address].append(tx.hash)

        for sender, total in sender_totals.items():
            if len(sender_txs[sender]) >= 5 and total >= self.whale_threshold * 0.5:
                patterns.append(TransactionPattern(
                    pattern_type=PatternType.TOKEN_DUMP,
                    chain=transactions[0].chain if transactions else Chain.ETHEREUM,
                    description=f"Potential dump: {len(sender_txs[sender])} sells from {sender[:10]}...",
                    severity=Severity.MEDIUM,
                    transactions=sender_txs[sender],
                    addresses=[sender],
                    total_value=total,
                    confidence=0.5,
                    metadata={"sell_count": len(sender_txs[sender])},
                ))
        return patterns

    def detect_accumulation(self, transactions: List[Transaction]) -> List[TransactionPattern]:
        patterns = []
        receiver_totals: Dict[str, float] = defaultdict(float)
        receiver_count: Dict[str, int] = defaultdict(int)
        receiver_txs: Dict[str, List[str]] = defaultdict(list)
        for tx in transactions:
            if tx.to_address and tx.value > 0:
                receiver_totals[tx.to_address] += tx.value
                receiver_count[tx.to_address] += 1
                receiver_txs[tx.to_address].append(tx.hash)

        for addr, total in receiver_totals.items():
            if receiver_count[addr] >= 10 and total >= self.whale_threshold:
                patterns.append(TransactionPattern(
                    pattern_type=PatternType.ACCUMULATION,
                    chain=transactions[0].chain if transactions else Chain.ETHEREUM,
                    description=f"Accumulation: {receiver_count[addr]} deposits to {addr[:10]}...",
                    severity=Severity.LOW,
                    transactions=receiver_txs[addr],
                    addresses=[addr],
                    total_value=total,
                    confidence=0.6,
                    metadata={"deposit_count": receiver_count[addr]},
                ))
        return patterns

    def get_address_frequency(self, transactions: List[Transaction]) -> Dict[str, int]:
        freq: Counter = Counter()
        for tx in transactions:
            freq[tx.from_address] += 1
            if tx.to_address:
                freq[tx.to_address] += 1
        return dict(freq.most_common())

    def get_method_distribution(self, transactions: List[Transaction]) -> Dict[str, int]:
        methods: Counter = Counter()
        for tx in transactions:
            methods[tx.method_id or "0x"] += 1
        return dict(methods.most_common())

    def get_value_distribution(self, transactions: List[Transaction]) -> Dict[str, int]:
        buckets = {"0-0.01": 0, "0.01-0.1": 0, "0.1-1": 0, "1-10": 0, "10-100": 0, "100+": 0}
        for tx in transactions:
            v = tx.value
            if v < 0.01:
                buckets["0-0.01"] += 1
            elif v < 0.1:
                buckets["0.01-0.1"] += 1
            elif v < 1:
                buckets["0.1-1"] += 1
            elif v < 10:
                buckets["1-10"] += 1
            elif v < 100:
                buckets["10-100"] += 1
            else:
                buckets["100+"] += 1
        return buckets
