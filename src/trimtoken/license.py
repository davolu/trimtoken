"""Licence hook for a future Pro tier.

This release is a no-op stub. ``evaluate`` does not contact the network,
does not charge anyone, and does not block the community build.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LicenseStatus:
    tier: str
    pro: bool
    message: str


class LicenseHook:
    """Interface a future Pro check can replace.

    ``key`` is accepted so callers have a stable place to pass a licence key.
    The stub ignores it.
    """

    def evaluate(self, key: str | None = None) -> LicenseStatus:
        return LicenseStatus(
            tier="community",
            pro=False,
            message="Community build. Pro licence checks are not enabled.",
        )
