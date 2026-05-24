import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
"""Tests for core.config module."""
import pytest
import os

from core.config import (
    AlertConfig, AppConfig, ChainConfig, DatabaseConfig,
    get_config, set_config, reset_config,
)
from core.models import Chain


class TestChainConfig:
    def test_creation(self, chain_config_eth):
        assert chain_config_eth.chain == Chain.ETHEREUM
        assert chain_config_eth.chain_id == 1
        assert chain_config_eth.native_token == "ETH"

    def test_has_explorer_true(self, chain_config_eth):
        assert chain_config_eth.has_explorer is True

    def test_has_explorer_false(self):
        cfg = ChainConfig(chain=Chain.ETHEREUM)
        assert cfg.has_explorer is False

    def test_defaults(self):
        cfg = ChainConfig(chain=Chain.BSC)
        assert cfg.enabled is True
        assert cfg.confirmations_required == 12


class TestDatabaseConfig:
    def test_default(self):
        cfg = DatabaseConfig()
        assert cfg.url == "sqlite:///chain_analytics.db"
        assert cfg.is_sqlite is True

    def test_non_sqlite(self):
        cfg = DatabaseConfig(url="postgresql://localhost/test")
        assert cfg.is_sqlite is False


class TestAlertConfig:
    def test_defaults(self):
        cfg = AlertConfig()
        assert cfg.whale_threshold_eth == 100.0
        assert cfg.whale_threshold_bnb == 500.0

    def test_get_whale_threshold(self):
        cfg = AlertConfig()
        assert cfg.get_whale_threshold(Chain.ETHEREUM) == 100.0
        assert cfg.get_whale_threshold(Chain.BSC) == 500.0
        assert cfg.get_whale_threshold(Chain.POLYGON) == 10000.0
        assert cfg.get_whale_threshold(Chain.ARBITRUM) == 100.0


class TestAppConfig:
    def test_defaults(self):
        cfg = AppConfig()
        assert cfg.app_name == "ChainAnalyticsDashboard"
        assert cfg.version == "1.0.0"
        assert cfg.web_port == 5000

    def test_default_factory(self):
        cfg = AppConfig.default()
        assert "ethereum" in cfg.chains
        assert "bsc" in cfg.chains
        assert "polygon" in cfg.chains
        assert "arbitrum" in cfg.chains
        assert "base" in cfg.chains
        assert "optimism" in cfg.chains

    def test_get_chain_config(self, app_config):
        cfg = app_config.get_chain_config(Chain.ETHEREUM)
        assert cfg is not None
        assert cfg.chain == Chain.ETHEREUM

    def test_get_chain_config_none(self):
        cfg = AppConfig()
        assert cfg.get_chain_config(Chain.ETHEREUM) is None

    def test_get_enabled_chains(self, app_config):
        enabled = app_config.get_enabled_chains()
        assert len(enabled) == 2

    def test_get_enabled_chains_disabled(self):
        cfg = AppConfig(chains={
            "ethereum": ChainConfig(chain=Chain.ETHEREUM, enabled=False),
            "bsc": ChainConfig(chain=Chain.BSC, enabled=True),
        })
        enabled = cfg.get_enabled_chains()
        assert len(enabled) == 1


class TestConfigSingleton:
    def setup_method(self):
        reset_config()

    def teardown_method(self):
        reset_config()

    def test_get_config(self):
        cfg = get_config()
        assert isinstance(cfg, AppConfig)

    def test_set_config(self):
        custom = AppConfig(app_name="TestApp")
        set_config(custom)
        assert get_config().app_name == "TestApp"

    def test_reset_config(self):
        cfg1 = get_config()
        reset_config()
        cfg2 = get_config()
        assert cfg1 is not cfg2

    def test_singleton(self):
        cfg1 = get_config()
        cfg2 = get_config()
        assert cfg1 is cfg2
