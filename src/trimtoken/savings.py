"""Savings meter: measured Claude spend, and a labelled Claude-alone estimate."""

from __future__ import annotations

from dataclasses import dataclass

from trimtoken.pricing import PriceTable


@dataclass(frozen=True)
class AloneEstimate:
    """A computed guess of what Claude would have spent writing the same files."""

    cost_usd: float
    input_tokens: int
    output_tokens: int
    method: str
    input_rate: float
    output_rate: float


def chars_to_tokens(text: str) -> int:
    """Round character length up to a token count at 4 characters per token."""
    if not text:
        return 0
    return (len(text) + 3) // 4


def estimate_claude_alone(
    *,
    brief: str,
    files: dict[str, str] | None,
    system: str,
    prices: PriceTable,
    model: str,
    input_note: str = "the brief",
) -> AloneEstimate:
    """Price one Claude-alone call that emits the source this build produced.

    Fix rounds are outside the estimate. Token counts are character length
    divided by 4, not the API tokenizer. The returned ``method`` says so.
    """
    source = ""
    if files:
        parts = [f"### FILE: {name}\n{files[name]}" for name in sorted(files)]
        source = "\n".join(parts)
    input_tokens = chars_to_tokens(system + "\n" + brief)
    output_tokens = chars_to_tokens(source)
    rates = prices.rates(model)
    cost = prices.cost(model, input_tokens, output_tokens)
    method = (
        "Estimate, not a measurement. "
        "One Claude call is priced as if it wrote the same source this build produced, with no fix rounds. "
        f"Input tokens are the character length of the Claude-alone system prompt plus {input_note}, "
        f"divided by 4 and rounded up ({input_tokens} tokens). "
        "Output tokens are the character length of that source, "
        f"divided by 4 and rounded up ({output_tokens} tokens). "
        "This character count is not the API tokenizer. "
        f"Rates for {model} are ${rates.input:.2f} per million input tokens "
        f"and ${rates.output:.2f} per million output tokens, from the price table ({prices.source})."
    )
    if not files:
        method += " No source was produced, so the output side of the estimate is zero."
    return AloneEstimate(cost, input_tokens, output_tokens, method, rates.input, rates.output)


def format_usd(amount: float) -> str:
    if abs(amount) >= 0.0001 or amount == 0:
        return f"${amount:.4f}"
    return f"${amount:.6f}"


def render_meter(
    *,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cost_usd: float,
    calls: list[tuple[str, int, int, float]],
    estimate: AloneEstimate,
    licence_message: str,
    local_units: int,
    local_characters: int,
    price_source: str,
) -> str:
    """Plain-text meter printed after every build."""
    lines = [
        "Claude spend (measured)",
        f"  model: {model}",
        f"  input tokens: {input_tokens}",
        f"  output tokens: {output_tokens}",
        f"  calls: {len(calls)}",
        f"  cost: {format_usd(cost_usd)}",
        f"  price table: {price_source}",
    ]
    if calls:
        lines.append("  call breakdown:")
        for label, tin, tout, cost in calls:
            lines.append(f"    {label}: in {tin} out {tout}  {format_usd(cost)}")
    lines.append("")
    lines.append("Claude-alone cost (estimate, not a measurement)")
    lines.append(f"  cost: {format_usd(estimate.cost_usd)}")
    lines.append(f"  estimated input tokens: {estimate.input_tokens}")
    lines.append(f"  estimated output tokens: {estimate.output_tokens}")
    lines.append(
        f"  rates: ${estimate.input_rate:.2f} / ${estimate.output_rate:.2f} per million input / output tokens"
    )
    delta = estimate.cost_usd - cost_usd
    if estimate.cost_usd > 0:
        percent = delta / estimate.cost_usd * 100
        lines.append(
            f"  compared with this estimate: {format_usd(delta)} ({percent:+.1f}% of the estimate)"
        )
    lines.append(f"  how computed: {estimate.method}")
    lines.append("")
    if local_units:
        lines.append(
            f"Local model: {local_units} unit(s), {local_characters} characters of Python, run on CPU. "
            "This is not billed as Claude tokens."
        )
    else:
        lines.append("Local model: no logic lines on this build, so the small model was not called.")
    lines.append(f"Licence: {licence_message}")
    return "\n".join(lines)
