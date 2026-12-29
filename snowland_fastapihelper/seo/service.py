# -*- coding: utf-8 -*-
"""Unified entry point for search engine indexing operations."""
from typing import Any, Dict, List, Mapping, Optional, Sequence

from snowland_fastapihelper.seo.base import (
    SeoAction,
    SeoBatchResult,
    SeoConfigError,
    SeoProvider,
    SeoResult,
    UnsupportedOperation,
)
from snowland_fastapihelper.seo.registry import registry


class SeoService:
    """Dispatch URL submissions and sitemap pings to one or more providers.

    Providers can be injected directly (typical, since each engine needs its own
    credentials), resolved from ``SeoRegistry`` by name, or picked up from all
    registered engines when neither is given.
    """

    def __init__(
        self,
        providers: Optional[Mapping[str, SeoProvider]] = None,
        *,
        provider_names: Optional[Sequence[str]] = None,
    ) -> None:
        """
        Args:
            providers: explicit ``name -> SeoProvider`` mapping.
            provider_names: names to resolve from the global registry; ignored
                when ``providers`` is given. When both are None, all registered
                providers are used.
        """
        if providers is not None:
            self._providers: Dict[str, SeoProvider] = {
                name.strip().lower(): provider
                for name, provider in providers.items()
            }
        elif provider_names is not None:
            self._providers = {
                name.strip().lower(): registry.get(name)
                for name in provider_names
            }
        else:
            self._providers = {
                name: registry.get(name) for name in registry.names()
            }
        if not self._providers:
            raise SeoConfigError(
                "no SEO providers configured or registered; pass providers= "
                "or call register_seo() first"
            )

    @property
    def providers(self) -> Dict[str, SeoProvider]:
        """Mapping of provider names to their instances."""
        return dict(self._providers)

    def provider_names(self) -> List[str]:
        """Sorted names of the providers managed by this service."""
        return sorted(self._providers)

    def _select(
        self, names: Optional[Sequence[str]]
    ) -> Dict[str, SeoProvider]:
        if names is None:
            return dict(self._providers)
        selected: Dict[str, SeoProvider] = {}
        for raw in names:
            key = raw.strip().lower()
            if key not in self._providers:
                raise SeoConfigError(
                    f"unknown SEO provider: {raw!r}; "
                    f"available: {sorted(self._providers)}"
                )
            selected[key] = self._providers[key]
        return selected

    async def submit(
        self,
        urls: Sequence[str],
        *,
        providers: Optional[Sequence[str]] = None,
        action: SeoAction = SeoAction.URL_UPDATED,
    ) -> SeoBatchResult:
        """Submit ``urls`` to the selected providers (all by default)."""
        return await self._dispatch(
            "submit_urls",
            urls,
            action=action,
            providers=providers,
        )

    async def submit_to(
        self,
        name: str,
        urls: Sequence[str],
        *,
        action: SeoAction = SeoAction.URL_UPDATED,
    ) -> SeoResult:
        """Submit ``urls`` to a single provider and return its result."""
        key = name.strip().lower()
        provider = self._select([name])[key]
        return await self._call(key, provider, "submit_urls", urls, action=action)

    async def ping_sitemap(
        self,
        sitemap_url: str,
        *,
        providers: Optional[Sequence[str]] = None,
    ) -> SeoBatchResult:
        """Notify the selected providers about ``sitemap_url``."""
        return await self._dispatch(
            "ping_sitemap",
            sitemap_url,
            providers=providers,
        )

    async def _dispatch(
        self,
        operation: str,
        *args: Any,
        providers: Optional[Sequence[str]] = None,
        **kwargs: Any,
    ) -> SeoBatchResult:
        results: List[SeoResult] = []
        for name, provider in self._select(providers).items():
            results.append(
                await self._call(name, provider, operation, *args, **kwargs)
            )
        return SeoBatchResult(results=results)

    async def _call(
        self,
        name: str,
        provider: SeoProvider,
        operation: str,
        *args: Any,
        **kwargs: Any,
    ) -> SeoResult:
        try:
            result = await getattr(provider, operation)(*args, **kwargs)
        except UnsupportedOperation as exc:
            return SeoResult(
                provider=name,
                success=False,
                message=str(exc),
            )
        except Exception as exc:
            return SeoResult(
                provider=name,
                success=False,
                message=f"SEO operation failed: {exc}",
            )
        # Normalise the provider label to the name it is registered under so
        # ``by_provider`` works even when a custom provider sets a different
        # ``name`` attribute.
        result.provider = name
        return result
