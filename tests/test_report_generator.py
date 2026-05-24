"""Tests for agents.report_generator module."""
import pytest
import json
from unittest.mock import MagicMock
from datetime import datetime

from core.config import AppConfig
from core.models import (
    AgentStatus, AnalyticsReport, Chain, ChainMetrics, DeFiProtocol,
    GasEstimate, NetworkHealth, PatternType, ReportType, Severity,
    TokenFlow, TransactionPattern, WhaleAlert,
)
from core.exceptions import ReportGenerationError
from agents.report_generator import ReportGeneratorAgent


@pytest.fixture
def report_agent(app_config, mock_database):
    return ReportGeneratorAgent(config=app_config, database=mock_database)


@pytest.fixture
def report_agent_no_db(app_config):
    return ReportGeneratorAgent(config=app_config, database=None)


class TestReportGeneratorInit:
    def test_init(self, report_agent):
        assert report_agent._status == AgentStatus.IDLE
        assert len(report_agent._reports) == 0


class TestRun:
    def test_run_success(self, report_agent):
        result = report_agent.run(Chain.ETHEREUM, ReportType.DAILY)
        assert "report_id" in result
        assert "title" in result
        assert report_agent._status == AgentStatus.COMPLETED

    def test_run_error(self, report_agent):
        report_agent._generate_title = MagicMock(side_effect=Exception("fail"))
        with pytest.raises(ReportGenerationError):
            report_agent.run(Chain.ETHEREUM)


class TestProcess:
    def test_process_basic(self, report_agent):
        report = report_agent.process(Chain.ETHEREUM, ReportType.DAILY)
        assert isinstance(report, AnalyticsReport)
        assert report.chain == Chain.ETHEREUM
        assert report.report_type == ReportType.DAILY

    def test_process_with_all_data(self, report_agent):
        metrics = ChainMetrics(chain=Chain.ETHEREUM, block_number=18000000, gas_price=30)
        health = NetworkHealth(chain=Chain.ETHEREUM, health_score=85, tps=15)
        patterns = [
            TransactionPattern(pattern_type=PatternType.WHALE_MOVEMENT, severity=Severity.HIGH),
        ]
        whales = [WhaleAlert(chain=Chain.ETHEREUM, value=500)]
        defi = [DeFiProtocol(name="Uniswap", chain=Chain.ETHEREUM, tvl=5000000)]
        gas = GasEstimate(chain=Chain.ETHEREUM, safe_low=10, standard=20, fast=30)
        tokens = [TokenFlow(token_address="0x", token_symbol="USDC", chain=Chain.ETHEREUM, net_flow=100)]

        report = report_agent.process(
            Chain.ETHEREUM, ReportType.DAILY,
            chain_metrics=metrics, network_health=health,
            patterns=patterns, whale_alerts=whales,
            defi_protocols=defi, gas_estimate=gas,
            token_flows=tokens,
        )
        assert report.total_patterns == 1
        assert len(report.insights) > 0

    def test_process_weekly(self, report_agent):
        report = report_agent.process(Chain.BSC, ReportType.WEEKLY)
        assert "Weekly" in report.title

    def test_process_monthly(self, report_agent):
        report = report_agent.process(Chain.POLYGON, ReportType.MONTHLY)
        assert "Monthly" in report.title

    def test_process_saves_to_db(self, report_agent, mock_database):
        report_agent.process(Chain.ETHEREUM)
        mock_database.save_report.assert_called_once()


class TestGenerateTitle:
    def test_daily_title(self, report_agent):
        title = report_agent._generate_title(Chain.ETHEREUM, ReportType.DAILY)
        assert "Daily" in title
        assert "Ethereum" in title

    def test_alert_title(self, report_agent):
        title = report_agent._generate_title(Chain.BSC, ReportType.ALERT)
        assert "Alert" in title


class TestGenerateSummary:
    def test_summary_basic(self, report_agent):
        summary = report_agent._generate_summary(Chain.ETHEREUM, None, None, None, None, None, None)
        assert "Ethereum" in summary

    def test_summary_with_health(self, report_agent):
        health = NetworkHealth(chain=Chain.ETHEREUM, health_score=85, tps=15, congestion_level="low")
        summary = report_agent._generate_summary(Chain.ETHEREUM, None, health, None, None, None, None)
        assert "good" in summary or "85" in summary


class TestGenerateInsights:
    def test_insights_healthy(self, report_agent):
        health = NetworkHealth(chain=Chain.ETHEREUM, health_score=95, gas_trend="stable")
        insights = report_agent._generate_insights(Chain.ETHEREUM, None, health, None, None, None, None, None)
        assert any("excellent" in i.lower() or "95" in i for i in insights)

    def test_insights_unhealthy(self, report_agent):
        health = NetworkHealth(chain=Chain.ETHEREUM, health_score=30, gas_trend="rising")
        insights = report_agent._generate_insights(Chain.ETHEREUM, None, health, None, None, None, None, None)
        assert any("degraded" in i.lower() or "30" in i for i in insights)
        assert any("gas" in i.lower() for i in insights)

    def test_insights_empty(self, report_agent):
        insights = report_agent._generate_insights(Chain.ETHEREUM, None, None, None, None, None, None, None)
        assert len(insights) >= 1


class TestGenerateRecommendations:
    def test_recs_healthy(self, report_agent):
        health = NetworkHealth(chain=Chain.ETHEREUM, health_score=95, congestion_level="low")
        recs = report_agent._generate_recommendations(Chain.ETHEREUM, health, None, None)
        assert any("monitoring" in r.lower() or "continue" in r.lower() for r in recs)

    def test_recs_unhealthy(self, report_agent):
        health = NetworkHealth(chain=Chain.ETHEREUM, health_score=30, congestion_level="high")
        recs = report_agent._generate_recommendations(Chain.ETHEREUM, health, None, None)
        assert len(recs) > 0


class TestGetPeriod:
    def test_daily(self, report_agent):
        now = datetime.utcnow()
        start, end = report_agent._get_period(ReportType.DAILY, now)
        assert (now - start).days == 1

    def test_weekly(self, report_agent):
        now = datetime.utcnow()
        start, end = report_agent._get_period(ReportType.WEEKLY, now)
        assert (now - start).days == 7

    def test_monthly(self, report_agent):
        now = datetime.utcnow()
        start, end = report_agent._get_period(ReportType.MONTHLY, now)
        assert (now - start).days == 30


class TestGetReports:
    def test_get_reports(self, report_agent):
        report_agent.process(Chain.ETHEREUM)
        reports = report_agent.get_reports()
        assert len(reports) == 1

    def test_get_reports_filtered(self, report_agent):
        report_agent.process(Chain.ETHEREUM)
        assert len(report_agent.get_reports(chain=Chain.BSC)) == 0
        assert len(report_agent.get_reports(chain=Chain.ETHEREUM)) == 1

    def test_get_latest_report(self, report_agent):
        assert report_agent.get_latest_report() is None
        report_agent.process(Chain.ETHEREUM)
        assert report_agent.get_latest_report() is not None


class TestExportJSON:
    def test_export_json(self, report_agent):
        report = report_agent.process(Chain.ETHEREUM)
        json_str = report_agent.export_report_json(report)
        data = json.loads(json_str)
        assert "report_id" in data
        assert "title" in data


class TestStatus:
    def test_status(self, report_agent):
        status = report_agent.status()
        assert status["agent"] == "report_generator"
        assert status["reports_generated"] == 0


class TestReset:
    def test_reset(self, report_agent):
        report_agent.process(Chain.ETHEREUM)
        report_agent.reset()
        assert len(report_agent._reports) == 0
        assert report_agent._status == AgentStatus.IDLE
