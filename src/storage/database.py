"""Database storage with SQLAlchemy."""
from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    Boolean,
    create_engine,
    func,
)
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from core.config import DatabaseConfig, get_config
from core.exceptions import StorageError

logger = logging.getLogger(__name__)

Base = declarative_base()


class BlockRecord(Base):
    __tablename__ = "blocks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chain = Column(String(50), nullable=False, index=True)
    block_number = Column(Integer, nullable=False, index=True)
    block_hash = Column(String(66), nullable=False)
    parent_hash = Column(String(66), default="")
    timestamp = Column(DateTime, nullable=False)
    gas_used = Column(Integer, default=0)
    gas_limit = Column(Integer, default=0)
    base_fee = Column(Float, nullable=True)
    transaction_count = Column(Integer, default=0)
    miner = Column(String(42), default="")
    extra_data = Column(String(500), default="")

    def __repr__(self):
        return f"<BlockRecord(chain={self.chain}, block={self.block_number})>"


class TransactionRecord(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chain = Column(String(50), nullable=False, index=True)
    tx_hash = Column(String(66), nullable=False, index=True)
    from_address = Column(String(42), nullable=False, index=True)
    to_address = Column(String(42), default="")
    value = Column(Float, default=0.0)
    gas = Column(Integer, default=0)
    gas_price = Column(Integer, default=0)
    gas_used = Column(Integer, default=0)
    block_number = Column(Integer, nullable=False, index=True)
    timestamp = Column(DateTime, nullable=False)
    status = Column(Boolean, default=True)
    method_id = Column(String(10), default="")
    nonce = Column(Integer, default=0)
    transaction_index = Column(Integer, default=0)
    contract_address = Column(String(42), nullable=True)

    def __repr__(self):
        return f"<TransactionRecord(chain={self.chain}, hash={self.tx_hash[:10]}...)>"


class PatternRecord(Base):
    __tablename__ = "patterns"

    id = Column(Integer, primary_key=True, autoincrement=True)
    pattern_id = Column(String(36), nullable=False, unique=True, index=True)
    pattern_type = Column(String(50), nullable=False, index=True)
    chain = Column(String(50), nullable=False, index=True)
    description = Column(Text, default="")
    severity = Column(String(20), default="low")
    total_value = Column(Float, default=0.0)
    confidence = Column(Float, default=0.0)
    detected_at = Column(DateTime, default=datetime.utcnow)
    transactions = Column(Text, default="[]")
    addresses = Column(Text, default="[]")
    metadata_json = Column(Text, default="{}")
    block_numbers = Column(Text, default="[]")

    def __repr__(self):
        return f"<PatternRecord(type={self.pattern_type}, chain={self.chain})>"


class WhaleAlertRecord(Base):
    __tablename__ = "whale_alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    alert_id = Column(String(36), nullable=False, unique=True, index=True)
    chain = Column(String(50), nullable=False)
    address = Column(String(42), nullable=False, index=True)
    tx_hash = Column(String(66), default="")
    value = Column(Float, default=0.0)
    direction = Column(String(10), default="")
    counterparty = Column(String(42), default="")
    token = Column(String(20), default="")
    timestamp = Column(DateTime, default=datetime.utcnow)
    is_exchange = Column(Boolean, default=False)
    exchange_name = Column(String(100), default="")
    severity = Column(String(20), default="medium")
    context = Column(Text, default="")

    def __repr__(self):
        return f"<WhaleAlertRecord(chain={self.chain}, value={self.value})>"


class NetworkHealthRecord(Base):
    __tablename__ = "network_health"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chain = Column(String(50), nullable=False, index=True)
    health_score = Column(Float, default=0.0)
    tps = Column(Float, default=0.0)
    avg_block_time = Column(Float, default=0.0)
    avg_gas_price = Column(Float, default=0.0)
    congestion_level = Column(String(20), default="low")
    pending_tx_count = Column(Integer, default=0)
    timestamp = Column(DateTime, default=datetime.utcnow)
    gas_trend = Column(String(20), default="stable")
    tps_trend = Column(String(20), default="stable")

    def __repr__(self):
        return f"<NetworkHealthRecord(chain={self.chain}, score={self.health_score})>"


class TokenFlowRecord(Base):
    __tablename__ = "token_flows"

    id = Column(Integer, primary_key=True, autoincrement=True)
    token_address = Column(String(42), nullable=False, index=True)
    token_symbol = Column(String(20), default="")
    chain = Column(String(50), nullable=False, index=True)
    total_inflow = Column(Float, default=0.0)
    total_outflow = Column(Float, default=0.0)
    net_flow = Column(Float, default=0.0)
    transfer_count = Column(Integer, default=0)
    holder_count = Column(Integer, default=0)
    supply = Column(Float, default=0.0)
    timestamp = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<TokenFlowRecord(token={self.token_symbol}, chain={self.chain})>"


class DeFiProtocolRecord(Base):
    __tablename__ = "defi_protocols"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, index=True)
    chain = Column(String(50), nullable=False, index=True)
    protocol_type = Column(String(50), default="")
    tvl = Column(Float, default=0.0)
    tvl_change_24h = Column(Float, default=0.0)
    volume_24h = Column(Float, default=0.0)
    apy = Column(Float, default=0.0)
    pool_count = Column(Integer, default=0)
    user_count = Column(Integer, default=0)
    utilization_rate = Column(Float, default=0.0)
    timestamp = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<DeFiProtocolRecord(name={self.name}, chain={self.chain})>"


class ReportRecord(Base):
    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, autoincrement=True)
    report_id = Column(String(36), nullable=False, unique=True, index=True)
    report_type = Column(String(50), nullable=False)
    chain = Column(String(50), nullable=False)
    title = Column(String(200), default="")
    summary = Column(Text, default="")
    insights = Column(Text, default="[]")
    recommendations = Column(Text, default="[]")
    generated_at = Column(DateTime, default=datetime.utcnow)
    metadata_json = Column(Text, default="{}")

    def __repr__(self):
        return f"<ReportRecord(type={self.report_type}, chain={self.chain})>"


class GasRecord(Base):
    __tablename__ = "gas_prices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chain = Column(String(50), nullable=False, index=True)
    safe_low = Column(Float, default=0.0)
    standard = Column(Float, default=0.0)
    fast = Column(Float, default=0.0)
    instant = Column(Float, default=0.0)
    base_fee = Column(Float, default=0.0)
    timestamp = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<GasRecord(chain={self.chain}, standard={self.standard})>"


class IndexerStateRecord(Base):
    __tablename__ = "indexer_state"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chain = Column(String(50), nullable=False, unique=True, index=True)
    last_block = Column(Integer, default=0)
    last_sync = Column(DateTime, default=datetime.utcnow)
    total_transactions = Column(Integer, default=0)
    total_blocks = Column(Integer, default=0)
    status = Column(String(20), default="idle")
    errors = Column(Integer, default=0)
    last_error = Column(Text, default="")

    def __repr__(self):
        return f"<IndexerStateRecord(chain={self.chain}, block={self.last_block})>"


class Database:
    """Main database manager."""

    def __init__(self, config: Optional[DatabaseConfig] = None):
        self.config = config or get_config().database
        self.engine = create_engine(self.config.url, echo=self.config.echo)
        self.SessionFactory = sessionmaker(bind=self.engine)
        Base.metadata.create_all(self.engine)

    def get_session(self) -> Session:
        return self.SessionFactory()

    def close(self) -> None:
        self.engine.dispose()

    # Block operations
    def save_block(self, block_data: Dict[str, Any]) -> None:
        with self.get_session() as session:
            record = BlockRecord(**block_data)
            session.add(record)
            session.commit()

    def get_latest_block(self, chain: str) -> Optional[BlockRecord]:
        with self.get_session() as session:
            return (
                session.query(BlockRecord)
                .filter(BlockRecord.chain == chain)
                .order_by(BlockRecord.block_number.desc())
                .first()
            )

    def get_blocks(self, chain: str, from_block: int, to_block: int) -> List[BlockRecord]:
        with self.get_session() as session:
            return (
                session.query(BlockRecord)
                .filter(
                    BlockRecord.chain == chain,
                    BlockRecord.block_number >= from_block,
                    BlockRecord.block_number <= to_block,
                )
                .order_by(BlockRecord.block_number)
                .all()
            )

    # Transaction operations
    def save_transaction(self, tx_data: Dict[str, Any]) -> None:
        with self.get_session() as session:
            record = TransactionRecord(**tx_data)
            session.add(record)
            session.commit()

    def save_transactions_batch(self, tx_list: List[Dict[str, Any]]) -> int:
        with self.get_session() as session:
            count = 0
            for tx_data in tx_list:
                record = TransactionRecord(**tx_data)
                session.add(record)
                count += 1
            session.commit()
            return count

    def get_transactions_by_address(self, chain: str, address: str, limit: int = 100) -> List[TransactionRecord]:
        with self.get_session() as session:
            return (
                session.query(TransactionRecord)
                .filter(
                    TransactionRecord.chain == chain,
                    (TransactionRecord.from_address == address.lower()) |
                    (TransactionRecord.to_address == address.lower()),
                )
                .order_by(TransactionRecord.timestamp.desc())
                .limit(limit)
                .all()
            )

    def get_large_transactions(self, chain: str, min_value: float, limit: int = 100) -> List[TransactionRecord]:
        with self.get_session() as session:
            return (
                session.query(TransactionRecord)
                .filter(
                    TransactionRecord.chain == chain,
                    TransactionRecord.value >= min_value,
                )
                .order_by(TransactionRecord.value.desc())
                .limit(limit)
                .all()
            )

    def get_transaction_count(self, chain: str) -> int:
        with self.get_session() as session:
            return session.query(func.count(TransactionRecord.id)).filter(
                TransactionRecord.chain == chain
            ).scalar() or 0

    # Pattern operations
    def save_pattern(self, pattern_data: Dict[str, Any]) -> None:
        with self.get_session() as session:
            record = PatternRecord(**pattern_data)
            session.add(record)
            session.commit()

    def get_patterns(self, chain: Optional[str] = None, pattern_type: Optional[str] = None,
                     limit: int = 100) -> List[PatternRecord]:
        with self.get_session() as session:
            query = session.query(PatternRecord)
            if chain:
                query = query.filter(PatternRecord.chain == chain)
            if pattern_type:
                query = query.filter(PatternRecord.pattern_type == pattern_type)
            return query.order_by(PatternRecord.detected_at.desc()).limit(limit).all()

    # Whale alert operations
    def save_whale_alert(self, alert_data: Dict[str, Any]) -> None:
        with self.get_session() as session:
            record = WhaleAlertRecord(**alert_data)
            session.add(record)
            session.commit()

    def get_whale_alerts(self, chain: Optional[str] = None, limit: int = 100) -> List[WhaleAlertRecord]:
        with self.get_session() as session:
            query = session.query(WhaleAlertRecord)
            if chain:
                query = query.filter(WhaleAlertRecord.chain == chain)
            return query.order_by(WhaleAlertRecord.timestamp.desc()).limit(limit).all()

    # Network health operations
    def save_network_health(self, health_data: Dict[str, Any]) -> None:
        with self.get_session() as session:
            record = NetworkHealthRecord(**health_data)
            session.add(record)
            session.commit()

    def get_latest_network_health(self, chain: str) -> Optional[NetworkHealthRecord]:
        with self.get_session() as session:
            return (
                session.query(NetworkHealthRecord)
                .filter(NetworkHealthRecord.chain == chain)
                .order_by(NetworkHealthRecord.timestamp.desc())
                .first()
            )

    def get_network_health_history(self, chain: str, limit: int = 100) -> List[NetworkHealthRecord]:
        with self.get_session() as session:
            return (
                session.query(NetworkHealthRecord)
                .filter(NetworkHealthRecord.chain == chain)
                .order_by(NetworkHealthRecord.timestamp.desc())
                .limit(limit)
                .all()
            )

    # Token flow operations
    def save_token_flow(self, flow_data: Dict[str, Any]) -> None:
        with self.get_session() as session:
            record = TokenFlowRecord(**flow_data)
            session.add(record)
            session.commit()

    def get_token_flows(self, chain: Optional[str] = None, limit: int = 100) -> List[TokenFlowRecord]:
        with self.get_session() as session:
            query = session.query(TokenFlowRecord)
            if chain:
                query = query.filter(TokenFlowRecord.chain == chain)
            return query.order_by(TokenFlowRecord.timestamp.desc()).limit(limit).all()

    # DeFi protocol operations
    def save_defi_protocol(self, protocol_data: Dict[str, Any]) -> None:
        with self.get_session() as session:
            record = DeFiProtocolRecord(**protocol_data)
            session.add(record)
            session.commit()

    def get_defi_protocols(self, chain: Optional[str] = None, limit: int = 100) -> List[DeFiProtocolRecord]:
        with self.get_session() as session:
            query = session.query(DeFiProtocolRecord)
            if chain:
                query = query.filter(DeFiProtocolRecord.chain == chain)
            return query.order_by(DeFiProtocolRecord.tvl.desc()).limit(limit).all()

    # Report operations
    def save_report(self, report_data: Dict[str, Any]) -> None:
        with self.get_session() as session:
            record = ReportRecord(**report_data)
            session.add(record)
            session.commit()

    def get_reports(self, chain: Optional[str] = None, limit: int = 20) -> List[ReportRecord]:
        with self.get_session() as session:
            query = session.query(ReportRecord)
            if chain:
                query = query.filter(ReportRecord.chain == chain)
            return query.order_by(ReportRecord.generated_at.desc()).limit(limit).all()

    # Gas operations
    def save_gas_price(self, gas_data: Dict[str, Any]) -> None:
        with self.get_session() as session:
            record = GasRecord(**gas_data)
            session.add(record)
            session.commit()

    def get_gas_history(self, chain: str, limit: int = 100) -> List[GasRecord]:
        with self.get_session() as session:
            return (
                session.query(GasRecord)
                .filter(GasRecord.chain == chain)
                .order_by(GasRecord.timestamp.desc())
                .limit(limit)
                .all()
            )

    # Indexer state operations
    def get_indexer_state(self, chain: str) -> Optional[IndexerStateRecord]:
        with self.get_session() as session:
            return session.query(IndexerStateRecord).filter(
                IndexerStateRecord.chain == chain
            ).first()

    def save_indexer_state(self, state_data: Dict[str, Any]) -> None:
        with self.get_session() as session:
            existing = session.query(IndexerStateRecord).filter(
                IndexerStateRecord.chain == state_data.get("chain")
            ).first()
            if existing:
                for k, v in state_data.items():
                    setattr(existing, k, v)
            else:
                record = IndexerStateRecord(**state_data)
                session.add(record)
            session.commit()

    # Utility methods
    def get_stats(self) -> Dict[str, int]:
        with self.get_session() as session:
            return {
                "blocks": session.query(func.count(BlockRecord.id)).scalar() or 0,
                "transactions": session.query(func.count(TransactionRecord.id)).scalar() or 0,
                "patterns": session.query(func.count(PatternRecord.id)).scalar() or 0,
                "whale_alerts": session.query(func.count(WhaleAlertRecord.id)).scalar() or 0,
                "reports": session.query(func.count(ReportRecord.id)).scalar() or 0,
            }

    def clear_all(self) -> None:
        with self.get_session() as session:
            for table in reversed(Base.metadata.sorted_tables):
                session.execute(table.delete())
            session.commit()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
