"""Walk through paginated CMPA listings without losing the pages after one that fails."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterator

import httpx

# Isolated pages time out often; this many in a row means the site is down.
MAX_CONSECUTIVE_FAILURES = 3


def following_page(url: str) -> str:
    """Return the URL of the page after ``url``, by number."""
    parsed = httpx.URL(url)
    page = int(parsed.params.get("page") or 1)
    return str(parsed.copy_set_param("page", str(page + 1)))


class ListingPager:
    """Yield listing URLs, skipping pages that fail and trying them once more at the end.

    For each URL the caller must call ``read`` (with the next page, or ``None`` to stop)
    or ``failed``. Pages that could not be read either time stay in ``unread``.
    """

    def __init__(self, first_url: str) -> None:
        self.unread: list[str] = []
        self._next: str | None = first_url
        self._visited: set[str] = set()
        self._postponed: deque[str] = deque()
        self._consecutive_failures = 0
        self._current = first_url
        self._retrying = False

    def __iter__(self) -> Iterator[str]:
        while self._next is not None and self._next not in self._visited:
            self._current = self._next
            self._visited.add(self._current)
            yield self._current
        self._retrying = True
        while self._postponed:
            self._current = self._postponed.popleft()
            yield self._current

    def read(self, next_url: str | None) -> None:
        """Report that the current page was read and which page comes after it."""
        if self._retrying:
            return
        self._consecutive_failures = 0
        self._next = next_url

    def failed(self) -> None:
        """Report that the current page could not be read."""
        if self._retrying:
            self.unread.append(self._current)
            return
        self._postponed.append(self._current)
        self._consecutive_failures += 1
        if self._consecutive_failures < MAX_CONSECUTIVE_FAILURES:
            self._next = following_page(self._current)
            return
        self._next = None
        self.unread.extend(self._postponed)
        self._postponed.clear()
