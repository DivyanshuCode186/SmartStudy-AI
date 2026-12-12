"""Reads model prices from pricing.json. No price is hardcoded in the program."""
import json

import config


def load():
    try:
        return json.loads(config.PRICING_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"currency": "USD", "models": {}}


def prices_for(model):
    """Return (input_price, output_price) per million tokens, or None if not both known."""
    entry = load().get("models", {}).get(model) or {}
    price_in, price_out = entry.get("input_per_million_tokens"), entry.get("output_per_million_tokens")
    if isinstance(price_in, (int, float)) and isinstance(price_out, (int, float)) \
            and not isinstance(price_in, bool) and not isinstance(price_out, bool):
        return price_in, price_out
    return None


def cost_for(model, input_tokens, output_tokens):
    """ESTIMATED cost, or None when the model's prices are not set."""
    prices = prices_for(model)
    if prices is None:
        return None
    return (input_tokens * prices[0] + output_tokens * prices[1]) / 1_000_000


def currency():
    return load().get("currency", "USD")


def unpriced_models():
    return [m for m in {config.GENERATION_MODEL, config.VERIFICATION_MODEL} if prices_for(m) is None]


def money(value):
    return "unknown (no prices set)" if value is None else f"≈ {value:,.4f} {currency()} (estimate)"
