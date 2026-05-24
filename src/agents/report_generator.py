"""Report Generator Agent - Generates analytics reports and insights."""
from __future__ import annotations

import logging
import time
import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from core.config import AppConfig, get_config
from core.exceptions import ReportGenerationError
from core.models import (
    AgentStatus, AnalyticsReport, Chain, ChainMetrics, DeFiProtocol,
    NetworkHealth, ReportType, Severity, TokenFlow, TransactionPattern, WhaleAlert, GasEstimate,
)
from storage.database import Database

logger = logging.getLogger(__name__)


class ReportGeneratorAgent:
    """Generates analytics reports and insights from collected data."""

    def __init__(
        self,
        config: Optional[AppConfig] = None,
        database: Optional[Database] = None,
    ):
        self.config = config or get_config()
        self.database = database
        self._status = AgentStatus.IDLE
        self._last_error: str = ""
        self._start_time: Optional[float] = None
        self._reports: List[AnalyticsReport] = []

    def run(self, chain: Chain, report_type: ReportType = ReportType.DAILY, **kwargs) -> Dict[str, Any]:
        self._status = AgentStatus.RUNNING
        self._start_time = time.time()
        try:
            report = self.process(chain, report_type, **kwargs)
            self._status = AgentStatus.COMPLETED
            return {
                "report_id": report.report_id,
                "title": report.title,
                "patterns": report.total_patterns,
                "critical_alerts": len(report.critical_alerts),
                "insights": len(report.insights),
                "total_tvl": report.total_tvl,
                "elapsed_seconds": round(time.time() - self._start_time, 2),
            }
        except Exception as e:
            self._last_error = str(e)
            self._status = AgentStatus.ERROR
            raise ReportGenerationError(f"Report generation failed: {e}")

    def process(
        self,
        chain: Chain,
        report_type: ReportType = ReportType.DAILY,
        chain_metrics: Optional[ChainMetrics] = None,
        network_health: Optional[NetworkHealth] = None,
        patterns: Optional[List[TransactionPattern]] = None,
        token_flows: Optional[List[TokenFlow]] = None,
        defi_protocols: Optional[List[DeFiProtocol]] = None,
        whale_alerts: Optional[List[WhaleAlert]] = None,
        gas_estimate: Optional[GasEstimate] = None,
    ) -> AnalyticsReport:
        try:
            title = self._generate_title(chain, report_type)
            summary = self._generate_summary(
                chain, chain_metrics, network_health, patterns, token_flows,
                defi_protocols, whale_alerts,
            )
            insights = self._generate_insights(
                chain, chain_metrics, network_health, patterns,
                token_flows, defi_protocols, whale_alerts, gas_estimate,
            )
            recommendations = self._generate_recommendations(
                chain, network_health, patterns, gas_estimate,
            )

            now = datetime.utcnow()
            period_start, period_end = self._get_period(report_type, now)

            report = AnalyticsReport(
                report_type=report_type,
                chain=chain,
                title=title,
                summary=summary,
                chain_metrics=chain_metrics,
                network_health=network_health,
                patterns=patterns or [],
                token_flows=token_flows or [],
                defi_protocols=defi_protocols or [],
                whale_alerts=whale_alerts or [],
                gas_estimate=gas_estimate,
                insights=insights,
                recommendations=recommendations,
                generated_at=now,
                period_start=period_start,
                period_end=period_end,
            )

            self._reports.append(report)

            if self.database:
                self._save_report(report)

            return report
        except Exception as e:
            logger.error(f"Report generation error: {e}")
            raise ReportGenerationError(f"Failed to generate report: {e}")

    def _generate_title(self, chain: Chain, report_type: ReportType) -> str:
        type_labels = {
            ReportType.DAILY: "Daily",
            ReportType.WEEKLY: "Weekly",
            ReportType.MONTHLY: "Monthly",
            ReportType.CUSTOM: "Custom",
            ReportType.ALERT: "Alert",
        }
        label = type_labels.get(report_type, "Analytics")
        return f"{label} Report - {chain.value.capitalize()} Network"

    def _generate_summary(
        self, chain: Chain, metrics: Optional[ChainMetrics], health: Optional[NetworkHealth],
        patterns: Optional[List[TransactionPattern]], token_flows: Optional[List[TokenFlow]],
        defi: Optional[List[DeFiProtocol]], whales: Optional[List[WhaleAlert]],
    ) -> str:
        parts = [f"Analytics summary for {chain.value.capitalize()} network."]
        if health:
            parts.append(f"Network health: {health.status_label} ({health.health_score:.0f}/100).")
            parts.append(f"Current TPS: {health.tps:.1f}, congestion: {health.congestion_level}.")
        if metrics:
            parts.append(f"Block #{metrics.block_number}, gas price: {metrics.gas_price:.1f} Gwei.")
        if patterns:
            critical = [p for p in patterns if p.is_critical]
            parts.append(f"Detected {len(patterns)} patterns ({len(critical)} critical).")
        if whales:
            total_whale = sum(w.value for w in whales)
            parts.append(f"{len(whales)} whale alerts totaling {total_whale:.2f}.")
        if defi:
            total_tvl = sum(p.tvl for p in defi)
            parts.append(f"DeFi TVL: ${total_tvl:,.0f} across {len(defi)} protocols.")
        if token_flows:
            accumulating = sum(1 for f in token_flows if f.is_accumulating)
            parts.append(f"Tracking {len(token_flows)} tokens ({accumulating} accumulating).")
        return " ".join(parts)

    def _generate_insights(
        self, chain: Chain, metrics: Optional[ChainMetrics], health: Optional[NetworkHealth],
        patterns: Optional[List[TransactionPattern]], token_flows: Optional[List[TokenFlow]],
        defi: Optional[List[DeFiProtocol]], whales: Optional[List[WhaleAlert]],
        gas: Optional[GasEstimate],
    ) -> List[str]:
        insights = []
        if health:
            if health.health_score >= 90:
                insights.append(f"Network is in excellent condition with score {health.health_score:.0f}/100.")
            elif health.health_score < 50:
                insights.append(f"⚠️ Network health degraded: {health.health_score:.0f}/100.")
            if health.gas_trend == "rising":
                insights.append("Gas prices are trending upward - expect higher fees.")
            elif health.gas_trend == "falling":
                insights.append("Gas prices are trending downward - good time for transactions.")

        if patterns:
            by_type = {}
            for p in patterns:
                by_type[p.pattern_type.value] = by_type.get(p.pattern_type.value, 0) + 1
            for ptype, count in sorted(by_type.items(), key=lambda x: x[1], reverse=True):
                insights.append(f"Detected {count} {ptype} patterns.")

        if whales:
            exchange_deposits = [w for w in whales if w.direction == "deposit"]
            exchange_withdrawals = [w for w in whales if w.direction == "withdrawal"]
            if exchange_deposits:
                insights.append(f"{len(exchange_deposits)} whale deposits to exchanges (potential selling pressure).")
            if exchange_withdrawals:
                insights.append(f"{len(exchange_withdrawals)} whale withdrawals from exchanges (potential accumulation).")

        if defi:
            growing = [p for p in defi if p.is_growing]
            declining = [p for p in defi if p.tvl_change_24h < -10]
            if growing:
                insights.append(f"{len(growing)} DeFi protocols showing growth.")
            if declining:
                insights.append(f"⚠️ {len(declining)} protocols with >10% TVL decline.")

        if gas:
            if gas.trend == "rising":
                insights.append(f"Gas prediction: rising trend, {gas.prediction_1h:.1f} Gwei in 1h.")
            insights.append(f"Current gas: safe={gas.safe_low:.1f}, standard={gas.standard:.1f}, fast={gas.fast:.1f}.")

        if not insights:
            insights.append("No significant events detected in this period.")

        return insights

    def _generate_recommendations(
        self, chain: Chain, health: Optional[NetworkHealth],
        patterns: Optional[List[TransactionPattern]], gas: Optional[GasEstimate],
    ) -> List[str]:
        recs = []
        if health:
            if not health.is_healthy:
                recs.append("Monitor network conditions closely.")
            if health.congestion_level in ("high", "moderate"):
                recs.append("Consider batching transactions to reduce gas costs.")
        if patterns:
            wash = [p for p in patterns if p.pattern_type.value == "wash_trading"]
            if wash:
                recs.append("Investigate suspected wash trading activity.")
            mev = [p for p in patterns if p.pattern_type.value == "mev"]
            if mev:
                recs.append("Use private mempools to protect against MEV.")
        if gas and gas.trend == "rising":
            recs.append("Schedule non-urgent transactions during low-gas periods.")
        if not recs:
            recs.append("Continue regular monitoring.")
        return recs

    def _get_period(self, report_type: ReportType, now: datetime) -> tuple:
        if report_type == ReportType.DAILY:
            return (now - timedelta(days=1), now)
        elif report_type == ReportType.WEEKLY:
            return (now - timedelta(weeks=1), now)
        elif report_type == ReportType.MONTHLY:
            return (now - timedelta(days=30), now)
        return (now - timedelta(hours=1), now)

    def _save_report(self, report: AnalyticsReport) -> None:
        try:
            self.database.save_report({
                "report_id": report.report_id,
                "report_type": report.report_type.value,
                "chain": report.chain.value,
                "title": report.title,
                "summary": report.summary,
                "insights": json.dumps(report.insights),
                "recommendations": json.dumps(report.recommendations),
                "generated_at": report.generated_at,
            })
        except Exception as e:
            logger.error(f"Failed to save report: {e}")

    def status(self) -> Dict[str, Any]:
        elapsed = time.time() - self._start_time if self._start_time else 0
        return {
            "agent": "report_generator",
            "status": self._status.value,
            "reports_generated": len(self._reports),
            "elapsed_seconds": round(elapsed, 2),
            "last_error": self._last_error,
        }

    def get_reports(self, chain: Optional[Chain] = None, limit: int = 20) -> List[AnalyticsReport]:
        result = self._reports
        if chain:
            result = [r for r in result if r.chain == chain]
        return result[-limit:]

    def get_latest_report(self, chain: Optional[Chain] = None) -> Optional[AnalyticsReport]:
        reports = self.get_reports(chain, limit=1)
        return reports[-1] if reports else None

    def export_report_json(self, report: AnalyticsReport) -> str:
        data = {
            "report_id": report.report_id,
            "report_type": report.report_type.value,
            "chain": report.chain.value,
            "title": report.title,
            "summary": report.summary,
            "insights": report.insights,
            "recommendations": report.recommendations,
            "generated_at": report.generated_at.isoformat(),
            "patterns_count": report.total_patterns,
            "critical_alerts": len(report.critical_alerts),
            "total_whale_volume": report.total_whale_volume,
            "total_tvl": report.total_tvl,
        }
        return json.dumps(data, indent=2)

    def reset(self) -> None:
        self._reports.clear()
        self._status = AgentStatus.IDLE
        self._last_error = ""
