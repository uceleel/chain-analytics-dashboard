# 🔗 ChainAnalyticsDashboard

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Tests](https://img.shields.io/badge/tests-150%2B-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)
![SQLAlchemy](https://img.shields.io/badge/sqlalchemy-2.0%2B-red)
![Flask](https://img.shields.io/badge/flask-3.0%2B-orange)

**Multi-Agent Blockchain Analytics & Intelligence Platform** — A modular system of cooperating agents that indexes blockchain data, detects transaction patterns, monitors whale activity, analyzes gas trends, and generates actionable intelligence reports across multiple EVM chains.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     Orchestrator Layer                       │
│  ┌───────────┐ ┌──────────────┐ ┌────────────────────────┐ │
│  │  Indexer   │ │   Pattern    │ │  Network Analyzer      │ │
│  │  Agent     │ │   Detector   │ │  Agent                 │ │
│  └─────┬─────┘ └──────┬───────┘ └───────────┬────────────┘ │
│        │              │                      │              │
│  ┌─────┴─────┐ ┌──────┴───────┐ ┌───────────┴────────────┐ │
│  │  Token    │ │   DeFi       │ │  Report Generator      │ │
│  │  Analyzer │ │   Tracker    │ │  Agent                 │ │
│  └─────┬─────┘ └──────┬───────┘ └───────────┬────────────┘ │
├────────┼──────────────┼──────────────────────┼──────────────┤
│        │    Analyzers  │                      │              │
│  ┌─────┴──────┐ ┌─────┴───────┐ ┌────────────┴───────────┐ │
│  │ Transaction│ │ Gas         │ │ Whale Tracker          │ │
│  │ Analyzer   │ │ Analyzer    │ │                        │ │
│  └─────┬──────┘ └─────┬───────┘ └────────────┬───────────┘ │
├────────┼──────────────┼──────────────────────┼──────────────┤
│        │    Connectors│                      │              │
│  ┌─────┴──────┐ ┌─────┴───────┐ ┌────────────┴───────────┐ │
│  │ Blockchain │ │ Explorer    │ │ DeFi Connector         │ │
│  │ Connector  │ │ Connector   │ │ (DeFiLlama / Dune)     │ │
│  └─────┬──────┘ └─────┬───────┘ └────────────┬───────────┘ │
├────────┼──────────────┼──────────────────────┼──────────────┤
│                     Storage Layer                           │
│  ┌────────────────────────────────────────────────────────┐ │
│  │             Database (SQLAlchemy + SQLite)              │ │
│  └────────────────────────────────────────────────────────┘ │
├──────────────────────────────────────────────────────────────┤
│                     Core Layer                               │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────────────┐ │
│  │  Models       │ │  Config      │ │  Exceptions          │ │
│  │  (Dataclasses)│ │  (Singleton) │ │  (Hierarchy)         │ │
│  └──────────────┘ └──────────────┘ └──────────────────────┘ │
└──────────────────────────────────────────────────────────────┘
```

## Supported Chains

| Chain | Chain ID | Block Time | Native Token |
|-------|----------|------------|--------------|
| Ethereum | 1 | 12s | ETH |
| BNB Smart Chain | 56 | 3s | BNB |
| Polygon | 137 | 2s | MATIC |
| Arbitrum | 42161 | 0.25s | ETH |
| Base | 8453 | 2s | ETH |
| Optimism | 10 | 2s | ETH |

## Features

- **🔗 Multi-Chain Indexing** — Block and transaction indexing across 6 EVM chains
- **🐋 Whale Tracking** — Real-time monitoring of large transactions with exchange detection
- **🔍 Pattern Detection** — Whale movements, wash trading, MEV, arbitrage, flash loans, token dumps, accumulation
- **⛽ Gas Analysis** — Trend detection, prediction, congestion estimation, optimal timing
- **📊 Network Health** — TPS, block time, congestion, health scoring, recommendations
- **🪙 Token Analysis** — Flow analysis, holder concentration, unusual transfer detection
- **🏦 DeFi Tracking** — TVL monitoring, yield analysis, protocol comparison (DeFiLlama integration)
- **📝 Report Generation** — Automated daily/weekly/monthly reports with insights and recommendations
- **💾 Persistent Storage** — SQLAlchemy ORM with full CRUD for all analytics data

## Quick Start

```bash
# Install
pip install -e .

# Configure (optional environment variables)
export ETH_RPC_URL=https://eth.llamarpc.com
export ETHERSCAN_API_KEY=your_key

# Run
chain-analytics

# Or use programmatically
from agents import IndexerAgent
from core.models import Chain

agent = IndexerAgent()
agent.run(Chain.ETHEREUM, from_block=18000000, to_block=18000100)
```

## Running Tests

```bash
pip install -e ".[dev]"
pytest tests/ -v
```

## Project Structure

```
chain-analytics-dashboard/
├── src/
│   ├── core/           # Models, config, exceptions
│   ├── connectors/     # Blockchain, Explorer, DeFi API clients
│   ├── analyzers/      # Transaction, Gas, Whale analyzers
│   ├── agents/         # Indexer, Pattern Detector, Network, Token, DeFi, Report
│   ├── storage/        # SQLAlchemy database layer
│   └── utils/          # Math/statistics utilities, validators
├── tests/              # 150+ tests across 16 test files
├── setup.py
└── requirements.txt
```

## License

MIT
