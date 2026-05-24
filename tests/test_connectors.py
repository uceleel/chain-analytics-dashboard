"""Tests for connectors module."""
import pytest
from unittest.mock import MagicMock, patch

from core.config import AppConfig, ChainConfig, DatabaseConfig
from core.models import Chain, BlockInfo, Transaction
from core.exceptions import RPCError, ExplorerAPIError, DeFiAPIError, ConnectorError
from connectors.blockchain_connector import BlockchainConnector
from connectors.explorer_connector import ExplorerConnector, EXPLORER_MAP
from connectors.defi_connector import DeFiConnector, CHAIN_LLAMA_MAP


class TestBlockchainConnectorInit:
    @patch("connectors.blockchain_connector.requests.Session")
    def test_init(self, mock_session_cls, app_config):
        connector = BlockchainConnector(app_config)
        assert connector.config == app_config
        assert connector._request_id == 0

    @patch("connectors.blockchain_connector.requests.Session")
    def test_next_id(self, mock_session_cls, app_config):
        connector = BlockchainConnector(app_config)
        id1 = connector._next_id()
        id2 = connector._next_id()
        assert id2 == id1 + 1


class TestBlockchainConnectorParsing:
    @patch("connectors.blockchain_connector.requests.Session")
    def test_parse_block(self, mock_session_cls, app_config):
        connector = BlockchainConnector(app_config)
        raw = {
            "number": "0x112a880",
            "hash": "0x" + "ab" * 32,
            "parentHash": "0x" + "cd" * 32,
            "timestamp": "0x65550000",
            "gasUsed": "0xe4e1c0",
            "gasLimit": "0x1c9c380",
            "baseFeePerGas": "0x4a817c800",
            "transactions": ["0x1", "0x2"],
            "miner": "0x" + "11" * 20,
            "extraData": "0x",
        }
        block = connector._parse_block(raw, Chain.ETHEREUM)
        assert isinstance(block, BlockInfo)
        assert block.chain == Chain.ETHEREUM
        assert block.transaction_count == 2

    @patch("connectors.blockchain_connector.requests.Session")
    def test_parse_transaction(self, mock_session_cls, app_config):
        connector = BlockchainConnector(app_config)
        raw = {
            "hash": "0x" + "aa" * 32,
            "from": "0x" + "11" * 20,
            "to": "0x" + "22" * 20,
            "value": "0xde0b6b3a7640000",
            "gas": "0x5208",
            "gasPrice": "0x4a817c800",
            "blockNumber": "0x112a880",
            "nonce": "0x1",
            "input": "0x",
            "transactionIndex": "0x0",
        }
        receipt = {
            "gasUsed": "0x5208",
            "status": "0x1",
            "contractAddress": None,
        }
        tx = connector._parse_transaction(raw, receipt, Chain.ETHEREUM)
        assert isinstance(tx, Transaction)
        assert tx.hash == "0x" + "aa" * 32
        assert tx.status is True

    @patch("connectors.blockchain_connector.requests.Session")
    def test_parse_transaction_no_receipt(self, mock_session_cls, app_config):
        connector = BlockchainConnector(app_config)
        raw = {
            "hash": "0x" + "aa" * 32,
            "from": "0x" + "11" * 20,
            "to": "0x" + "22" * 20,
            "value": "0x0",
            "gas": "0x5208",
            "gasPrice": "0x0",
            "blockNumber": "0x1",
            "nonce": "0x0",
            "input": "0x",
            "transactionIndex": "0x0",
        }
        tx = connector._parse_transaction(raw, None, Chain.ETHEREUM)
        assert tx.gas_used == 0


class TestBlockchainConnectorRPCCall:
    @patch("connectors.blockchain_connector.requests.Session")
    def test_rpc_no_config(self, mock_session_cls):
        config = AppConfig(chains={})
        connector = BlockchainConnector(config)
        with pytest.raises(RPCError, match="No config"):
            connector._rpc_call(Chain.ETHEREUM, "eth_blockNumber")

    @patch("connectors.blockchain_connector.requests.Session")
    def test_rpc_no_url(self, mock_session_cls):
        config = AppConfig(chains={"ethereum": ChainConfig(chain=Chain.ETHEREUM, rpc_url="")})
        connector = BlockchainConnector(config)
        with pytest.raises(RPCError, match="No RPC URL"):
            connector._rpc_call(Chain.ETHEREUM, "eth_blockNumber")


class TestBlockchainConnectorContext:
    @patch("connectors.blockchain_connector.requests.Session")
    def test_context_manager(self, mock_session_cls, app_config):
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        with BlockchainConnector(app_config) as connector:
            assert connector is not None
        mock_session.close.assert_called_once()


class TestExplorerConnectorInit:
    @patch("connectors.explorer_connector.requests.Session")
    def test_init(self, mock_session_cls, app_config):
        connector = ExplorerConnector(app_config)
        assert connector.config == app_config

    @patch("connectors.explorer_connector.requests.Session")
    def test_context_manager(self, mock_session_cls, app_config):
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        with ExplorerConnector(app_config) as connector:
            pass
        mock_session.close.assert_called_once()


class TestExplorerConnectorAPI:
    @patch("connectors.explorer_connector.requests.Session")
    def test_api_no_config(self, mock_session_cls):
        config = AppConfig(chains={})
        connector = ExplorerConnector(config)
        with pytest.raises(ExplorerAPIError):
            connector._api_call(Chain.ETHEREUM, {})


class TestExplorerMap:
    def test_explorer_map_keys(self):
        assert Chain.ETHEREUM in EXPLORER_MAP
        assert Chain.BSC in EXPLORER_MAP
        assert Chain.POLYGON in EXPLORER_MAP

    def test_explorer_map_values(self):
        for chain, (name, key_env) in EXPLORER_MAP.items():
            assert isinstance(name, str)
            assert isinstance(key_env, str)


class TestDeFiConnectorInit:
    @patch("connectors.defi_connector.requests.Session")
    def test_init(self, mock_session_cls, app_config):
        connector = DeFiConnector(app_config)
        assert connector.config == app_config

    @patch("connectors.defi_connector.requests.Session")
    def test_context_manager(self, mock_session_cls, app_config):
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        with DeFiConnector(app_config) as connector:
            pass
        mock_session.close.assert_called_once()


class TestCHAIN_LLAMA_MAP:
    def test_llama_map_keys(self):
        assert Chain.ETHEREUM in CHAIN_LLAMA_MAP
        assert Chain.BSC in CHAIN_LLAMA_MAP

    def test_llama_map_values(self):
        assert CHAIN_LLAMA_MAP[Chain.ETHEREUM] == "Ethereum"
        assert CHAIN_LLAMA_MAP[Chain.BSC] == "Binance"


class TestDeFiConnectorChainConversion:
    @patch("connectors.defi_connector.requests.Session")
    def test_llama_chain_to_enum(self, mock_session_cls, app_config):
        connector = DeFiConnector(app_config)
        assert connector._llama_chain_to_enum("Ethereum") == Chain.ETHEREUM
        assert connector._llama_chain_to_enum("Unknown") is None
