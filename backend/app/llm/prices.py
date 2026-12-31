"""What a model call costs.

Source: https://developers.openai.com/api/docs/pricing, read on 31 December 2026. Standard
tier, for requests up to 272,000 input tokens. Check the page before changing a model.
"""

from dataclasses import dataclass
from decimal import Decimal

MILLION = Decimal(1_000_000)
TIER_FACTOR = {"flex": Decimal("0.5")}  # every other tier that we ask for costs the full price


class UnknownModel(Exception):
    """Without a price there is no budget, so the model cannot be used."""


@dataclass(frozen=True)
class Price:
    """US dollars per million tokens."""

    input: Decimal
    cached: Decimal
    cache_write: Decimal
    output: Decimal


PRICES = {
    "gpt-6-luna": Price(Decimal("0.10"), Decimal("0.01"), Decimal("0.125"), Decimal("0.50")),
    "gpt-6.2-sol": Price(Decimal("2.00"), Decimal("0.10"), Decimal("2.50"), Decimal("10.00")),
}
# For the text that goes in. The vector that comes out costs nothing.
EMBEDDING_PRICES = {
    "text-embedding-3-small": Decimal("0.02"),
    "text-embedding-3-large": Decimal("0.13"),
}


@dataclass(frozen=True)
class Usage:
    input: int = 0  # all input tokens, cached and written ones included
    cached: int = 0
    cache_write: int = 0
    output: int = 0  # reasoning included
    reasoning: int = 0


def price_of(model: str) -> Price:
    return _known(PRICES, model)


def embedding_price_of(model: str) -> Decimal:
    return _known(EMBEDDING_PRICES, model)


def _known[T](prices: dict[str, T], model: str) -> T:
    if model not in prices:
        raise UnknownModel(f"{model} has no price in llm/prices.py. Known: {', '.join(prices)}")
    return prices[model]


def cost(price: Price, usage: Usage, tier: str = "default") -> Decimal:
    plain = usage.input - usage.cached - usage.cache_write
    total = (
        plain * price.input
        + usage.cached * price.cached
        + usage.cache_write * price.cache_write
        + usage.output * price.output
    )
    return total * TIER_FACTOR.get(tier, Decimal(1)) / MILLION
