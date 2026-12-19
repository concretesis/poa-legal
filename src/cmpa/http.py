"""Polite HTTP client with rate limiting, retries, caching, and robots.txt checks."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path
from types import TracebackType
from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx
from hishel import SqliteStorage
from hishel.httpx import CacheTransport
from tenacity import Retrying, retry_if_exception_type, retry_if_result, stop_after_attempt
from tenacity.wait import wait_base, wait_exponential

from cmpa.config import Settings
from cmpa.logging import get_logger

DEFAULT_ACCEPT_HEADER = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"

logger = get_logger(__name__)


class RobotsDisallowedError(Exception):
    """Raised when ``robots.txt`` forbids fetching a target URL."""


class TokenBucket:
    """Simple thread-safe rate limiter enforcing a minimum interval between requests."""

    def __init__(
        self,
        rate_per_second: float = 1.0,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Configure rate limiting at ``rate_per_second`` requests per second."""
        if rate_per_second <= 0:
            raise ValueError("rate_per_second must be positive")
        self._interval = 1.0 / rate_per_second
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._last_request_at: float | None = None

    def acquire(self) -> float:
        """Wait if needed to respect the rate limit and return the sleep duration."""
        with self._lock:
            now = self._clock()
            slept = 0.0
            if self._last_request_at is not None:
                elapsed = now - self._last_request_at
                remaining = self._interval - elapsed
                if remaining > 0:
                    self._sleep(remaining)
                    slept = remaining
                    now = self._clock()
            self._last_request_at = now
            return slept


class _RateLimitTransport(httpx.BaseTransport):
    """HTTPX transport wrapper that enforces rate limiting before sending upstream."""

    def __init__(self, next_transport: httpx.BaseTransport, limiter: TokenBucket) -> None:
        self._next_transport = next_transport
        self._limiter = limiter

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self._limiter.acquire()
        return self._next_transport.handle_request(request)

    def close(self) -> None:
        self._next_transport.close()


def _is_retryable_response(response: httpx.Response) -> bool:
    return response.status_code == 429 or response.status_code >= 500


def is_from_cache(response: httpx.Response) -> bool:
    """Return whether ``response`` was served from the local HTTP cache."""
    caching = response.extensions.get("caching")
    if isinstance(caching, dict):
        return bool(caching.get("from_cache", False))
    return bool(getattr(caching, "from_cache", False))


class HttpClient:
    """Polite HTTP client combining rate limiting, retries, cache, and robots.txt."""

    def __init__(
        self,
        *,
        user_agent: str,
        timeout: float = 30.0,
        rate_limit_rps: float = 1.0,
        http_cache: bool = True,
        cache_path: Path | None = None,
        cache_ttl: float = 3600.0,
        transport: httpx.BaseTransport | None = None,
        retry_wait: wait_base | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Initialize the HTTP client stack."""
        self.user_agent = user_agent
        self._retry_wait = retry_wait or wait_exponential(multiplier=1, min=1, max=10)
        self._robots: dict[str, RobotFileParser] = {}

        base_transport = transport or httpx.HTTPTransport()
        limiter = TokenBucket(rate_limit_rps, clock=clock, sleep=sleep)
        rate_limited = _RateLimitTransport(base_transport, limiter)

        final_transport: httpx.BaseTransport
        if http_cache:
            db_path = cache_path or Path("data/.http_cache.sqlite3")
            db_path.parent.mkdir(parents=True, exist_ok=True)
            storage = SqliteStorage(database_path=db_path, default_ttl=cache_ttl)
            final_transport = CacheTransport(
                next_transport=rate_limited,
                storage=storage,
                rfc=False,
            )
        else:
            final_transport = rate_limited

        self._client = httpx.Client(
            transport=final_transport,
            timeout=timeout,
            follow_redirects=True,
            headers={
                "User-Agent": user_agent,
                "Accept": DEFAULT_ACCEPT_HEADER,
            },
        )

    @classmethod
    def from_settings(cls, settings: Settings, *, bypass_cache: bool = False) -> HttpClient:
        """Create an ``HttpClient`` configured from application ``settings``."""
        use_cache = settings.http_cache and not bypass_cache
        cache_path = settings.data_dir / ".http_cache.sqlite3"
        return cls(
            user_agent=settings.user_agent,
            timeout=settings.http_timeout,
            rate_limit_rps=settings.rate_limit_rps,
            http_cache=use_cache,
            cache_path=cache_path,
        )

    def __enter__(self) -> HttpClient:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying HTTP client and cache storage."""
        self._client.close()

    def _ensure_robots(self, url: str) -> None:
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return
        origin = f"{parsed.scheme}://{parsed.netloc}"
        parser = self._robots.get(origin)
        if parser is None:
            robots_url = f"{origin}/robots.txt"
            parser = RobotFileParser()
            parser.set_url(robots_url)
            response = self.get(robots_url, check_robots=False, raise_for_status=False)
            if response.status_code == 200:
                parser.parse(response.text.splitlines())
            elif 400 <= response.status_code < 500:
                parser.allow_all = True
            else:
                logger.warning(
                    "robots_fetch_error",
                    url=robots_url,
                    status_code=response.status_code,
                )
                parser.disallow_all = True
            self._robots[origin] = parser

        if not parser.can_fetch(self.user_agent, url):
            raise RobotsDisallowedError(f"robots.txt disallows {url}")

    def get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        check_robots: bool = True,
        raise_for_status: bool = True,
    ) -> httpx.Response:
        """Perform an HTTP GET request respecting robots.txt, rate limit, cache, and retries."""
        if check_robots:
            self._ensure_robots(url)

        retrying = Retrying(
            stop=stop_after_attempt(3),
            wait=self._retry_wait,
            retry=(
                retry_if_exception_type(httpx.TransportError)
                | retry_if_result(_is_retryable_response)
            ),
            retry_error_callback=lambda state: state.outcome.result(),  # type: ignore[union-attr]
            reraise=True,
        )

        response: httpx.Response = retrying(self._client.get, url, params=params, headers=headers)
        logger.debug(
            "http_get",
            url=str(response.request.url),
            status_code=response.status_code,
            from_cache=is_from_cache(response),
        )
        if raise_for_status:
            response.raise_for_status()
        return response
