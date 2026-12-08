"""The savings meter labels the Claude-alone figure as an estimate and shows the formula."""

from trimtoken.pricing import load_prices, table_from_data
from trimtoken.savings import chars_to_tokens, estimate_claude_alone, format_usd, render_meter


def test_estimate_uses_characters_over_four_and_the_price_table():
    prices = load_prices()
    system = "abcd"
    brief = "abcd"
    files = {"a.py": "abcd"}
    estimate = estimate_claude_alone(brief=brief, files=files, system=system, prices=prices, model="haiku")
    joined = "abcd\nabcd"
    source = "### FILE: a.py\nabcd"
    assert estimate.input_tokens == chars_to_tokens(joined) == (len(joined) + 3) // 4
    assert estimate.output_tokens == chars_to_tokens(source)
    assert estimate.cost_usd == prices.cost("claude-haiku-5-5", estimate.input_tokens, estimate.output_tokens)
    assert estimate.method.startswith("Estimate, not a measurement.")
    assert "divided by 4" in estimate.method
    assert "not the API tokenizer" in estimate.method
    assert "no fix rounds" in estimate.method
    assert "built-in" in estimate.method


def test_meter_separates_measured_spend_from_the_estimate():
    prices = load_prices()
    estimate = estimate_claude_alone(brief="brief", files={"a.py": "x = 1\n"}, system="system", prices=prices, model="sonnet")
    text = render_meter(
        model="claude-sonnet-5-5",
        input_tokens=1200,
        output_tokens=300,
        cost_usd=prices.cost("sonnet", 1200, 300),
        calls=[("spec", 1200, 300, prices.cost("sonnet", 1200, 300))],
        estimate=estimate,
        licence_message="Community build. Pro licence checks are not enabled.",
        local_units=2,
        local_characters=80,
        price_source=prices.source,
    )
    assert "Claude spend (measured)" in text
    assert "Claude-alone cost (estimate, not a measurement)" in text
    assert "how computed:" in text
    assert "Estimate, not a measurement." in text
    assert "input tokens: 1200" in text
    assert "Local model: 2 unit(s)" in text
    assert "not billed as Claude tokens" in text


def test_custom_price_table_changes_the_estimate():
    prices = table_from_data(
        {"models": {"claude-sonnet-5-5": {"input": 1, "output": 1}}, "aliases": {"sonnet": "claude-sonnet-5-5"}},
        source="custom.json",
    )
    estimate = estimate_claude_alone(brief="abcd", files={"a.py": "abcd"}, system="abcd", prices=prices, model="sonnet")
    builtin = load_prices()
    other = estimate_claude_alone(brief="abcd", files={"a.py": "abcd"}, system="abcd", prices=builtin, model="sonnet")
    assert estimate.cost_usd != other.cost_usd
    assert "custom.json" in estimate.method
    assert format_usd(estimate.cost_usd).startswith("$")


def test_no_source_keeps_output_tokens_at_zero():
    prices = load_prices()
    estimate = estimate_claude_alone(brief="brief", files=None, system="system", prices=prices, model="opus")
    assert estimate.output_tokens == 0
    assert "No source was produced" in estimate.method
