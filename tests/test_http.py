"""Tests for polite HTTP client (rate limit, retry, cache, robots.txt, headers)."""

from pathlib import Path

import httpx
import pytest
from tenacity import wait_none

from cmpa.http import DEFAULT_ACCEPT_HEADER, HttpClient, RobotsDisallowedError, is_from_cache


class FakeClock:
    """Deterministic monotonic clock + sleep collector for rate-limit tests."""

    def __init__(self) -> None:
        self.now = 100.0
        self.sleeps: list[float] = []

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def test_http_client_headers_robots_and_rate_limit(tmp_path: Path) -> None:
    """Client sends User-Agent/Accept, checks robots.txt once per origin, and rate-limits."""
    clock = FakeClock()
    seen_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /remuneracoes\n")
        return httpx.Response(200, text="ok")

    client = HttpClient(
        user_agent="camara-poa-dados/0.1 (+test)",
        rate_limit_rps=1.0,
        http_cache=False,
        transport=httpx.MockTransport(handler),
        retry_wait=wait_none(),
        clock=clock.time,
        sleep=clock.sleep,
    )

    with client:
        r1 = client.get("https://example.org/vereadores")
        r2 = client.get("https://example.org/vereadores/1")
        with pytest.raises(RobotsDisallowedError):
            client.get("https://example.org/remuneracoes")

    assert r1.text == "ok"
    assert r2.text == "ok"
    # robots.txt fetched only once for example.org + 2 allowed pages = 3 requests
    assert [r.url.path for r in seen_requests] == ["/robots.txt", "/vereadores", "/vereadores/1"]
    assert seen_requests[1].headers["User-Agent"] == "camara-poa-dados/0.1 (+test)"
    assert seen_requests[1].headers["Accept"] == DEFAULT_ACCEPT_HEADER
    # First request has 0 sleep, second and third sleep 1.0s each
    assert clock.sleeps == [1.0, 1.0]


def test_http_client_allows_404_robots_and_retries_transient_errors() -> None:
    """404 on robots.txt allows all; 500/429/ConnectError retry up to 3 attempts."""
    clock = FakeClock()
    attempts: dict[str, int] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        attempts[path] = attempts.get(path, 0) + 1
        if path == "/robots.txt":
            return httpx.Response(404)
        if path == "/flaky-500":
            if attempts[path] < 3:
                return httpx.Response(503, text="busy")
            return httpx.Response(200, text="recovered-503")
        if path == "/flaky-429":
            if attempts[path] == 1:
                return httpx.Response(429, text="slow down")
            return httpx.Response(200, text="recovered-429")
        if path == "/flaky-net":
            if attempts[path] == 1:
                raise httpx.ConnectError("reset", request=request)
            return httpx.Response(200, text="recovered-net")
        if path == "/not-found":
            return httpx.Response(404, text="missing")
        return httpx.Response(200, text="ok")

    client = HttpClient(
        user_agent="cmpa-test",
        rate_limit_rps=100.0,
        http_cache=False,
        transport=httpx.MockTransport(handler),
        retry_wait=wait_none(),
        clock=clock.time,
        sleep=clock.sleep,
    )

    with client:
        assert client.get("https://api.example.org/flaky-500").text == "recovered-503"
        assert client.get("https://api.example.org/flaky-429").text == "recovered-429"
        assert client.get("https://api.example.org/flaky-net").text == "recovered-net"
        with pytest.raises(httpx.HTTPStatusError):
            client.get("https://api.example.org/not-found")

    assert attempts["/flaky-500"] == 3
    assert attempts["/flaky-429"] == 2
    assert attempts["/flaky-net"] == 2
    # 404 is not retried
    assert attempts["/not-found"] == 1


def test_http_client_hishel_cache_hits_skip_upstream(tmp_path: Path) -> None:
    """When hishel cache is enabled, repeated GETs hit SQLite cache without hitting upstream."""
    clock = FakeClock()
    upstream_calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        upstream_calls.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, text="cached-body")

    cache_db = tmp_path / "cache.sqlite3"
    client = HttpClient(
        user_agent="cmpa-test",
        rate_limit_rps=1.0,
        http_cache=True,
        cache_path=cache_db,
        transport=httpx.MockTransport(handler),
        retry_wait=wait_none(),
        clock=clock.time,
        sleep=clock.sleep,
    )

    with client:
        first = client.get("https://example.org/vereadores")
        second = client.get("https://example.org/vereadores")

    assert first.text == "cached-body"
    assert second.text == "cached-body"
    assert is_from_cache(first) is False
    assert is_from_cache(second) is True
    assert upstream_calls == ["/robots.txt", "/vereadores"]
    assert clock.sleeps == [1.0]
