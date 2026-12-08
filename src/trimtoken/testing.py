"""Run a language's test command in a temp directory with no credentials in the environment."""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def trim_output(output: str, limit: int = 4000) -> str:
    """Shorten pytest output before it is sent back to the architect model."""
    output = re.sub(r"\n=+ short test summary info =+\n.*", "", output, flags=re.S)
    if len(output) <= limit:
        return output
    return output[:limit] + "\n...[truncated]"


def execute_tests(command: list[str], files: dict[str, str], tests: dict[str, str], timeout: int) -> tuple[str, bool]:
    """Write ``files`` and ``tests`` and run ``command``.

    The child environment keeps ``PATH`` only, plus a private ``HOME``.
    API keys and tokens are not forwarded. Returns ``(combined output, timed_out)``.
    """
    work = tempfile.mkdtemp(prefix="trimtoken_")
    try:
        for name, source in {**files, **tests}.items():
            path = Path(work) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding="utf-8")
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": work,
            "PYTHONDONTWRITEBYTECODE": "1",
            "LANG": os.environ.get("LANG", "C.UTF-8"),
        }
        # HOME is the temp dir so a key file in the real home is not visible.
        # Point PYTHONPATH at the interpreter's pytest install so `-m pytest` still runs.
        pytest_path = _pytest_site_packages()
        if pytest_path:
            env["PYTHONPATH"] = pytest_path
        try:
            completed = subprocess.run(
                command,
                cwd=work,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout or ""
            stderr = exc.stderr or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode(errors="replace")
            if isinstance(stderr, bytes):
                stderr = stderr.decode(errors="replace")
            return stdout + stderr + f"\nTIMEOUT after {timeout}s", True
        return completed.stdout + completed.stderr, False
    finally:
        shutil.rmtree(work, ignore_errors=True)


def python_executable() -> str:
    return sys.executable


def _pytest_site_packages() -> str:
    spec = importlib.util.find_spec("pytest")
    if spec is None or not spec.origin:
        return ""
    # pytest/__init__.py -> site-packages
    return str(Path(spec.origin).resolve().parents[1])
