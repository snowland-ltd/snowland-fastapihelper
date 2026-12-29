# snowland-fastapihelper API 参考（v0.3.0）

本文档描述 `snowland_fastapihelper` 的全部公开 API 及其入参、返回值与行为，权威定义以源码为准。

> 英文版：[api_v0_3_0.md](api_v0_3_0.md)
> 上一版本：[v0.2.0](../v0_2_0/api_v0_2_0.zh.md)

---

## 1. 统一响应 — `snowland_fastapihelper.response`

所有接口统一返回 4 字段结构：

| 字段         | 类型 | 含义                                            |
|--------------|------|-------------------------------------------------|
| `successful` | bool | 成功 `true`，失败 `false`                       |
| `code`       | int  | 成功 `0`；失败为 `astartool.common.ErrorCode` 值 |
| `message`    | str  | 可读信息（成功为 `"ok"`）                       |
| `data`       | any  | 数据体，失败为 `null`                           |

`code` 取值来自 `astartool.common.ErrorCode`。

- `ok(data=None, message="ok") -> dict`：构造成功（非列表）响应。
- `ok_list(items, total, page, page_size) -> dict`：构造成功列表响应，`data` 内嵌分页元信息。
- `fail(code, message, data=None) -> dict`：构造失败响应。
- `class Pagination` / `pagination(...) -> Pagination`：保存分页参数（`page` / `page_size` / `offset` / `limit`）；`pagination` 为 FastAPI `Depends`，校验 `page >= 1`、`1 <= page_size <= 200`。
- `http_status_to_code(status_code: int) -> int`：HTTP 状态码映射为 `ErrorCode`。
- 常量：`DEFAULT_PAGE_SIZE = 20`、`MAX_PAGE_SIZE = 200`。

---

## 2. 异常 — `snowland_fastapihelper.exceptions`

- `class BizError(Exception)`：构造 `BizError(code: int = 1, message: str = "operation failed", data: Any = None)`，属性 `code` / `message` / `data`。
- `register_exception_handlers(app: FastAPI) -> None`：注册 `biz_error_handler`、`http_exception_handler`、`validation_exception_handler`、`unhandled_exception_handler`。所有处理器统一返回 **HTTP 200**，成败由 `successful` / `code` 表达。

---

## 3. 应用工厂 — `snowland_fastapihelper.app`

- `create_app(*args, **kwargs) -> FastAPI`：创建 `FastAPI` 应用并装配统一异常处理器。

---

## 4. 数据库抽象 — `snowland_fastapihelper.database`

与 ORM 无关，业务层只依赖 `get_crud(model, session)`。

- `class CRUDProtocol(ABC, Generic[ModelType])`：统一 CRUD 接口 `create` / `get_by_uuid` / `list` / `update` / `soft_delete` / `delete`；`get_by_uuid` / `list` 默认过滤软删除记录。
- `get_crud(model, session, *, backend=None) -> CRUDProtocol`：按 `type(session)` 或显式 `backend=` 派发；无匹配抛 `TypeError`，未知后端名抛 `KeyError`。
- `register_backend(name, session_type, factory) -> None` / `class BackendRegistry`：注册 `(model, session) -> CRUDProtocol` 工厂，暴露全局 `registry`。

---

## 5. SQLAlchemy 后端 — `snowland_fastapihelper.database.sqlalchemy`

*（可选依赖 `sqlalchemy`）* — 导入即自注册后端。

- 模型（`models.py`）：`Base`、`GUID`（`gen_uuid()`）、`UuidMixin`、`TimestampMixin`、`TenantMixin`、`MerchantMixin`、`SoftDeleteMixin`。`Base` / `UuidMixin` **不声明**数据库主键，需在各模型自行定义 `id` 自增主键。
- CRUD（`crud.py`）：`class CRUD(CRUDProtocol, Generic[ModelType])`，绑定 `AsyncSession`，自动应用 `SoftDeleteMixin` 过滤。

---

## 6. 顶层导出 — `snowland_fastapihelper`

始终可用（无需 `sqlalchemy`）：`ok`、`ok_list`、`fail`、`Pagination`、`pagination`、`DEFAULT_PAGE_SIZE`、`MAX_PAGE_SIZE`、`BizError`、`register_exception_handlers`、`create_app`、`CRUDProtocol`、`get_crud`、`register_backend`。

按需懒加载（首次访问时导入 `sqlalchemy`）：`Base`、`CRUD`、`GUID`、`gen_uuid`、`UuidMixin`、`TimestampMixin`、`TenantMixin`、`MerchantMixin`、`SoftDeleteMixin`。

`auth`、`captcha`、`seo` 各自位于独立子包，不在顶层重导出。

---

## 7. 身份与用户 — `snowland_fastapihelper.auth`

参照 `django.contrib.auth`，为**无 ORM 依赖**的普通 dataclass。

- `class AbstractBaseUser(ABC)`：抽象属性 `identity_key: str`。
- `class AbstractUser(AbstractBaseUser)`（dataclass）：字段 `uuid`、`username = None`、`tenant_id = None`、`merchant_id = None`；`identity_key` 为 `"user:{uuid}"`；`uuid` 为空抛 `ValueError`。
- `class User(AbstractUser)`：默认具体用户模型。
- `class VirtualUser(AbstractBaseUser)`（dataclass）：字段 `identity_type`、`identity_value`、`tenant_id = None`、`merchant_id = None`；`identity_key` 为 `"virtual:{type}:{value}"`；类型或值为空抛 `ValueError`。
- `get_user_model() -> Type[AbstractUser]` / `set_user_model(model) -> None`（非 `AbstractUser` 子类抛 `TypeError`）。

---

## 8. 验证码 — `snowland_fastapihelper.captcha`

与 ORM 无关的验证码服务，双时间窗口：`expire_seconds`（有效期）与 `retain_seconds`（保留时长，≥ 有效期）。验证码由 `astartool.random.random_digit_string`（`SystemRandom`，密码学安全）生成。

- `class CaptchaConfig`（dataclass）：`expire_seconds: int = 300`、`retain_seconds: int = 900`、`code_length: int = 6`，并校验取值。
- `class VerifyStatus(Enum)`：`SUCCESS` / `EXPIRED` / `NOT_FOUND` / `MISMATCH`。
- `class CaptchaService`：`CaptchaService(cache=None, config=None, key_prefix="captcha:")`；`async generate(principal, *, code=None, length=None) -> str`、`async verify(principal, code, *, consume=True) -> VerifyStatus`、`async invalidate(principal) -> None`、`async remaining_seconds(principal) -> Optional[int]`。
- 缓存后端（`backends.py`）：`class CacheBackend(ABC)`（`set` / `get` / `delete` / `exists`）、`get_cache(name="memory")`、`register_cache(name, factory)`、`class CacheRegistry`（全局 `registry`）。`MemoryCache(sweep_interval=60.0)` 内置后台清理线程（`<= 0` 关闭）；`RedisCache`（`redis_cache.py`，可选 `redis`，读 `REDIS_URL`，注册 `"redis"`）。

---

## 9. 搜索引擎收录（SEO）— `snowland_fastapihelper.seo` *(v0.3.0 新增)*

基于 `snowland_http.HttpClient`（多后端同步/异步传输、可选令牌桶限流）的可插拔 URL 提交抽象。`HttpClient`、`HttpResponse`、`RateLimitConfig` 由 `snowland_http` 重导出。

### 结果模型与异常 — `base.py`

- `class SeoAction(Enum)`：`URL_UPDATED`、`URL_DELETED`（对应 Google 的 `type`）。
- `class SeoError(Exception)`：SEO 异常基类。
- `class SeoConfigError(SeoError, ValueError)`：配置缺失或非法。
- `class UnsupportedOperation(SeoError)`：provider 不支持所请求的操作。
- `class SeoResult`（dataclass）：`provider: str`、`success: bool`、`submitted: int = 0`、`failed: int = 0`、`message: str = ""`、`raw: Any = None`；属性 `ok` 为 `success` 别名。
- `class SeoBatchResult`（dataclass）：`results: List[SeoResult]`；属性 `success`（全部成功）、`submitted`、`failed`（求和）；`by_provider(name) -> Optional[SeoResult]`（忽略大小写）。

### Provider 抽象 — `base.py`

- `class SeoProvider(ABC)`：
  - `name: str` — provider 标识。
  - `async submit_urls(urls, *, action=SeoAction.URL_UPDATED) -> SeoResult`（抽象方法）。
  - `async ping_sitemap(sitemap_url) -> SeoResult`：默认抛 `UnsupportedOperation`。
  - `result(*, success, submitted=0, failed=0, message="", raw=None) -> SeoResult`：构造带 `self.name` 的 `SeoResult`。
  - `async close() -> None`：默认空实现。
- `class HttpSeoProvider(SeoProvider)`：
  - 构造：`HttpSeoProvider(client: Optional[HttpClient] = None, *, backend: str = "auto", rate_limit: Optional[RateLimitConfig] = None)`。
  - `client` 属性；静态方法 `normalize_urls(urls)`（校验 http/https、去空白、去重，空或非法抛 `SeoError`）。
  - `safe_request(method, url, **kwargs) -> HttpResponse`：经 `HttpClient` 发请求（异步后端直接 await，同步后端在工作线程执行），传输异常包装为 `SeoError`。
  - `async close() -> None`：关闭底层 client。

### 配置 — `config.py`

- `class GoogleConfig`（dataclass）：`access_token: Union[str, Callable[[], str]]`（OAuth2 token 或返回 token 的无参可调用对象）、`api_base: str = "https://indexing.googleapis.com/v3"`；`resolve_token() -> str`。
- `class BaiduConfig`（dataclass）：`site: str`、`token: str`、`api_base: str = "http://data.zz.baidu.com"`；校验 site 为 http/https 且 token 非空。
- `class SogouConfig`（dataclass）：`site: str`、`token: str = ""`、`api_base: str = "https://zhanzhang.sogou.com"`、`submit_path: str = "/api/open/url/push"`、`ping_url: str = "http://ping.sogou.com/ping"`；各端点字段可覆盖。
- `AccessTokenProvider = Callable[[], str]`。

### 内置 Provider

- `class GoogleSeoProvider(HttpSeoProvider)` — `google.py`：逐条调用 `urlNotifications:publish`，带 `Authorization: Bearer <token>`；`ping_sitemap` 抛 `UnsupportedOperation`（Google 已弃用 sitemap ping）。
- `class BaiduSeoProvider(HttpSeoProvider)` — `baidu.py`：`POST /urls`，`site` / `token` 作为查询参数，请求体为换行分隔的 `text/plain`；`ping_sitemap` 使用 `type=sitemap`；不支持 `URL_DELETED`。
- `class SogouSeoProvider(HttpSeoProvider)` — `sogou.py`：`POST` JSON `{"site", "urls", "token"}` 到 `submit_path`；`ping_sitemap` 为 `GET ping_url` 带 `url=` 参数；不支持 `URL_DELETED`。
- 三者均接受 `(config, client=None, *, backend="auto", rate_limit=None)`，并提供 `config` 属性。

### 注册表 — `registry.py`

- `class SeoRegistry`：`register(name, factory)`、`get(name) -> SeoProvider`（每个名称共享一个实例）、`names() -> List[str]`；名称统一转小写。
- 全局 `registry`、`register_seo(name, factory)`、`get_seo(name)`。

### 统一服务 — `service.py`

- `class SeoService`：
  - 构造：`SeoService(providers: Optional[Mapping[str, SeoProvider]] = None, *, provider_names: Optional[Sequence[str]] = None)`。可直接注入 provider、按名称从注册表解析，或（两者均为 `None` 时）取所有已注册引擎；为空抛 `SeoConfigError`。
  - `providers` 属性、`provider_names() -> List[str]`。
  - `async submit(urls, *, providers=None, action=SeoAction.URL_UPDATED) -> SeoBatchResult`：向所选 provider 广播（默认全部）。
  - `async submit_to(name, urls, *, action=...) -> SeoResult`：提交到单个 provider。
  - `async ping_sitemap(sitemap_url, *, providers=None) -> SeoBatchResult`。
  - provider 异常（含 `UnsupportedOperation`）统一转为失败的 `SeoResult`，单个引擎失败不阻塞其它引擎；结果中的 `provider` 名归一为注册名。

### 链接收集 — `discovery.py`

- `collect_urls_from_routers(routers, base_url, *, methods=None, exclude_paths=None, include_in_schema=True) -> List[str]`：从单个 `APIRouter` / `FastAPI` 应用或 router 列表（任意可迭代对象）提取完整静态 URL。默认仅 `GET`，跳过含路径参数（`{...}`）的路由、跳过 `include_in_schema=False` 的路由（文档端点）、应用 `exclude_paths`，去重并保序；`base_url` 非绝对 http/https URL 抛 `ValueError`。
- `collect_urls_from_app`：上述函数的向后兼容别名。

### 示例
```python
from snowland_fastapihelper.seo import (
    BaiduConfig, BaiduSeoProvider,
    GoogleConfig, GoogleSeoProvider,
    SeoService, collect_urls_from_routers,
)

service = SeoService(providers={
    "google": GoogleSeoProvider(GoogleConfig(access_token="你的 OAuth token")),
    "baidu": BaiduSeoProvider(BaiduConfig("https://example.com", "你的 token")),
})
urls = collect_urls_from_routers(
    [content_router, product_router], base_url="https://example.com"
)
result = await service.submit(urls)
```
