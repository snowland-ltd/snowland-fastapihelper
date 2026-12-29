# snowland-fastapihelper API Reference (v0.3.0)

This document describes every public API of `snowland_fastapihelper` with its
inputs, outputs and behavior. See the code for the authoritative definition.

> Chinese version: [api_v0_3_0.zh.md](api_v0_3_0.zh.md)
> Previous release: [v0.2.0](../v0_2_0/api_v0_2_0.md)

---

## 1. Unified Response — `snowland_fastapihelper.response`

All endpoints share a fixed 4-field envelope:

| Field        | Type    | Meaning                                            |
|--------------|---------|----------------------------------------------------|
| `successful` | bool    | `true` on success, `false` on failure              |
| `code`       | int     | `0` on success; an `astartool.common.ErrorCode` value otherwise |
| `message`    | str     | Human-readable message (`"ok"` on success)         |
| `data`       | any     | Payload, or `null` on failure                      |

`code` values come from `astartool.common.ErrorCode`.

### `ok(data=None, message="ok") -> dict`
Build a success (non-list) response.
- **Output**: `{"successful": True, "code": 0, "message": message, "data": data}`.

### `ok_list(items, total, page, page_size) -> dict`
Build a success (list) response with pagination metadata in `data`.

### `fail(code, message, data=None) -> dict`
Build a failure response.

### `class Pagination` / `pagination(...) -> Pagination`
Holds parsed pagination params (`page`, `page_size`, `offset`, `limit`);
`pagination` is a FastAPI `Depends` validating `page >= 1` and `1 <= page_size <= 200`.

### `http_status_to_code(status_code: int) -> int`
Map an HTTP status to an `ErrorCode` value.

### Constants
`DEFAULT_PAGE_SIZE = 20`, `MAX_PAGE_SIZE = 200`.

---

## 2. Exceptions — `snowland_fastapihelper.exceptions`

### `class BizError(Exception)`
- **Constructor**: `BizError(code: int = 1, message: str = "operation failed", data: Any = None)`.
- **Attributes**: `code`, `message`, `data`.

### `register_exception_handlers(app: FastAPI) -> None`
Register `biz_error_handler`, `http_exception_handler`,
`validation_exception_handler` and `unhandled_exception_handler`. Every handler
returns **HTTP 200** with the unified body; success/failure is expressed via
`successful`/`code`.

---

## 3. App Factory — `snowland_fastapihelper.app`

### `create_app(*args, **kwargs) -> FastAPI`
Create a `FastAPI` app and wire up the unified exception handlers.

---

## 4. Database Abstraction — `snowland_fastapihelper.database`

ORM-agnostic. Business code depends only on `get_crud(model, session)`.

### `class CRUDProtocol(ABC, Generic[ModelType])`
Unified CRUD interface: `create`, `get_by_uuid`, `list`, `update`, `soft_delete`,
`delete`. `get_by_uuid`/`list` filter out soft-deleted rows by default.

### `get_crud(model, session, *, backend=None) -> CRUDProtocol`
Unified entry point; dispatches by `type(session)` or the explicit `backend=`.
Raises `TypeError` (no backend for session type) or `KeyError` (unknown backend).

### `register_backend(name, session_type, factory) -> None` / `class BackendRegistry`
Register a CRUD factory `(model, session) -> CRUDProtocol`; a global `registry`
is exposed.

---

## 5. SQLAlchemy Backend — `snowland_fastapihelper.database.sqlalchemy`

*(optional dependency: `sqlalchemy`)* — import to auto-register the backend.

### Models — `models.py`
`Base`, `GUID` (`gen_uuid()`), `UuidMixin`, `TimestampMixin`, `TenantMixin`,
`MerchantMixin`, `SoftDeleteMixin`. `Base`/`UuidMixin` do **not** declare a DB
primary key; declare your own `id` autoincrement PK on each model.

### CRUD — `crud.py`
`class CRUD(CRUDProtocol, Generic[ModelType])`: async CRUD bound to an
`AsyncSession`, auto-applies `SoftDeleteMixin` filtering.

---

## 6. Top-level Exports — `snowland_fastapihelper`

Always available (no `sqlalchemy` needed):
`ok`, `ok_list`, `fail`, `Pagination`, `pagination`, `DEFAULT_PAGE_SIZE`,
`MAX_PAGE_SIZE`, `BizError`, `register_exception_handlers`, `create_app`,
`CRUDProtocol`, `get_crud`, `register_backend`.

Lazily available (imports `sqlalchemy` on first access):
`Base`, `CRUD`, `GUID`, `gen_uuid`, `UuidMixin`, `TimestampMixin`, `TenantMixin`,
`MerchantMixin`, `SoftDeleteMixin`.

The `auth`, `captcha` and `seo` features live in their own subpackages and are
not re-exported at the top level.

---

## 7. Identity & Users — `snowland_fastapihelper.auth`

Modelled after `django.contrib.auth`; plain dataclasses with **no ORM dependency**.

- `class AbstractBaseUser(ABC)`: contract with abstract property `identity_key: str`.
- `class AbstractUser(AbstractBaseUser)` (dataclass): fields `uuid`, `username =
  None`, `tenant_id = None`, `merchant_id = None`; `identity_key` = `"user:{uuid}"`;
  raises `ValueError` if `uuid` is empty.
- `class User(AbstractUser)`: default concrete user model.
- `class VirtualUser(AbstractBaseUser)` (dataclass): fields `identity_type`,
  `identity_value`, `tenant_id = None`, `merchant_id = None`; `identity_key` =
  `"virtual:{type}:{value}"`; raises `ValueError` if type or value is empty.
- `get_user_model() -> Type[AbstractUser]`, `set_user_model(model) -> None`
  (raises `TypeError` if `model` is not an `AbstractUser` subclass).

---

## 8. Captcha — `snowland_fastapihelper.captcha`

ORM-agnostic verification-code service with two time windows: `expire_seconds`
(validity) and `retain_seconds` (record kept, >= expiry). Codes come from
`astartool.random.random_digit_string` (SystemRandom, cryptographically secure).

### `class CaptchaConfig` (dataclass)
`expire_seconds: int = 300`, `retain_seconds: int = 900`, `code_length: int = 6`;
validates `expire_seconds > 0`, `retain_seconds >= expire_seconds`, `code_length > 0`.

### `class VerifyStatus(Enum)`
`SUCCESS` / `EXPIRED` / `NOT_FOUND` / `MISMATCH`.

### `class CaptchaService`
- **Constructor**: `CaptchaService(cache: Optional[CacheBackend] = None,
  config: Optional[CaptchaConfig] = None, key_prefix: str = "captcha:")` (cache
  defaults to `get_cache("memory")`).
- **`async generate(principal, *, code=None, length=None) -> str`**: issue a code,
  replacing any existing one; returns the code.
- **`async verify(principal, code, *, consume=True) -> VerifyStatus`**: verify;
  `consume=True` deletes the record on success (single-use).
- **`async invalidate(principal) -> None`** / **`async remaining_seconds(principal) -> Optional[int]`**.

### Cache backends — `backends.py`
`class CacheBackend(ABC)` (`set`, `get`, `delete`, `exists`), `get_cache(name="memory")`,
`register_cache(name, factory)`, `class CacheRegistry` (global `registry`).
`MemoryCache(sweep_interval=60.0)` (built-in, daemon sweeper; `<= 0` disables it).
`RedisCache` (`redis_cache.py`, optional `redis`, reads `REDIS_URL`, registers `"redis"`).

---

## 9. SEO (Search Engine Indexing) — `snowland_fastapihelper.seo` *(new in v0.3.0)*

Pluggable URL-submission abstraction built on `snowland_http.HttpClient`
(multi-backend sync/async transport with optional token-bucket rate limiting).
`HttpClient`, `HttpResponse`, `RateLimitConfig` are re-exported from `snowland_http`.

### Result models & exceptions — `base.py`

- **`class SeoAction(Enum)`**: `URL_UPDATED`, `URL_DELETED` (maps to Google's `type`).
- **`class SeoError(Exception)`**: base SEO exception.
- **`class SeoConfigError(SeoError, ValueError)`**: missing/invalid config.
- **`class UnsupportedOperation(SeoError)`**: provider lacks the requested operation.
- **`class SeoResult`** (dataclass): `provider: str`, `success: bool`,
  `submitted: int = 0`, `failed: int = 0`, `message: str = ""`, `raw: Any = None`;
  property `ok` aliases `success`.
- **`class SeoBatchResult`** (dataclass): `results: List[SeoResult]`;
  properties `success` (all succeeded), `submitted`, `failed` (sums);
  `by_provider(name) -> Optional[SeoResult]` (case-insensitive).

### Provider abstraction — `base.py`

- **`class SeoProvider(ABC)`**:
  - `name: str` — provider identifier.
  - **`async submit_urls(urls, *, action=SeoAction.URL_UPDATED) -> SeoResult`** (abstract).
  - **`async ping_sitemap(sitemap_url) -> SeoResult`** — default raises `UnsupportedOperation`.
  - `result(*, success, submitted=0, failed=0, message="", raw=None) -> SeoResult` —
    build a `SeoResult` tagged with `self.name`.
  - **`async close() -> None`** — no-op by default.
- **`class HttpSeoProvider(SeoProvider)`**:
  - **Constructor**: `HttpSeoProvider(client: Optional[HttpClient] = None, *,
    backend: str = "auto", rate_limit: Optional[RateLimitConfig] = None)`.
  - `client` property; static `normalize_urls(urls)` (validates http/https, strips,
    deduplicates, raises `SeoError` on empty/invalid input).
  - `safe_request(method, url, **kwargs) -> HttpResponse` — sends via `HttpClient`
    (async backends awaited directly; sync backends run in a worker thread) and
    wraps transport failures as `SeoError`.
  - **`async close() -> None`** — closes the underlying client.

### Configuration — `config.py`

- **`class GoogleConfig`** (dataclass): `access_token: Union[str, Callable[[], str]]`
  (OAuth2 token or a zero-arg token provider), `api_base: str =
  "https://indexing.googleapis.com/v3"`; `resolve_token() -> str`.
- **`class BaiduConfig`** (dataclass): `site: str`, `token: str`,
  `api_base: str = "http://data.zz.baidu.com"`; validates site is http/https and
  token is non-empty.
- **`class SogouConfig`** (dataclass): `site: str`, `token: str = ""`,
  `api_base: str = "https://zhanzhang.sogou.com"`,
  `submit_path: str = "/api/open/url/push"`,
  `ping_url: str = "http://ping.sogou.com/ping"`; endpoint fields overridable.
- `AccessTokenProvider = Callable[[], str]`.

### Built-in providers

- **`class GoogleSeoProvider(HttpSeoProvider)`** — `google.py`: publishes one
  `urlNotifications:publish` call per URL with `Authorization: Bearer <token>`;
  `ping_sitemap` raises `UnsupportedOperation` (Google deprecated sitemap ping).
- **`class BaiduSeoProvider(HttpSeoProvider)`** — `baidu.py`: `POST /urls` with
  `site`/`token` query params and a newline-separated `text/plain` body;
  `ping_sitemap` uses `type=sitemap`; `URL_DELETED` unsupported.
- **`class SogouSeoProvider(HttpSeoProvider)`** — `sogou.py`: `POST` JSON
  `{"site", "urls", "token"}` to `submit_path`; `ping_sitemap` does `GET ping_url`
  with `url=` param; `URL_DELETED` unsupported.
- All three accept `(config, client=None, *, backend="auto", rate_limit=None)`
  and expose a `config` property.

### Registry — `registry.py`

- **`class SeoRegistry`**: `register(name, factory)`, `get(name) -> SeoProvider`
  (one shared instance per name), `names() -> List[str]`. Names are lowercased.
- Global `registry`, `register_seo(name, factory)`, `get_seo(name)`.

### Unified service — `service.py`

- **`class SeoService`**:
  - **Constructor**: `SeoService(providers: Optional[Mapping[str, SeoProvider]] =
    None, *, provider_names: Optional[Sequence[str]] = None)`. Providers can be
    injected directly, resolved from the registry by name, or (when both are
    `None`) taken from all registered engines. Raises `SeoConfigError` if empty.
  - `providers` property, `provider_names() -> List[str]`.
  - **`async submit(urls, *, providers=None, action=SeoAction.URL_UPDATED) ->
    SeoBatchResult`** — broadcast to selected providers (all by default).
  - **`async submit_to(name, urls, *, action=...) -> SeoResult`** — single provider.
  - **`async ping_sitemap(sitemap_url, *, providers=None) -> SeoBatchResult`**.
  - Provider exceptions (including `UnsupportedOperation`) are converted into
    failed `SeoResult`s so one engine never blocks the others; result labels are
    normalised to the registry name.

### URL discovery — `discovery.py`

- **`collect_urls_from_routers(routers, base_url, *, methods=None,
  exclude_paths=None, include_in_schema=True) -> List[str]`**: extract full,
  static URLs from a single `APIRouter`/`FastAPI` app or a list/iterable of them.
  Only `GET` routes by default, skips routes with path parameters (`{...}`),
  skips `include_in_schema=False` routes (docs endpoints), applies
  `exclude_paths`, deduplicates preserving order. Raises `ValueError` if
  `base_url` is not an absolute http/https URL.
- `collect_urls_from_app` — backward-compatible alias of the above.

### Example
```python
from snowland_fastapihelper.seo import (
    BaiduConfig, BaiduSeoProvider,
    GoogleConfig, GoogleSeoProvider,
    SeoService, collect_urls_from_routers,
)

service = SeoService(providers={
    "google": GoogleSeoProvider(GoogleConfig(access_token="your OAuth token")),
    "baidu": BaiduSeoProvider(BaiduConfig("https://example.com", "your token")),
})
urls = collect_urls_from_routers(
    [content_router, product_router], base_url="https://example.com"
)
result = await service.submit(urls)
```
