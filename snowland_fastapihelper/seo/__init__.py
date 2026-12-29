# -*- coding: utf-8 -*-
"""SEO (search engine optimization) support.

Provides an ORM-independent abstraction for submitting URLs to search engines
so newly published or updated pages are indexed quickly. Business code depends
on ``SeoProvider`` / ``SeoService``, while concrete engines (Google, Baidu,
Sogou) are injected or looked up by name via ``SeoRegistry``.

HTTP I/O is delegated to ``snowland_http.HttpClient`` (pluggable backends and
optional rate limiting), so this module requires ``snowland-http`` to be
installed.
"""
from snowland_http import HttpClient, HttpResponse, RateLimitConfig

from snowland_fastapihelper.seo.base import (
    HttpSeoProvider,
    SeoAction,
    SeoBatchResult,
    SeoConfigError,
    SeoError,
    SeoProvider,
    SeoResult,
    UnsupportedOperation,
)
from snowland_fastapihelper.seo.baidu import BaiduSeoProvider
from snowland_fastapihelper.seo.config import (
    AccessTokenProvider,
    BaiduConfig,
    GoogleConfig,
    SogouConfig,
)
from snowland_fastapihelper.seo.discovery import (
    collect_urls_from_app,
    collect_urls_from_routers,
)
from snowland_fastapihelper.seo.google import GoogleSeoProvider
from snowland_fastapihelper.seo.registry import (
    SeoProviderFactory,
    SeoRegistry,
    get_seo,
    register_seo,
    registry,
)
from snowland_fastapihelper.seo.service import SeoService
from snowland_fastapihelper.seo.sogou import SogouSeoProvider

__all__ = [
    "HttpClient",
    "HttpResponse",
    "RateLimitConfig",
    "SeoAction",
    "SeoError",
    "SeoConfigError",
    "UnsupportedOperation",
    "SeoResult",
    "SeoBatchResult",
    "SeoProvider",
    "HttpSeoProvider",
    "SeoProviderFactory",
    "SeoRegistry",
    "registry",
    "register_seo",
    "get_seo",
    "SeoService",
    "collect_urls_from_app",
    "collect_urls_from_routers",
    "AccessTokenProvider",
    "GoogleConfig",
    "GoogleSeoProvider",
    "BaiduConfig",
    "BaiduSeoProvider",
    "SogouConfig",
    "SogouSeoProvider",
]
