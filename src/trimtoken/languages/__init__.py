"""Language backends. Importing this package does not load a model."""

from trimtoken.languages.base import available_languages, get_language

__all__ = ["available_languages", "get_language"]
