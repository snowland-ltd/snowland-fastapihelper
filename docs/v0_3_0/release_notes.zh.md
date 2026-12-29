# 发布说明 — v0.3.0

**发布日期：** 2026-12-29

## 核心亮点

- 新增 **SEO（搜索引擎收录）** 包：可插拔的 provider 抽象，内置 Google / 百度 / 搜狗三家实现，基于 `snowland-http`。
- 可直接从单个 `APIRouter` 或 **router 列表**收集待提交链接，按 router 粒度决定哪些路由参与 SEO，其余不纳入。
- `snowland-http>=0.3` 成为核心依赖（多后端 HTTP，支持可选限流）。

## 新功能

### 搜索引擎收录 — `snowland_fastapihelper.seo`

搜索引擎收录 / URL 提交抽象。业务层依赖 `SeoProvider` / `SeoService`，HTTP I/O 委托给 `snowland_http.HttpClient`。

- **抽象层**（`base.py`）：`SeoProvider`（异步 `submit_urls`、可选 `ping_sitemap`）、`HttpSeoProvider`（传输 + URL 规范化 + 错误包装）、`SeoAction`、`SeoResult`、`SeoBatchResult`、`SeoError` / `SeoConfigError` / `UnsupportedOperation`。
- **内置 Provider**：
  - `GoogleSeoProvider` — Google Indexing API（`urlNotifications:publish`），通过 `GoogleConfig` 提供 OAuth2 token（字符串或可调用对象）。
  - `BaiduSeoProvider` — 百度普通收录 + `type=sitemap`，通过 `BaiduConfig(site, token)` 配置。
  - `SogouSeoProvider` — 搜狗 URL 提交 + sitemap ping，通过 `SogouConfig` 配置（各端点字段可覆盖）。
- **注册表**（`registry.py`）：`SeoRegistry`、`register_seo`、`get_seo`；实现 `SeoProvider.submit_urls` 并注册工厂即可接入自定义引擎。
- **统一服务**（`service.py`）：`SeoService.submit`（广播）、`submit_to`、`ping_sitemap`；单个引擎失败被隔离为失败结果，不阻塞其它引擎。
- **链接收集**（`discovery.py`）：`collect_urls_from_routers`（别名 `collect_urls_from_app`）从单个 router/应用或 router 列表提取静态 GET 链接，跳过路径参数路由与文档端点；支持 `methods`、`exclude_paths`、`include_in_schema`。

## 打包

- `pyproject.toml` 与 `requirements.txt` 的 `dependencies` 新增 `snowland-http>=0.3`。
- 版本号升级为 `0.3.0`（单一来源：`snowland_fastapihelper.__version__`）。

## 升级说明

- 对 v0.2.x 的公开接口（`response`、`exceptions`、`app`、`database`、`auth`、`captcha`）**无破坏性改动**；`seo` 为新增子包。
- 提交链接需要各引擎侧凭据（Google OAuth2、百度 `site` + `token`、搜狗站点/token），应放在服务端，不要暴露在浏览器端。

## API 参考

见 [`api_v0_3_0.zh.md`](api_v0_3_0.zh.md)。
