# -*- coding: utf-8 -*-
"""Collect submittable URLs from FastAPI routers.

Search engines can only index static, publicly reachable pages. This module
inspects the ``.routes`` of the given router(s) and yields full URLs for routes
that are safe to submit:

* only ``GET`` routes by default (configurable via ``methods``);
* routes without path parameters (e.g. ``/items/{id}`` is skipped because its
  concrete URL set cannot be enumerated);
* routes included in the OpenAPI schema, which automatically excludes FastAPI's
  built-in docs endpoints (``/docs``, ``/redoc``, ``/openapi.json``, ...);
* any paths explicitly listed in ``exclude_paths``.

Pass a single router (or FastAPI app) to collect just that group of routes, or
a list of routers to collect several -- this lets you keep links that should
not be SEO-optimized in separate routers and leave them out.
"""
import urllib.parse
from typing import Any, Iterable, Iterator, List, Optional, Sequence, Set

DEFAULT_METHODS = frozenset({"GET"})


def _normalize_base_url(base_url: str) -> str:
    """Validate ``base_url`` and strip its trailing slash."""
    value = base_url.strip() if isinstance(base_url, str) else ""
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(
            f"base_url must be an absolute http/https URL, got {base_url!r}"
        )
    return value.rstrip("/")


def _iter_routes(routers: Any) -> Iterator[Any]:
    """Yield routes from a single router/app or a sequence of routers.

    A router-like object is detected by the presence of ``.routes``; any other
    object is treated as an iterable of router-like objects.
    """
    sources = (routers,) if hasattr(routers, "routes") else routers
    for source in sources:
        yield from getattr(source, "routes", ())


def collect_urls_from_routers(
    routers: Any,
    base_url: str,
    *,
    methods: Optional[Iterable[str]] = None,
    exclude_paths: Optional[Sequence[str]] = None,
    include_in_schema: bool = True,
) -> List[str]:
    """Extract full, static URLs from one or more routers for SEO submission.

    Args:
        routers: a single ``APIRouter`` / ``FastAPI`` app, or a list (or any
            iterable) of them. Only routes belonging to these routers are
            collected, so non-SEO routes can be kept out by placing them in
            other routers.
        base_url: site origin used as the URL prefix, e.g.
            ``"https://example.com"``.
        methods: HTTP methods to include; defaults to ``{"GET"}``.
        exclude_paths: exact route paths to skip (e.g. ``["/health"]``).
        include_in_schema: when True (default), skip routes whose
            ``include_in_schema`` attribute is False, which filters out
            FastAPI's built-in documentation endpoints.

    Returns:
        Deduplicated full URLs in route declaration order.

    Raises:
        ValueError: when ``base_url`` is not an absolute http/https URL.
    """
    origin = _normalize_base_url(base_url)
    wanted: Set[str] = (
        {m.upper() for m in methods}
        if methods is not None
        else set(DEFAULT_METHODS)
    )
    excluded: Set[str] = (
        {p.strip().rstrip("/") or "/" for p in exclude_paths}
        if exclude_paths is not None
        else set()
    )

    urls: List[str] = []
    seen: Set[str] = set()
    for route in _iter_routes(routers):
        path = getattr(route, "path", None)
        if not isinstance(path, str) or not path.startswith("/"):
            continue
        if "{" in path or "}" in path:
            continue
        if include_in_schema and getattr(route, "include_in_schema", True) is False:
            continue
        route_methods = getattr(route, "methods", None)
        if route_methods is not None:
            if not wanted.intersection(
                {m.upper() for m in route_methods}
            ):
                continue
        elif "GET" not in wanted:
            continue
        normalized_path = path.rstrip("/") or "/"
        if normalized_path in excluded:
            continue
        url = f"{origin}{normalized_path}"
        if url not in seen:
            seen.add(url)
            urls.append(url)
    return urls


# Backward-compatible alias: a FastAPI app is also a router-like object.
collect_urls_from_app = collect_urls_from_routers
