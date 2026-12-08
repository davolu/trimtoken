"""The Pro licence hook is a stub: no network and no effect on the build."""

from pathlib import Path

import trimtoken.license as license_module
from trimtoken.license import LicenseHook


def test_stub_returns_community_and_ignores_the_key():
    status = LicenseHook().evaluate("pro-key-not-checked")
    assert status.tier == "community"
    assert status.pro is False
    assert "not enabled" in status.message


def test_module_does_not_reference_a_network_stack():
    source = Path(license_module.__file__).read_text(encoding="utf-8")
    for banned in ("urllib", "requests", "http.client", "socket", "httpx"):
        assert banned not in source
