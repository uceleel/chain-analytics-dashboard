"""Validation utilities."""
from __future__ import annotations

import re
from typing import Any, List, Optional

from core.exceptions import ValidationError
from core.models import Chain


ADDRESS_PATTERN = re.compile(r"^0x[0-9a-fA-F]{40}$")
TX_HASH_PATTERN = re.compile(r"^0x[0-9a-fA-F]{64}$")
BLOCK_HASH_PATTERN = re.compile(r"^0x[0-9a-fA-F]{64}$")


def validate_address(address: str, name: str = "address") -> str:
    if not address:
        raise ValidationError(f"{name} cannot be empty")
    if not ADDRESS_PATTERN.match(address):
        raise ValidationError(f"Invalid {name}: {address}")
    return address.lower()


def validate_tx_hash(tx_hash: str) -> str:
    if not tx_hash:
        raise ValidationError("Transaction hash cannot be empty")
    if not TX_HASH_PATTERN.match(tx_hash):
        raise ValidationError(f"Invalid transaction hash: {tx_hash}")
    return tx_hash.lower()


def validate_block_number(block: int) -> int:
    if block < 0:
        raise ValidationError(f"Block number cannot be negative: {block}")
    return block


def validate_chain(chain: str) -> Chain:
    try:
        return Chain(chain.lower())
    except ValueError:
        valid = [c.value for c in Chain]
        raise ValidationError(f"Invalid chain: {chain}. Valid: {valid}")


def validate_positive_number(value: float, name: str = "value") -> float:
    if value < 0:
        raise ValidationError(f"{name} must be non-negative: {value}")
    return value


def validate_url(url: str) -> str:
    if not url:
        raise ValidationError("URL cannot be empty")
    if not url.startswith(("http://", "https://")):
        raise ValidationError(f"Invalid URL: {url}")
    return url


def validate_percentage(value: float, name: str = "percentage") -> float:
    if not 0 <= value <= 100:
        raise ValidationError(f"{name} must be 0-100: {value}")
    return value


def validate_eth_value(value: float) -> float:
    if value < 0:
        raise ValidationError(f"ETH value cannot be negative: {value}")
    if value > 1e10:
        raise ValidationError(f"ETH value seems unreasonably large: {value}")
    return value


def validate_gas_price(gas_price: int) -> int:
    if gas_price < 0:
        raise ValidationError(f"Gas price cannot be negative: {gas_price}")
    return gas_price


def is_valid_address(address: str) -> bool:
    return bool(ADDRESS_PATTERN.match(address))


def is_valid_tx_hash(tx_hash: str) -> bool:
    return bool(TX_HASH_PATTERN.match(tx_hash))


def is_contract_address(address: str) -> bool:
    return is_valid_address(address)


def sanitize_string(value: str, max_length: int = 1000) -> str:
    value = value.strip()
    if len(value) > max_length:
        value = value[:max_length]
    return value


def validate_time_range(start: int, end: int) -> tuple:
    if start < 0 or end < 0:
        raise ValidationError("Timestamps cannot be negative")
    if start > end:
        raise ValidationError("Start time must be before end time")
    return start, end


def validate_page_params(page: int, offset: int) -> tuple:
    if page < 1:
        raise ValidationError(f"Page must be >= 1: {page}")
    if offset < 1 or offset > 10000:
        raise ValidationError(f"Offset must be 1-10000: {offset}")
    return page, offset
