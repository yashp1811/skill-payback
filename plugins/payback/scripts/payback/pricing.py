"""List prices in US dollars per million tokens.

Source: https://platform.claude.com/docs/en/about-claude/pricing (checked 2026-12-29)
"""
from __future__ import annotations

import re
from dataclasses import dataclass

CHECKED = "2026-12-29"


@dataclass(frozen=True)
class Price:
    input: float
    write_5m: float
    write_1h: float
    read: float
    output: float


def _price(base, output, read_multiplier=0.1):
    return Price(base, base * 1.25, base * 2, base * read_multiplier, output)


PRICES = {
    "fable-5-2": _price(8, 40, 0.025),
    "mythos-5-2": _price(8, 40, 0.025),
    "fable-5-1": _price(10, 50, 0.025),
    "mythos-5-1": _price(10, 50, 0.025),
    "fable-5": _price(10, 50),
    "mythos-5": _price(10, 50),
    "opus-5-6": _price(4, 20, 0.05),
    "opus-5-5": _price(4, 20, 0.05),
    "opus-5": _price(5, 25),
    "opus-4-8": _price(5, 25),
    "opus-4-7": _price(5, 25),
    "opus-4-6": _price(5, 25),
    "opus-4-5": _price(5, 25),
    "opus-4-1": _price(15, 75),
    "opus-4": _price(15, 75),
    "sonnet-5-6": _price(2, 10, 0.05),
    "sonnet-5-5": _price(2, 10, 0.05),
    "sonnet-5": _price(2, 10),
    "sonnet-4-6": _price(3, 15),
    "sonnet-4-5": _price(3, 15),
    "sonnet-4": _price(3, 15),
    "haiku-5-5": _price(0.10, 0.50),
    "haiku-4-5": _price(1, 5),
}
HAIKU_5_5_LONG = _price(0.50, 2.50)  # prompts over 100,000 tokens
FAST_MODE_MODELS = {"fable-5-2", "mythos-5-2", "opus-5-6", "opus-5-5", "opus-5"}  # twice the price
WEB_SEARCH = 0.01  # per search

# Matches claude-opus-4-5, claude-opus-4-5-20251101 and cloud names that contain them.
_MODEL = re.compile(r"claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?!\d)")


def model_key(model):
    """Return the price table key for a model ID, or None if it is not listed."""
    match = _MODEL.search(model or "")
    if not match:
        return None
    key = "-".join(part for part in match.groups() if part)
    return key if key in PRICES else None


def price_for(model, prompt_tokens, fast=False):
    key = model_key(model)
    if key is None:
        return None
    price = HAIKU_5_5_LONG if key == "haiku-5-5" and prompt_tokens > 100_000 else PRICES[key]
    if fast and key in FAST_MODE_MODELS:
        price = Price(*(2 * getattr(price, name) for name in Price.__dataclass_fields__))
    return price
