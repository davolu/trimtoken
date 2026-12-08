"""Model cache: checksum required, token kept out of errors."""

import hashlib
from pathlib import Path

import pytest

from trimtoken.errors import ChecksumError, ConfigError
from trimtoken.languages.python.backend import DEFAULT_SHA256, PythonBackend
from trimtoken.models import ensure_model, resolve_model_spec
from trimtoken.redact import redact


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_cached_file_with_the_right_checksum_is_not_downloaded(tmp_path):
    payload = b"gguf-bytes"
    spec = PythonBackend().local_model()
    spec.sha256 = _sha(payload)
    dest_parent = tmp_path / "models" / spec.repo.replace("/", "--")
    dest_parent.mkdir(parents=True)
    target = dest_parent / spec.filename
    target.write_bytes(payload)

    def explode(**_kwargs):
        raise AssertionError("download")

    path = ensure_model(spec, root=tmp_path, token="hf_shouldnotprint", downloader=explode)
    assert path == target


def test_bad_download_is_deleted_and_the_token_is_absent(tmp_path):
    spec = PythonBackend().local_model()
    spec.sha256 = _sha(b"expected")
    token = "hf_supersecrettoken"

    def download(repo, filename, token, local_dir):
        path = Path(local_dir) / filename
        path.write_bytes(b"not-the-model")
        raise RuntimeError(f"failed with {token}")

    with pytest.raises(ConfigError) as caught:
        ensure_model(spec, root=tmp_path, token=token, downloader=download)
    assert token not in str(caught.value)
    assert "[redacted]" in str(caught.value)
    leftover = list(tmp_path.rglob("*.gguf"))
    assert leftover == []


def test_checksum_mismatch_after_a_quiet_download(tmp_path):
    spec = PythonBackend().local_model()
    spec.sha256 = _sha(b"expected")

    def download(repo, filename, token, local_dir):
        path = Path(local_dir) / filename
        path.write_bytes(b"wrong")
        return str(path)

    with pytest.raises(ChecksumError, match="Checksum mismatch"):
        ensure_model(spec, root=tmp_path, token=None, downloader=download)
    assert list(tmp_path.rglob("*.gguf")) == []


def test_custom_repo_requires_a_checksum():
    with pytest.raises(ConfigError, match="model-sha256"):
        resolve_model_spec(PythonBackend(), repo="example/other-model")


def test_default_checksum_is_kept():
    spec = resolve_model_spec(PythonBackend())
    assert spec.repo == "davolu/pycodegen-fn-0.5b-v3"
    assert spec.filename == "pycodegen-fn-0.5b-v3-q4_k_m.gguf"
    assert spec.sha256 == DEFAULT_SHA256


def test_redact_covers_env_and_key_shapes(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-from-the-environment")
    monkeypatch.setenv("HF_TOKEN", "hf_fromtheenvironment")
    text = redact("see sk-ant-from-the-environment and hf_fromtheenvironment and sk-ant-abcdefghijklmnopqrstuvwxyz")
    assert "sk-ant-from-the-environment" not in text
    assert "hf_fromtheenvironment" not in text
    assert "sk-ant-abcdefghijklmnopqrstuvwxyz" not in text
    assert text.count("[redacted]") >= 2
