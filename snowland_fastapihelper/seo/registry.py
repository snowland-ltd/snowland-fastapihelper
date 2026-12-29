# -*- coding: utf-8 -*-
"""Registry of SEO providers keyed by search engine name.

Follows the same pattern as ``captcha.backends``: business code depends on the
``SeoProvider`` abstraction, while concrete providers are looked up by name via
``get_seo`` or injected explicitly into ``SeoService``.
"""
from typing import Callable, Dict, List

from snowland_fastapihelper.seo.base import SeoProvider

SeoProviderFactory = Callable[[], SeoProvider]


class SeoRegistry:
    """Name -> provider factory mapping, holding one shared instance per name."""

    def __init__(self) -> None:
        self._factories: Dict[str, SeoProviderFactory] = {}
        self._instances: Dict[str, SeoProvider] = {}

    def register(self, name: str, factory: SeoProviderFactory) -> None:
        """Register a provider factory; any cached instance is discarded."""
        key = name.strip().lower()
        if not key:
            raise ValueError("provider name must not be empty")
        self._factories[key] = factory
        self._instances.pop(key, None)

    def get(self, name: str) -> SeoProvider:
        """Return the shared provider instance registered under ``name``."""
        key = name.strip().lower()
        if key not in self._factories:
            raise KeyError(
                f"unregistered SEO provider: {name!r}; "
                f"registered: {sorted(self._factories)}"
            )
        if key not in self._instances:
            self._instances[key] = self._factories[key]()
        return self._instances[key]

    def names(self) -> List[str]:
        """Return sorted names of all registered providers."""
        return sorted(self._factories)


# The single global registry instance.
registry = SeoRegistry()


def register_seo(name: str, factory: SeoProviderFactory) -> None:
    """Register an SEO provider factory under ``name``."""
    registry.register(name, factory)


def get_seo(name: str) -> SeoProvider:
    """Return the shared SEO provider registered under ``name``."""
    return registry.get(name)
