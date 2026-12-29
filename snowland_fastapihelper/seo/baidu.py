# -*- coding: utf-8 -*-
"""Baidu SEO provider backed by the link submission API (普通收录).

Reference: http://data.zz.baidu.com/urls?site=<site>&token=<token>
The request body is a newline-separated list of URLs (``text/plain``), and the
response is JSON with ``success``, ``remain`` and optional ``error`` fields.
"""
from typing import Any, Dict, Optional, Sequence

from snowland_http import HttpClient, HttpResponse, RateLimitConfig

from snowland_fastapihelper.seo.base import (
    HttpSeoProvider,
    SeoAction,
    SeoResult,
    UnsupportedOperation,
)
from snowland_fastapihelper.seo.config import BaiduConfig


class BaiduSeoProvider(HttpSeoProvider):
    """Baidu indexing adapter for URL and sitemap submission."""

    name = "baidu"

    def __init__(
        self,
        config: BaiduConfig,
        client: Optional[HttpClient] = None,
        *,
        backend: str = "auto",
        rate_limit: Optional[RateLimitConfig] = None,
    ) -> None:
        """
        Args:
            config: verified site, token and API base URL.
            client: optional shared ``HttpClient``.
            backend: snowland-http backend name when creating a client.
            rate_limit: optional rate limiting configuration.
        """
        super().__init__(
            client, backend=backend, rate_limit=rate_limit
        )
        self._config = config

    @property
    def config(self) -> BaiduConfig:
        """Configuration currently in use."""
        return self._config

    def _endpoint(self, *, sitemap: bool = False) -> str:
        return f"{self._config.api_base.rstrip('/')}/urls"

    def _params(self, *, sitemap: bool = False) -> Dict[str, str]:
        params: Dict[str, str] = {
            "site": self._config.site,
            "token": self._config.token,
        }
        if sitemap:
            params["type"] = "sitemap"
        return params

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
        """Submit ``urls`` in one newline-delimited request."""
        if action is SeoAction.URL_DELETED:
            raise UnsupportedOperation(
                "Baidu submission API does not support URL_DELETED"
            )
        cleaned = self.normalize_urls(urls)
        headers = {"Content-Type": "text/plain"}
        try:
            resp = await self.safe_request(
                "POST",
                self._endpoint(),
                params=self._params(),
                headers=headers,
                data="\n".join(cleaned),
            )
        except Exception as exc:
            return self.result(
                success=False, failed=len(cleaned), message=str(exc)
            )

        payload = self._parse_payload(resp)
        if not resp.ok:
            return self.result(
                success=False,
                failed=len(cleaned),
                message=f"HTTP {resp.status_code}: {resp.text[:200]}",
                raw=payload,
            )

        submitted = int(payload.get("success", 0) or 0)
        failed = max(0, len(cleaned) - submitted)
        errors = payload.get("error") or []
        messages = [str(item) for item in errors]
        return self.result(
            success=failed == 0 and not messages,
            submitted=submitted,
            failed=failed,
            message="; ".join(messages)
            if messages
            else f"submitted {submitted} URL(s) to Baidu",
            raw=payload,
        )

    async def ping_sitemap(self, sitemap_url: str) -> SeoResult:
        """Submit a sitemap URL via ``type=sitemap``."""
        cleaned = self.normalize_urls([sitemap_url])
        headers = {"Content-Type": "text/plain"}
        try:
            resp = await self.safe_request(
                "POST",
                self._endpoint(sitemap=True),
                params=self._params(sitemap=True),
                headers=headers,
                data=cleaned[0],
            )
        except Exception as exc:
            return self.result(success=False, failed=1, message=str(exc))

        payload = self._parse_payload(resp)
        if not resp.ok:
            return self.result(
                success=False,
                failed=1,
                message=f"HTTP {resp.status_code}: {resp.text[:200]}",
                raw=payload,
            )
        submitted = int(payload.get("success", 0) or 0)
        errors = payload.get("error") or []
        messages = [str(item) for item in errors]
        return self.result(
            success=submitted > 0 and not messages,
            submitted=submitted,
            failed=max(0, 1 - submitted),
            message="; ".join(messages)
            if messages
            else f"submitted sitemap {cleaned[0]} to Baidu",
            raw=payload,
        )
