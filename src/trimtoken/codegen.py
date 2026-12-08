"""CPU inference through llama-cpp-python. The prompt format comes from the language backend."""

from __future__ import annotations

import threading
from pathlib import Path

from trimtoken.languages.base import LanguageBackend


class LlamaCodegen:
    """One loaded GGUF. ``write_unit`` returns the extracted Python for one spec.

    Sampling follows the language backend: temperature 0 and no retry for Python,
    which is how the measured benchmark ran. A shape-check failure is counted
    and the code is still returned.
    """

    def __init__(self, backend: LanguageBackend, model_path: str | Path, threads: int = 8):
        self.backend = backend
        self.model_path = str(model_path)
        self.threads = threads
        self.settings = backend.codegen_settings()
        self._llm = None
        self._lock = threading.Lock()
        self.units = 0
        self.characters = 0
        self.shape_failures = 0
        self.last_check: dict | None = None

    def _model(self):
        if self._llm is None:
            from llama_cpp import Llama

            self._llm = Llama(
                model_path=self.model_path,
                n_ctx=self.settings.context_tokens,
                n_threads=self.threads,
                last_n_tokens_size=64,
                verbose=False,
            )
        return self._llm

    def write_unit(self, unit_spec: dict) -> str:
        chat = self.backend.codegen_messages(unit_spec)
        temperature = self.settings.temperature
        raw = ""
        for attempt in range(self.settings.retries + 1):
            raw = self._complete(chat, temperature=temperature, seed=attempt)
            code = self.backend.extract_unit(raw, unit_spec)
            check = self.backend.check_unit(unit_spec, code)
            self.last_check = check
            if check.get("all_ok") or attempt == self.settings.retries:
                break
            temperature = 0.2
        self.units += 1
        self.characters += len(code)
        if not check.get("all_ok"):
            self.shape_failures += 1
        return code

    def _complete(self, messages: list[dict], temperature: float, seed: int) -> str:
        parts: list[str] = []
        with self._lock:
            stream = self._model().create_chat_completion(
                messages=messages,
                temperature=temperature,
                repeat_penalty=self.settings.repeat_penalty,
                max_tokens=self.settings.max_new_tokens,
                seed=seed,
                stream=True,
            )
            for chunk in stream:
                delta = chunk["choices"][0].get("delta") or {}
                piece = delta.get("content")
                if piece:
                    parts.append(piece)
        return "".join(parts)
