"""Strip API keys and tokens from text before it is printed or stored."""

from __future__ import annotations

import os
import re

SECRET_ENV_VARS = (
    "ANTHROPIC_API_KEY",
    "HF_TOKEN",
    "HUGGING_FACE_HUB_TOKEN",
    "HF_HUB_TOKEN",
    "TRIMTOKEN_LICENSE_KEY",
)

_PATTERNS = (
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"hf_[A-Za-z0-9]{8,}"),
)


def redact(text: str, extra: tuple[str, ...] | list[str] = ()) -> str:
    """Replace known secrets with ``[redacted]``.

    Secrets are the current process environment values for the credential
    variables, any extra strings the caller is holding, and common key shapes.
    """
    if not text:
        return text
    secrets = [item for item in extra if item]
    for name in SECRET_ENV_VARS:
        value = os.environ.get(name)
        if value:
            secrets.append(value)
    redacted = text
    for secret in secrets:
        if len(secret) >= 4:
            redacted = redacted.replace(secret, "[redacted]")
    for pattern in _PATTERNS:
        redacted = pattern.sub("[redacted]", redacted)
    return redacted
