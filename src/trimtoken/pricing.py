"""Configurable Claude price table. Amounts are USD per million tokens."""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

from trimtoken.errors import BudgetExceeded, ConfigError


@dataclass(frozen=True)
class Rates:
    input: float
    output: float


class PriceTable:
    """Resolves model aliases and prices one call.

    ``source`` is a human label for the savings meter (``built-in`` or a path).
    """

    def __init__(self, models: dict[str, Rates], aliases: dict[str, str], source: str, note: str = ""):
        self.models = models
        self.aliases = aliases
        self.source = source
        self.note = note

    def resolve(self, name: str) -> str:
        key = name.strip()
        if key in self.aliases:
            key = self.aliases[key]
        if key not in self.models:
            known = ", ".join(sorted(set(self.aliases) | set(self.models)))
            raise ConfigError(f"No price for model {name!r}. Known names: {known}. Add it to the price table.")
        return key

    def rates(self, model: str) -> Rates:
        resolved = self.resolve(model)
        return self.models[resolved]

    def cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        rates = self.rates(model)
        return (input_tokens * rates.input + output_tokens * rates.output) / 1_000_000

    def worst_case(self, model: str, system: str, messages: list[dict], max_tokens: int) -> float:
        """Upper bound used by the spend cap.

        Input size is the character length divided by 3, which is larger than
        the usual characters-per-4 token estimate, plus the full output budget.
        """
        chars = len(system) + sum(len(str(message.get("content", ""))) for message in messages)
        estimated_input = chars // 3
        return self.cost(model, estimated_input, max_tokens)


def load_prices(path: str | Path | None = None) -> PriceTable:
    """Load a price table from ``path`` or the built-in JSON."""
    if path:
        source_path = Path(path)
        raw = source_path.read_text(encoding="utf-8")
        source = str(source_path)
    else:
        raw = files("trimtoken").joinpath("data/prices.json").read_text(encoding="utf-8")
        source = "built-in"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Price table is not valid JSON: {exc}") from None
    return table_from_data(data, source)


def table_from_data(data: dict, source: str) -> PriceTable:
    models_raw = data.get("models")
    if not isinstance(models_raw, dict) or not models_raw:
        raise ConfigError("Price table needs a non-empty 'models' object.")
    models: dict[str, Rates] = {}
    for name, rates in models_raw.items():
        if not isinstance(rates, dict) or "input" not in rates or "output" not in rates:
            raise ConfigError(f"Price entry {name!r} needs numeric 'input' and 'output' rates.")
        try:
            models[str(name)] = Rates(float(rates["input"]), float(rates["output"]))
        except (TypeError, ValueError):
            raise ConfigError(f"Price entry {name!r} needs numeric 'input' and 'output' rates.") from None
    aliases = {str(k): str(v) for k, v in (data.get("aliases") or {}).items()}
    for alias, target in aliases.items():
        if target not in models:
            raise ConfigError(f"Alias {alias!r} points at {target!r}, which is not in models.")
    return PriceTable(models, aliases, source, note=str(data.get("note") or ""))


class SpendLedger:
    """In-memory spend for one build or one benchmark run."""

    def __init__(self, cap: float | None):
        self.cap = cap
        self.spent = 0.0
        self.calls = 0

    def reserve(self, worst: float) -> None:
        if self.cap is None:
            return
        if self.spent + worst > self.cap:
            raise BudgetExceeded(
                f"spent ${self.spent:.4f} plus worst case ${worst:.4f} would pass the cap ${self.cap:.4f}"
            )

    def add(self, amount: float) -> None:
        self.spent += amount
        self.calls += 1
