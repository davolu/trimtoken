"""Test doubles for the architect model and the local code model."""

from trimtoken.architect import CallRecord, spend_of
from trimtoken.errors import BudgetExceeded


class ScriptedArchitect:
    """Returns queued replies. Optionally reserves against a spend ledger."""

    def __init__(self, replies, *, prices=None, ledger=None, fail_on=None, cost=0.001):
        self.replies = list(replies)
        self.prices = prices
        self.ledger = ledger
        self.fail_on = fail_on
        self.cost = cost
        self.calls: list[CallRecord] = []
        self.seen: list[str] = []

    def totals(self):
        return spend_of(self.calls)

    def complete(self, *, label, system, messages, max_tokens):
        self.seen.append(label)
        if self.ledger is not None and self.prices is not None:
            worst = self.prices.worst_case(self.model if hasattr(self, "model") else "claude-haiku-5-5", system, messages, max_tokens)
            self.ledger.reserve(worst)
        if label == self.fail_on:
            raise BudgetExceeded(f"cap reached before {label}")
        if not self.replies:
            raise AssertionError(f"no scripted reply left for {label}")
        text = self.replies.pop(0)
        if self.ledger is not None:
            self.ledger.add(self.cost)
        record = CallRecord(label, 100, 40, self.cost)
        self.calls.append(record)
        return text, record


def factory(replies, cost=0.001):
    """architect_factory(model, prices, ledger) sharing one reply queue per call."""

    def make(model, prices, ledger):
        architect = ScriptedArchitect(replies, prices=prices, ledger=ledger, cost=cost)
        architect.model = model
        return architect

    return make
