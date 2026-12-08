"""Claude client accounting: real usage fields, a cap that blocks the call, redacted errors."""

import pytest

from trimtoken.architect import ClaudeArchitect
from trimtoken.errors import ArchitectError, BudgetExceeded
from trimtoken.pricing import SpendLedger, load_prices


class _Usage:
    def __init__(self, input_tokens, output_tokens, cache_read=0):
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.cache_creation_input_tokens = 0
        self.cache_read_input_tokens = cache_read


class _Block:
    type = "text"

    def __init__(self, text):
        self.text = text


class _Message:
    def __init__(self, text, usage):
        self.content = [_Block(text)]
        self.usage = usage


class _Client:
    def __init__(self, text="spec", usage=None, error=None):
        self.called = False
        self.messages = self
        self.text = text
        self.usage = usage or _Usage(10, 5)
        self.error = error

    def create(self, **kwargs):
        self.called = True
        self.kwargs = kwargs
        if self.error:
            raise RuntimeError(self.error)
        return _Message(self.text, self.usage)


def test_cache_tokens_are_priced_as_input():
    prices = load_prices()
    ledger = SpendLedger(None)
    client = _Client(usage=_Usage(100, 50, cache_read=25))
    architect = ClaudeArchitect("claude-haiku-5-5", prices, ledger, client=client)
    text, record = architect.complete(
        label="spec",
        system="system",
        messages=[{"role": "user", "content": "brief"}],
        max_tokens=100,
    )
    assert text == "spec"
    assert record.input_tokens == 125
    assert record.output_tokens == 50
    assert record.cost_usd == prices.cost("haiku", 125, 50)
    assert ledger.spent == record.cost_usd
    assert client.kwargs["model"] == "claude-haiku-5-5"


def test_cap_refuses_the_call_before_the_client_is_used():
    prices = load_prices()
    ledger = SpendLedger(0.0001)
    client = _Client()
    architect = ClaudeArchitect("claude-fable-5-2", prices, ledger, client=client)
    with pytest.raises(BudgetExceeded):
        architect.complete(
            label="spec",
            system="system",
            messages=[{"role": "user", "content": "brief"}],
            max_tokens=8000,
        )
    assert client.called is False
    assert ledger.calls == 0


def test_api_errors_are_redacted(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-from-the-environment")
    prices = load_prices()
    client = _Client(error="bad key sk-ant-from-the-environment")
    architect = ClaudeArchitect("claude-haiku-5-5", prices, SpendLedger(None), client=client)
    with pytest.raises(ArchitectError) as caught:
        architect.complete(label="spec", system="s", messages=[{"role": "user", "content": "b"}], max_tokens=20)
    assert "sk-ant-from-the-environment" not in str(caught.value)
    assert "[redacted]" in str(caught.value)
