"""Tests for the pager shared by the paginated CMPA listings."""

from __future__ import annotations

from cmpa.listing import ListingPager

BASE = "https://example.test/lista"


def _walk(pager: ListingPager, *, last: int, failing: dict[int, int]) -> list[int]:
    """Read pages 1..last; ``failing`` maps a page to how many times it fails."""
    remaining = dict(failing)
    visited = []
    for url in pager:
        page = int(url.partition("page=")[2] or 1)
        visited.append(page)
        if remaining.get(page, 0) > 0:
            remaining[page] -= 1
            pager.failed()
            continue
        pager.read(f"{BASE}?page={page + 1}" if page < last else None)
    return visited


def test_walks_pages_in_order() -> None:
    pager = ListingPager(BASE)
    assert _walk(pager, last=3, failing={}) == [1, 2, 3]
    assert pager.unread == []


def test_failed_page_is_skipped_and_retried_at_the_end() -> None:
    pager = ListingPager(BASE)
    assert _walk(pager, last=4, failing={2: 1}) == [1, 2, 3, 4, 2]
    assert pager.unread == []


def test_page_that_fails_again_is_reported_as_unread() -> None:
    pager = ListingPager(BASE)
    assert _walk(pager, last=3, failing={2: 9}) == [1, 2, 3, 2]
    assert pager.unread == [f"{BASE}?page=2"]


def test_gives_up_when_the_site_is_down() -> None:
    pager = ListingPager(BASE)
    assert _walk(pager, last=50, failing=dict.fromkeys(range(1, 51), 9)) == [1, 2, 3]
    assert len(pager.unread) == 3


def test_isolated_failures_do_not_add_up_to_giving_up() -> None:
    pager = ListingPager(BASE)
    visited = _walk(pager, last=8, failing={2: 1, 4: 1, 6: 1, 8: 1})
    # Page 8 fails, so the walk peeks at page 9 before going back.
    assert visited == [1, 2, 3, 4, 5, 6, 7, 8, 9, 2, 4, 6, 8]
    assert pager.unread == []


def test_skipping_a_page_keeps_the_other_query_parameters() -> None:
    pager = ListingPager(f"{BASE}?filtro=nominais&page=1")
    urls = iter(pager)
    next(urls)
    pager.failed()
    assert next(urls) == f"{BASE}?filtro=nominais&page=2"


def test_stops_when_a_page_links_back_to_one_already_visited() -> None:
    pager = ListingPager(BASE)
    visited = []
    for url in pager:
        visited.append(url)
        pager.read(BASE)
    assert visited == [BASE]
