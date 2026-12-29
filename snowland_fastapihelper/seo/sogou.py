# -*- coding: utf-8 -*-
"""Sogou SEO provider backed by the Sogou Webmaster submission API.

Sogou's endpoint URLs may evolve with its webmaster platform, so
``SogouConfig`` exposes ``api_base``, ``submit_path`` and ``ping_url`` for
overrides. The default protocol sends a JSON payload of URLs to the configured
submission endpoint and uses a GET ping for sitemap notification.
"""
from typing import Any, Dict, Optional, Sequence

from snowland_http import HttpClient, HttpResponse, RateLimitConfig

from snowland_fastapihelper.seo.base import (
    HttpSeoProvider,
    SeoAction,
    SeoResult,
    UnsupportedOperation,
)
from snowland_fastapihelper.seo.config import SogouConfig


class SogouSeoProvider(HttpSeoProvider):
    """Sogou indexing adapter for URL and sitemap submission."""

    name = "sogou"

    def __init__(
        self,
        config: SogouConfig,
        client: Optional[HttpClient] = None,
        *,
        backend: str = "auto",
        rate_limit: Optional[RateLimitConfig] = None,
    ) -> None:
        """
        Args:
            config: verified site, optional token and endpoint overrides.
            client: optional shared ``HttpClient``.
            backend: snowland-http backend name when creating a client.
            rate_limit: optional rate limiting configuration.
        """
        super().__init__(
            client, backend=backend, rate_limit=rate_limit
        )
        self._config = config

    @property
    def config(self) -> SogouConfig:
        """Configuration currently in use."""
        return self._config

    def _submit_endpoint(self) -> str:
        return (
            f"{self._config.api_base.rstrip('/')}"
            f"/{self._config.submit_path.lstrip('/')}"
        )

    @staticmethod
    def _parse_payload(resp: HttpResponse) -> Dict[str, Any]:
        try:
            payload = resp.json()
        except (ValueError, TypeError):
            return {}
        return payload if isinstance(payload, dict) else {}

    async def submit_urls(
        self,
        urls: Sequence[str],
        *,
        action: SeoAction = SeoAction.URL_UPDATED,
    ) -> SeoResult:
        """Submit ``urls`` to the configured Sogou endpoint."""
        if action is SeoAction.URL_DELETED:
            raise UnsupportedOperation(
                "Sogou submission API does not support URL_DELETED"
            )
        cleaned = self.normalize_urls(urls)
        payload: Dict[str, Any] = {
            "site": self._config.site,
            "urls": cleaned,
        }
        if self._config.token:
            payload["token"] = self._config.token
        try:
            resp = await self.safe_request(
                "POST",
                self._submit_endpoint(),
                json=payload,
            )
        except Exception as exc:
            return self.result(
                success=False, failed=len(cleaned), message=str(exc)
            )

        body = self._parse_payload(resp)
        if not resp.ok:
            return self.result(
                success=False,
                failed=len(cleaned),
                message=f"HTTP {resp.status_code}: {resp.text[:200]}",
                raw=body,
            )
        # Sogou may report a success count, or only signal success via status.
        submitted = int(body.get("success", len(cleaned)) or 0)
        failed = max(0, len(cleaned) - submitted)
        errors = body.get("error") or []
        messages = [str(item) for item in errors]
        return self.result(
            success=failed == 0 and not messages,
            submitted=submitted,
            failed=failed,
            message="; ".join(messages)
            if messages
            else f"submitted {submitted} URL(s) to Sogou",
            raw=body,
        )

    async def ping_sitemap(self, sitemap_url: str) -> SeoResult:
        """Ping the configured Sogou sitemap endpoint."""
        if not self._config.ping_url:
            raise UnsupportedOperation("Sogou sitemap ping is disabled")
        cleaned = self.normalize_urls([sitemap_url])
        try:
            resp = await self.safe_request(
                "GET",
                self._config.ping_url.strip(),
                params={"url": cleaned[0]},
            )
        except Exception as exc:
            return self.result(success=False, failed=1, message=str(exc))

        if not resp.ok:
            return self.result(
                success=False,
                failed=1,
                message=f"HTTP {resp.status_code}: {resp.text[:200]}",
            )
        return self.result(
            success=True,
            submitted=1,
            message=f"pinged sitemap {cleaned[0]} to Sogou",
            raw=resp.text,
        )
