"""Claude architect client. The API key stays in the environment and is never logged."""

from __future__ import annotations

import os
from dataclasses import dataclass

from trimtoken.errors import ArchitectError, ConfigError
from trimtoken.pricing import PriceTable, SpendLedger
from trimtoken.redact import redact


@dataclass(frozen=True)
class CallRecord:
    label: str
    input_tokens: int
    output_tokens: int
    cost_usd: float


@dataclass(frozen=True)
class Spend:
    input_tokens: int
    output_tokens: int
    cost_usd: float
    calls: int


def spend_of(calls: list[CallRecord]) -> Spend:
    return Spend(
        input_tokens=sum(call.input_tokens for call in calls),
        output_tokens=sum(call.output_tokens for call in calls),
        cost_usd=sum(call.cost_usd for call in calls),
        calls=len(calls),
    )


def require_api_key() -> None:
    if not os.environ.get("ANTHROPIC_API_KEY", "").strip():
        raise ConfigError("Set ANTHROPIC_API_KEY in the environment. TrimToken does not print that value.")


class ClaudeArchitect:
    """One Claude model. Every successful call is priced from the API usage fields.

    Cache-creation and cache-read tokens are counted as input tokens and priced
    at the configured input rate. The price table is base rates.
    """

    def __init__(self, model: str, prices: PriceTable, ledger: SpendLedger, client=None):
        self.model = model
        self.prices = prices
        self.ledger = ledger
        self.calls: list[CallRecord] = []
        self._client = client

    def totals(self) -> Spend:
        return spend_of(self.calls)

    def complete(self, *, label: str, system: str, messages: list[dict], max_tokens: int) -> tuple[str, CallRecord]:
        worst = self.prices.worst_case(self.model, system, messages, max_tokens)
        self.ledger.reserve(worst)
        try:
            message = self._api().messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=messages,
            )
        except Exception as exc:
            raise ArchitectError(redact(f"{type(exc).__name__}: {exc}")) from None
        text = _text(message)
        usage = message.usage
        input_tokens = (
            usage.input_tokens
            + (getattr(usage, "cache_creation_input_tokens", 0) or 0)
            + (getattr(usage, "cache_read_input_tokens", 0) or 0)
        )
        output_tokens = usage.output_tokens
        cost = round(self.prices.cost(self.model, input_tokens, output_tokens), 10)
        self.ledger.add(cost)
        record = CallRecord(label, input_tokens, output_tokens, cost)
        self.calls.append(record)
        return text, record

    def _api(self):
        if self._client is None:
            import anthropic

            self._client = anthropic.Anthropic(max_retries=4, timeout=600)
        return self._client


def _text(message) -> str:
    parts = []
    for block in message.content:
        if getattr(block, "type", None) == "text":
            parts.append(block.text)
    return "".join(parts)
