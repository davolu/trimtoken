"""Download the local GGUF into the user cache and check its sha256."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from trimtoken.errors import ChecksumError, ConfigError
from trimtoken.languages.base import LanguageBackend, LocalModelSpec
from trimtoken.redact import redact


def cache_dir() -> Path:
    override = os.environ.get("TRIMTOKEN_CACHE")
    if override:
        return Path(override)
    xdg = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".cache"
    return base / "trimtoken"


def hf_token() -> str | None:
    """Optional token, only for a private or gated model repo. Never log the return value."""
    for name in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "HF_HUB_TOKEN"):
        value = os.environ.get(name)
        if value:
            return value
    return None


def resolve_model_spec(
    backend: LanguageBackend,
    *,
    repo: str | None = None,
    filename: str | None = None,
    sha256: str | None = None,
) -> LocalModelSpec:
    """Start from the language default. A custom repo or file needs its own checksum."""
    spec = backend.local_model()
    custom_source = bool(repo or filename)
    if repo:
        spec.repo = repo
    if filename:
        spec.filename = filename
    if sha256:
        spec.sha256 = sha256.strip().lower()
    elif custom_source:
        raise ConfigError(
            "Pass --model-sha256 when you change the model repo or filename. "
            "TrimToken checks the file before running it."
        )
    if not spec.sha256:
        raise ConfigError("A sha256 checksum is required for the local model.")
    return spec


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def model_path(spec: LocalModelSpec, root: Path | None = None) -> Path:
    directory = (root or cache_dir()) / "models" / spec.repo.replace("/", "--")
    return directory / spec.filename


def huggingface_download(repo: str, filename: str, token: str | None, local_dir: Path) -> str:
    from huggingface_hub import hf_hub_download

    return hf_hub_download(
        repo_id=repo,
        filename=filename,
        token=token,
        local_dir=str(local_dir),
    )


def ensure_model(
    spec: LocalModelSpec,
    *,
    root: Path | None = None,
    token: str | None = None,
    downloader=None,
    local_file: str | Path | None = None,
) -> Path:
    """Return a cached GGUF whose sha256 matches ``spec``.

    A checksum mismatch deletes the file and raises ``ChecksumError``.
    ``token`` is used for the download and is removed from any error text.
    """
    if token is None and local_file is None:
        token = hf_token()
    dest = Path(local_file) if local_file else model_path(spec, root)
    if local_file:
        if not dest.is_file():
            raise ConfigError(f"Local model file not found: {dest}")
        if sha256_file(dest) != spec.sha256:
            raise ChecksumError(
                f"Checksum mismatch for {dest.name}. Expected {spec.sha256}. "
                "The local file was left in place. Pass --model-sha256 for a different build."
            )
        return dest
    if dest.exists() and sha256_file(dest) == spec.sha256:
        return dest
    if dest.exists():
        dest.unlink()
    dest.parent.mkdir(parents=True, exist_ok=True)
    download = downloader or huggingface_download
    try:
        saved = Path(download(repo=spec.repo, filename=spec.filename, token=token, local_dir=dest.parent))
    except Exception as exc:
        dest.unlink(missing_ok=True)
        message = redact(str(exc), extra=(token or "",))
        raise ConfigError(
            "Could not download the local model. If the repo is private or gated, set HF_TOKEN. " + message
        ) from None
    if saved.resolve() != dest.resolve() and saved.exists():
        dest.write_bytes(saved.read_bytes())
    if not dest.exists() or sha256_file(dest) != spec.sha256:
        dest.unlink(missing_ok=True)
        raise ChecksumError(
            f"Checksum mismatch for {spec.repo}/{spec.filename}. Expected {spec.sha256}. "
            "The downloaded file was deleted. Pass --model-sha256 if you intentionally use another build."
        )
    return dest
