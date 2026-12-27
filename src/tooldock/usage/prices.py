"""What AI models charge to read text, for the estimate of money saved."""

import json
import math

from tooldock.errors import INVALID_INPUT, ToolDockError
from tooldock.storage.database import Database

PRICE_SETTING = "ai_price"
# US dollars for 1 million input tokens, from the official price pages on 2026-12-27.
# platform.claude.com, developers.openai.com and ai.google.dev
MODELS = {
    "Claude Sonnet 5.6": 2.0,
    "Claude Opus 5.6": 4.0,
    "Claude Fable 5.2": 8.0,
    "Claude Haiku 5.5": 0.1,
    "GPT-6.3 Astra": 8.0,
    "Gemini 3.1 Pro": 2.0,
}
FIRST_MODEL = next(iter(MODELS))
OWN_PRICE = "My own price"


def price(database: Database) -> dict:
    """Return the chosen model and its price."""
    try:
        model, dollars = json.loads(database.setting(PRICE_SETTING) or "")
    except ValueError:
        model, dollars = FIRST_MODEL, 0.0
    # Known models follow the list above, so an update of ToolDock also updates their price.
    if model != OWN_PRICE:
        model = model if model in MODELS else FIRST_MODEL
        dollars = MODELS[model]
    return {"model": model, "dollars": dollars}


def save_price(database: Database, model: str, dollars: float = 0) -> None:
    if model not in MODELS and model != OWN_PRICE:
        raise ToolDockError(INVALID_INPUT, "Unknown AI model.")
    if model == OWN_PRICE and not (math.isfinite(dollars) and 0 < dollars <= 1000):
        raise ToolDockError(INVALID_INPUT, "Enter a price between 0 and 1000 dollars.")
    database.save_setting(PRICE_SETTING, json.dumps([model, dollars]))
