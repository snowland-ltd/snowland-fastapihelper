# -*- coding: utf-8 -*-
"""Google SEO provider backed by the Google Indexing API.

The ``urlNotifications:publish`` endpoint accepts one URL per call, so a batch
is sent as sequential requests. Sitemap ping is deliberately not implemented:
Google deprecated it in 2023 and recommends submitting sitemaps via Search
Console instead.
"""
from typing import List, Optional, Sequence

from snowland_http import HttpClient, RateLimitConfig

from snowland_fastapihelper.seo.base import (
    HttpSeoProvider,
    SeoAction,
    SeoConfigError,
    SeoResult,
    UnsupportedOperation,
)
from snowland_fastapihelper.seo.config import GoogleConfig


class GoogleSeoProvider(HttpSeoProvider):
    """Google indexing adapter using ``urlNotifications:publish``."""

    name = "google"

    def __init__(
        self,
        config: GoogleConfig,
        client: Optional[HttpClient] = None,
        *,
        backend: str = "auto",
        rate_limit: Optional[RateLimitConfig] = None,
    ) -> None:
        """
        Args:
            config: OAuth2 credentials and API base URL.
            client: optional shared ``HttpClient`` (ignores ``backend`` /
                ``rate_limit`` when provided).
            backend: snowland-http backend name when creating a client.
            rate_limit: optional rate limiting configuration.
        """
        super().__init__(
            client, backend=backend, rate_limit=rate_limit
        )
        self._config = config

    @property
    def config(self) -> GoogleConfig:
        """Configuration currently in use."""
        return self._config

    async def submit_urls(
        self,
        urls: Sequence[str],
        *,
        action: SeoAction = SeoAction.URL_UPDATED,
    ) -> SeoResult:
        """Publish an indexing notification for each URL in ``urls``."""
        cleaned = self.normalize_urls(urls)
        try:
            token = self._config.resolve_token()
        except SeoConfigError as exc:
            return self.result(
                success=False, failed=len(cleaned), message=str(exc)
            )

        endpoint = (
            f"{self._config.api_base.rstrip('/')}/urlNotifications:publish"
        )
        headers = {"Authorization": f"Bearer {token}"}
        submitted = 0
        errors: List[str] = []
        responses: List[str] = []
        for url in cleaned:
            try:
                resp = await self.safe_request(
                    "POST",
                    endpoint,
                    headers=headers,
                    json={"url": url, "type": action.value},
                )
            except Exception as exc:
                errors.append(f"{url}: {exc}")
                continue
            responses.append(resp.text)
            if resp.ok:
                submitted += 1
            else:
                errors.append(
                    f"{url}: HTTP {resp.status_code} {resp.text[:200]}"
                )

        failed = len(errors)
        return self.result(
            success=failed == 0,
            submitted=submitted,
            failed=failed,
            message="; ".join(errors)
            if errors
            else f"submitted {submitted} URL(s) to Google",
            raw=responses,
        )

    async def ping_sitemap(self, sitemap_url: str) -> SeoResult:
        """Google no longer supports sitemap ping."""
        raise UnsupportedOperation(
            "Google deprecated sitemap ping; submit sitemaps via Search Console"
        )
