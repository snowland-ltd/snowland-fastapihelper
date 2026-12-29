# -*- coding: utf-8 -*-
"""Unit tests for the seo module (stdlib unittest)."""
import asyncio
import importlib.util
import json
import os
import threading
import unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Callable, Dict, List, Optional, Tuple

from fastapi import APIRouter, FastAPI
from snowland_http import HttpClient, RateLimitConfig

from snowland_fastapihelper.seo import (
    BaiduConfig,
    collect_urls_from_app,
    collect_urls_from_routers,
    BaiduSeoProvider,
    GoogleConfig,
    GoogleSeoProvider,
    HttpSeoProvider,
    SeoAction,
    SeoBatchResult,
    SeoConfigError,
    SeoError,
    SeoProvider,
    SeoRegistry,
    SeoResult,
    SeoService,
    SogouConfig,
    SogouSeoProvider,
    UnsupportedOperation,
    get_seo,
    register_seo,
    registry,
)


class _RecordingServer:
    """Local HTTP server that records requests and replays scripted responses."""

    def __init__(self) -> None:
        self.requests: List[Dict[str, Any]] = []
        self.responder: Optional[
            Callable[[Dict[str, Any]], Tuple[int, str]]
        ] = None
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _handle(self) -> None:
                length = int(self.headers.get("Content-Length", 0))
                body = (
                    self.rfile.read(length).decode("utf-8") if length else ""
                )
                request = {
                    "method": self.command,
                    "path": self.path,
                    "headers": dict(self.headers),
                    "body": body,
                }
                outer.requests.append(request)
                if outer.responder is not None:
                    status, payload = outer.responder(request)
                else:
                    status, payload = 200, '{"success": 1}'
                raw = payload.encode("utf-8")
                self.send_response(status)
                self.send_header(
                    "Content-Type", "application/json; charset=utf-8"
                )
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:
                self._handle()

            def do_POST(self) -> None:
                self._handle()

            def log_message(self, *args: Any) -> None:
                return

        self._server = HTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever, daemon=True
        )
        self._thread.start()

    @property
    def base_url(self) -> str:
        host, port = self._server.server_address
        return f"http://{host}:{port}"

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=2)


class DummyProvider(SeoProvider):
    """Minimal provider used to test the registry and service."""

    name = "dummy"

    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.urls = []

    async def submit_urls(
        self,
        urls,
        *,
        action: SeoAction = SeoAction.URL_UPDATED,
    ) -> SeoResult:
        if self.fail:
            raise RuntimeError("dummy failure")
        self.urls.extend(urls)
        return self.result(
            success=True, submitted=len(urls), message="dummy ok"
        )


class TestBase(unittest.TestCase):
    def test_normalize_urls_deduplicates_and_strips(self):
        urls = HttpSeoProvider.normalize_urls(
            [
                " https://example.com/a ",
                "https://example.com/a",
                "https://example.com/b",
            ]
        )
        self.assertEqual(
            urls, ["https://example.com/a", "https://example.com/b"]
        )

    def test_normalize_urls_rejects_invalid(self):
        with self.assertRaises(SeoError):
            HttpSeoProvider.normalize_urls(["ftp://example.com/a"])
        with self.assertRaises(SeoError):
            HttpSeoProvider.normalize_urls(["/relative/path"])

    def test_normalize_urls_rejects_empty(self):
        with self.assertRaises(SeoError):
            HttpSeoProvider.normalize_urls([])

    def test_result_and_batch_result(self):
        batch = SeoBatchResult(
            results=[
                SeoResult(provider="a", success=True, submitted=2),
                SeoResult(provider="b", success=False, failed=1),
            ]
        )
        self.assertFalse(batch.success)
        self.assertEqual(batch.submitted, 2)
        self.assertEqual(batch.failed, 1)
        self.assertTrue(batch.by_provider("A").success)
        self.assertIsNone(batch.by_provider("c"))
        self.assertFalse(SeoResult(provider="a", success=False).ok)

    def test_default_ping_sitemap_unsupported(self):
        provider = DummyProvider()

        async def run():
            return await provider.ping_sitemap("https://example.com/sitemap.xml")

        with self.assertRaises(UnsupportedOperation):
            asyncio.run(run())

    def test_default_client_uses_snowland_http(self):
        class ConcreteProvider(HttpSeoProvider):
            name = "concrete"

            async def submit_urls(self, urls, *, action=SeoAction.URL_UPDATED):
                return self.result(success=True, submitted=len(urls))

        provider = ConcreteProvider(backend="stdlib")
        self.assertIsInstance(provider.client, HttpClient)
        self.assertEqual(provider.client.backend.scheme, "sync")

    def test_rate_limit_config_is_forwarded(self):
        class ConcreteProvider(HttpSeoProvider):
            name = "concrete"

            async def submit_urls(self, urls, *, action=SeoAction.URL_UPDATED):
                return self.result(success=True, submitted=len(urls))

        provider = ConcreteProvider(
            backend="stdlib",
            rate_limit=RateLimitConfig(max_rate=5, burst=2),
        )
        self.assertTrue(provider.client.limiter.enabled)


class TestConfig(unittest.TestCase):
    def test_google_token_string_and_callable(self):
        self.assertEqual(GoogleConfig("abc").resolve_token(), "abc")
        self.assertEqual(GoogleConfig(lambda: "fresh").resolve_token(), "fresh")
        with self.assertRaises(SeoConfigError):
            GoogleConfig("").resolve_token()
        with self.assertRaises(SeoConfigError):
            GoogleConfig(lambda: "  ").resolve_token()

    def test_baidu_config_validation(self):
        cfg = BaiduConfig(site="https://example.com/", token=" tok ")
        self.assertEqual(cfg.site, "https://example.com")
        self.assertEqual(cfg.token, "tok")
        with self.assertRaises(SeoConfigError):
            BaiduConfig(site="example.com", token="tok")
        with self.assertRaises(SeoConfigError):
            BaiduConfig(site="https://example.com", token="")

    def test_sogou_config_validation(self):
        with self.assertRaises(SeoConfigError):
            SogouConfig(site="not-a-url")
        self.assertEqual(SogouConfig("https://example.com").token, "")


class TestGoogleProvider(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.server = _RecordingServer()
        self.client = HttpClient(backend="stdlib")
        self.provider = GoogleSeoProvider(
            GoogleConfig(
                access_token=lambda: "secret",
                api_base=self.server.base_url,
            ),
            client=self.client,
        )

    def tearDown(self):
        self.client.close()
        self.server.stop()

    async def test_submit_publishes_each_url_with_bearer_token(self):
        urls = ["https://example.com/a", "https://example.com/b"]
        result = await self.provider.submit_urls(
            urls, action=SeoAction.URL_DELETED
        )
        self.assertTrue(result.success)
        self.assertEqual(result.submitted, 2)
        self.assertEqual(result.failed, 0)
        self.assertEqual(result.provider, "google")
        self.assertEqual(len(self.server.requests), 2)
        first = self.server.requests[0]
        self.assertEqual(first["method"], "POST")
        self.assertEqual(first["path"], "/urlNotifications:publish")
        self.assertEqual(first["headers"]["Authorization"], "Bearer secret")
        body = json.loads(first["body"])
        self.assertEqual(body["url"], urls[0])
        self.assertEqual(body["type"], "URL_DELETED")

    async def test_http_error_is_reported(self):
        self.server.responder = lambda req: (403, '{"error": "forbidden"}')
        result = await self.provider.submit_urls(["https://example.com/a"])
        self.assertFalse(result.success)
        self.assertEqual(result.submitted, 0)
        self.assertEqual(result.failed, 1)
        self.assertIn("403", result.message)

    async def test_transport_error_is_reported(self):
        self.server.stop()
        result = await self.provider.submit_urls(["https://example.com/a"])
        self.assertFalse(result.success)
        self.assertEqual(result.failed, 1)

    async def test_invalid_token_is_reported(self):
        provider = GoogleSeoProvider(
            GoogleConfig("", api_base=self.server.base_url),
            client=self.client,
        )
        result = await provider.submit_urls(["https://example.com/a"])
        self.assertFalse(result.success)
        self.assertEqual(result.failed, 1)

    async def test_ping_sitemap_unsupported(self):
        with self.assertRaises(UnsupportedOperation):
            await self.provider.ping_sitemap("https://example.com/sitemap.xml")


class TestBaiduProvider(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.server = _RecordingServer()
        self.client = HttpClient(backend="stdlib")
        self.provider = BaiduSeoProvider(
            BaiduConfig(
                site="https://example.com",
                token="tk",
                api_base=self.server.base_url,
            ),
            client=self.client,
        )

    def tearDown(self):
        self.client.close()
        self.server.stop()

    async def test_submit_uses_newline_body_and_site_token_query(self):
        self.server.responder = lambda req: (
            200,
            '{"success": 2, "remain": 98}',
        )
        result = await self.provider.submit_urls(
            ["https://example.com/a", "https://example.com/b"]
        )
        self.assertTrue(result.success)
        self.assertEqual(result.submitted, 2)
        self.assertEqual(result.failed, 0)
        call = self.server.requests[0]
        self.assertEqual(call["method"], "POST")
        self.assertIn("site=https%3A%2F%2Fexample.com", call["path"])
        self.assertIn("token=tk", call["path"])
        self.assertEqual(
            call["body"], "https://example.com/a\nhttps://example.com/b"
        )
        self.assertEqual(call["headers"]["Content-Type"], "text/plain")

    async def test_partial_success_and_errors(self):
        self.server.responder = lambda req: (
            200,
            '{"success": 1, "error": [{"msg": "invalid url"}]}',
        )
        result = await self.provider.submit_urls(
            ["https://example.com/a", "https://example.com/b"]
        )
        self.assertFalse(result.success)
        self.assertEqual(result.submitted, 1)
        self.assertEqual(result.failed, 1)
        self.assertIn("invalid url", result.message)

    async def test_http_error_and_delete_unsupported(self):
        self.server.responder = lambda req: (401, '{"error": 1}')
        result = await self.provider.submit_urls(["https://example.com/a"])
        self.assertFalse(result.success)
        self.assertEqual(result.failed, 1)
        with self.assertRaises(UnsupportedOperation):
            await self.provider.submit_urls(
                ["https://example.com/a"], action=SeoAction.URL_DELETED
            )

    async def test_ping_sitemap_uses_type_sitemap(self):
        self.server.responder = lambda req: (200, '{"success": 1}')
        result = await self.provider.ping_sitemap(
            "https://example.com/sitemap.xml"
        )
        self.assertTrue(result.success)
        self.assertEqual(result.submitted, 1)
        self.assertIn("type=sitemap", self.server.requests[0]["path"])
        self.assertEqual(
            self.server.requests[0]["body"],
            "https://example.com/sitemap.xml",
        )


class TestSogouProvider(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.server = _RecordingServer()
        self.client = HttpClient(backend="stdlib")
        self.provider = SogouSeoProvider(
            SogouConfig(
                site="https://example.com",
                token="sg",
                api_base=self.server.base_url,
                ping_url=f"{self.server.base_url}/ping",
            ),
            client=self.client,
        )

    def tearDown(self):
        self.client.close()
        self.server.stop()

    async def test_submit_sends_json_payload(self):
        result = await self.provider.submit_urls(["https://example.com/a"])
        self.assertTrue(result.success)
        self.assertEqual(result.submitted, 1)
        call = self.server.requests[0]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["path"], "/api/open/url/push")
        payload = json.loads(call["body"])
        self.assertEqual(payload["site"], "https://example.com")
        self.assertEqual(payload["urls"], ["https://example.com/a"])
        self.assertEqual(payload["token"], "sg")

    async def test_ping_sitemap_encodes_url(self):
        result = await self.provider.ping_sitemap(
            "https://example.com/sitemap.xml"
        )
        self.assertTrue(result.success)
        call = self.server.requests[0]
        self.assertEqual(call["method"], "GET")
        self.assertTrue(call["path"].startswith("/ping?"))
        self.assertIn("url=https%3A%2F%2Fexample.com%2Fsitemap.xml", call["path"])

    async def test_disabled_ping_and_delete_unsupported(self):
        provider = SogouSeoProvider(
            SogouConfig("https://example.com", ping_url=""),
            client=self.client,
        )
        with self.assertRaises(UnsupportedOperation):
            await provider.ping_sitemap("https://example.com/sitemap.xml")
        with self.assertRaises(UnsupportedOperation):
            await provider.submit_urls(
                ["https://example.com/a"], action=SeoAction.URL_DELETED
            )

    async def test_transport_error_is_reported(self):
        self.server.stop()
        result = await self.provider.submit_urls(["https://example.com/a"])
        self.assertFalse(result.success)
        self.assertEqual(result.failed, 1)
        self.assertIn("failed", result.message)


HTTPX_AVAILABLE = importlib.util.find_spec("httpx") is not None


@unittest.skipUnless(HTTPX_AVAILABLE, "httpx is an optional backend")
class TestAsyncBackend(unittest.IsolatedAsyncioTestCase):
    async def test_httpx_backend_submits_via_async_path(self):
        # httpx honours system proxy settings via trust_env=True; ensure the
        # local test server is bypassed even on hosts with a system proxy.
        no_proxy = {
            "NO_PROXY": "127.0.0.1,localhost",
            "no_proxy": "127.0.0.1,localhost",
        }
        with mock.patch.dict(os.environ, no_proxy):
            server = _RecordingServer()
            provider = BaiduSeoProvider(
                BaiduConfig(
                    site="https://example.com",
                    token="tk",
                    api_base=server.base_url,
                ),
                backend="httpx",
            )
            try:
                self.assertEqual(provider.client.backend.scheme, "both")
                result = await provider.submit_urls(["https://example.com/a"])
                self.assertTrue(result.success)
                self.assertEqual(result.submitted, 1)
                self.assertEqual(len(server.requests), 1)
            finally:
                await provider.close()
                server.stop()


class TestCollectUrlsFromApp(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.app = FastAPI()

        @self.app.get("/")
        def index():
            return {}

        @self.app.get("/about")
        def about():
            return {}

        @self.app.get("/about/")
        def about_slash():
            return {}

        @self.app.get("/items/{item_id}")
        def item(item_id: int):
            return {}

        @self.app.post("/submit")
        def submit():
            return {}

        @self.app.get("/health", include_in_schema=False)
        def health():
            return {}

    def test_extracts_static_get_urls_and_deduplicates(self):
        urls = collect_urls_from_app(self.app, "https://example.com/")
        self.assertEqual(
            urls, ["https://example.com/", "https://example.com/about"]
        )

    def test_excludes_docs_paths_by_default(self):
        urls = collect_urls_from_app(self.app, "https://example.com")
        for url in urls:
            self.assertNotIn("/docs", url)
            self.assertNotIn("/openapi.json", url)
            self.assertNotIn("/redoc", url)

    def test_custom_methods_and_exclude_paths(self):
        urls = collect_urls_from_app(
            self.app,
            "https://example.com",
            methods=["GET", "POST"],
            exclude_paths=["/health"],
            include_in_schema=False,
        )
        self.assertIn("https://example.com/submit", urls)
        self.assertIn("https://example.com/about", urls)
        self.assertNotIn("https://example.com/health", urls)
        self.assertNotIn("https://example.com/items", urls)

    def test_invalid_base_url_raises(self):
        with self.assertRaises(ValueError):
            collect_urls_from_app(self.app, "example.com")

    async def test_feeds_directly_into_seo_service(self):
        urls = collect_urls_from_app(self.app, "https://example.com")
        provider = DummyProvider()
        service = SeoService(providers={"dummy": provider})
        result = await service.submit(urls)
        self.assertTrue(result.success)
        self.assertEqual(result.submitted, len(urls))
        self.assertEqual(provider.urls, urls)

    def test_single_router_and_router_list(self):
        seo_router = APIRouter()

        @seo_router.get("/blog")
        def blog():
            return {}

        @seo_router.get("/news")
        def news():
            return {}

        admin_router = APIRouter()

        @admin_router.get("/admin")
        def admin():
            return {}

        self.assertEqual(
            collect_urls_from_routers(seo_router, "https://example.com"),
            ["https://example.com/blog", "https://example.com/news"],
        )
        self.assertEqual(
            collect_urls_from_routers(
                [seo_router, admin_router], "https://example.com"
            ),
            [
                "https://example.com/blog",
                "https://example.com/news",
                "https://example.com/admin",
            ],
        )
        # Non-SEO router left out -> its URLs are not collected.
        only_seo = collect_urls_from_routers(
            [seo_router], "https://example.com"
        )
        self.assertNotIn("https://example.com/admin", only_seo)

    def test_alias_equals_router_function(self):
        self.assertIs(collect_urls_from_app, collect_urls_from_routers)


class TestRegistry(unittest.TestCase):
    def test_register_and_shared_instance(self):
        local = SeoRegistry()
        local.register("Dummy", lambda: DummyProvider())
        self.assertIs(local.get("dummy"), local.get("DUMMY"))
        self.assertEqual(local.names(), ["dummy"])
        with self.assertRaises(KeyError):
            local.get("missing")

    def test_global_registry_helpers(self):
        register_seo("__test_dummy__", lambda: DummyProvider())
        try:
            self.assertIsInstance(get_seo("__test_dummy__"), DummyProvider)
            self.assertIs(get_seo("__test_dummy__"), get_seo("__test_dummy__"))
            self.assertIn("__test_dummy__", registry.names())
        finally:
            registry._factories.pop("__test_dummy__", None)
            registry._instances.pop("__test_dummy__", None)


class TestSeoService(unittest.IsolatedAsyncioTestCase):
    async def test_submit_broadcasts_to_all_providers(self):
        google = DummyProvider()
        baidu = DummyProvider()
        service = SeoService(providers={"google": google, "baidu": baidu})
        result = await service.submit(["https://example.com/a"])
        self.assertTrue(result.success)
        self.assertEqual(result.submitted, 2)
        self.assertEqual(google.urls, ["https://example.com/a"])
        self.assertEqual(baidu.urls, ["https://example.com/a"])
        self.assertEqual(service.provider_names(), ["baidu", "google"])

    async def test_submit_with_selected_providers(self):
        google = DummyProvider()
        baidu = DummyProvider()
        service = SeoService(providers={"google": google, "baidu": baidu})
        result = await service.submit(
            ["https://example.com/a"], providers=["google"]
        )
        self.assertEqual(len(result.results), 1)
        self.assertEqual(google.urls, ["https://example.com/a"])
        self.assertEqual(baidu.urls, [])
        with self.assertRaises(SeoConfigError):
            await service.submit(
                ["https://example.com/a"], providers=["bing"]
            )

    async def test_submit_to_single_provider(self):
        service = SeoService(providers={"dummy": DummyProvider()})
        result = await service.submit_to("dummy", ["https://example.com/a"])
        self.assertTrue(result.success)
        self.assertEqual(result.provider, "dummy")

    async def test_provider_failure_does_not_block_others(self):
        service = SeoService(
            providers={
                "bad": DummyProvider(fail=True),
                "good": DummyProvider(),
            }
        )
        result = await service.submit(["https://example.com/a"])
        self.assertFalse(result.success)
        self.assertEqual(result.by_provider("good").submitted, 1)
        self.assertFalse(result.by_provider("bad").success)
        self.assertIn("dummy failure", result.by_provider("bad").message)

    async def test_unsupported_operation_is_converted_to_result(self):
        provider = GoogleSeoProvider(
            GoogleConfig("secret"), client=HttpClient(backend="stdlib")
        )
        try:
            service = SeoService(providers={"google": provider})
            result = await service.ping_sitemap(
                "https://example.com/sitemap.xml"
            )
            self.assertFalse(result.success)
            self.assertIn("deprecated", result.by_provider("google").message)
        finally:
            await provider.close()

    async def test_empty_service_raises(self):
        with self.assertRaises(SeoConfigError):
            SeoService(providers={})

    async def test_resolve_providers_from_registry(self):
        register_seo("__service_dummy__", lambda: DummyProvider())
        try:
            service = SeoService(provider_names=["__service_dummy__"])
            result = await service.submit(["https://example.com/a"])
            self.assertTrue(result.success)
        finally:
            registry._factories.pop("__service_dummy__", None)
            registry._instances.pop("__service_dummy__", None)


if __name__ == "__main__":
    unittest.main()
