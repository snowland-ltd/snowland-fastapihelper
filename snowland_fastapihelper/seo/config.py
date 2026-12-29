# -*- coding: utf-8 -*-
"""Configuration dataclasses for the built-in SEO providers."""
import urllib.parse
from dataclasses import dataclass
from typing import Callable, Union

from snowland_fastapihelper.seo.base import SeoConfigError

AccessTokenProvider = Callable[[], str]


def _normalize_site(site: str) -> str:
    """Validate a site URL and strip its trailing slash."""
    value = site.strip() if isinstance(site, str) else ""
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise SeoConfigError(
            f"site must be an absolute http/https URL, got {site!r}"
        )
    return value.rstrip("/")


@dataclass
class GoogleConfig:
    """Credentials for the Google Indexing API.

    Attributes:
        access_token: OAuth2 token with the indexing scope, or a zero-argument
            callable returning a fresh token (recommended so expired tokens are
            refreshed automatically).
        api_base: base URL of the Indexing API, overridable for testing.
    """

    access_token: Union[str, AccessTokenProvider]
    api_base: str = "https://indexing.googleapis.com/v3"

    def resolve_token(self) -> str:
        """Return a non-empty access token, calling the provider if needed."""
        token = (
            self.access_token()
            if callable(self.access_token)
            else self.access_token
        )
        if not isinstance(token, str) or not token.strip():
            raise SeoConfigError(
                "Google access_token must be a non-empty string or a callable "
                "returning one"
            )
        return token.strip()


@dataclass
class BaiduConfig:
    """Credentials for Baidu's link submission API (普通收录).

    Attributes:
        site: registered site URL (must match the verified site in Baidu
            Webmaster Tools).
        token: site-specific API token from Baidu Webmaster Tools.
        api_base: base URL of the submission API, overridable for testing.
    """

    site: str
    token: str
    api_base: str = "http://data.zz.baidu.com"

    def __post_init__(self) -> None:
        self.site = _normalize_site(self.site)
        if not isinstance(self.token, str) or not self.token.strip():
            raise SeoConfigError("Baidu token must be a non-empty string")
        self.token = self.token.strip()


@dataclass
class SogouConfig:
    """Credentials for Sogou's link submission API.

    Attributes:
        site: registered site URL (must match the verified site in Sogou
            Webmaster Tools).
        token: optional site token, sent in the submission payload when set.
        api_base: base URL of the Sogou Webmaster API.
        submit_path: path of the URL submission endpoint.
        ping_url: optional sitemap ping endpoint; set to an empty string to
            disable ping support. Endpoint URLs may change with Sogou's
            platform, so override these fields to match the current docs.
    """

    site: str
    token: str = ""
    api_base: str = "https://zhanzhang.sogou.com"
    submit_path: str = "/api/open/url/push"
    ping_url: str = "http://ping.sogou.com/ping"

    def __post_init__(self) -> None:
        self.site = _normalize_site(self.site)
        self.token = self.token.strip() if isinstance(self.token, str) else ""
