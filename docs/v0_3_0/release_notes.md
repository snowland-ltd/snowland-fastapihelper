# Release Notes — v0.3.0

**Release date:** 2026-12-29

## Highlights

- New **SEO (search engine indexing)** package with a pluggable provider
  abstraction and built-in Google / Baidu / Sogou implementations, built on
  `snowland-http`.
- Collect submittable URLs directly from one `APIRouter` or a **list of routers**,
  so you opt routes in to SEO by router granularity and leave non-SEO routes out.
- `snowland-http>=0.3` is now a core dependency (multi-backend HTTP with optional
  rate limiting).

## New Features

### SEO — `snowland_fastapihelper.seo`

A search engine indexing / URL-submission abstraction. Business code depends on
`SeoProvider` / `SeoService`; HTTP I/O is delegated to `snowland_http.HttpClient`.

- **Abstractions** (`base.py`): `SeoProvider` (async `submit_urls`, optional
  `ping_sitemap`), `HttpSeoProvider` (transport + URL normalization + error
  wrapping), `SeoAction`, `SeoResult`, `SeoBatchResult`, `SeoError` /
  `SeoConfigError` / `UnsupportedOperation`.
- **Built-in providers**:
  - `GoogleSeoProvider` — Google Indexing API (`urlNotifications:publish`),
    OAuth2 token (string or callable) via `GoogleConfig`.
  - `BaiduSeoProvider` — Baidu link submission (普通收录) + `type=sitemap`
    via `BaiduConfig(site, token)`.
  - `SogouSeoProvider` — Sogou URL submission + sitemap ping via `SogouConfig`
    (endpoint fields overridable).
- **Registry** (`registry.py`): `SeoRegistry`, `register_seo`, `get_seo` — add a
  custom engine by implementing `SeoProvider.submit_urls` and registering a
  factory.
- **Unified service** (`service.py`): `SeoService.submit` (broadcast),
  `submit_to`, `ping_sitemap`; provider failures are isolated into failed results
  so one engine never blocks the others.
- **URL discovery** (`discovery.py`): `collect_urls_from_routers` (alias
  `collect_urls_from_app`) extracts static GET URLs from a single router/app or a
  list of routers, skipping path-parameter routes and docs endpoints; supports
  `methods`, `exclude_paths`, `include_in_schema`.

## Packaging

- `snowland-http>=0.3` added to `dependencies` in `pyproject.toml` and
  `requirements.txt`.
- Version bumped to `0.3.0` (single-sourced from `snowland_fastapihelper.__version__`).

## Upgrade Notes

- No breaking changes to the v0.2.x surface (`response`, `exceptions`, `app`,
  `database`, `auth`, `captcha`). `seo` is an additive subpackage.
- Submitting URLs requires engine-side credentials (Google OAuth2, Baidu
  `site` + `token`, Sogou site/token); these belong on the server, not in the
  browser.

## API Reference

See [`api_v0_3_0.md`](api_v0_3_0.md).
