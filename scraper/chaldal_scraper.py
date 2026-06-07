"""Fetch Chaldal search pages and return parsed products."""
from __future__ import annotations

import time
from urllib.parse import quote

import requests

import config
from .parser import Product, parse_products


def fetch_search_html(keyword: str) -> str:
    """GET the Chaldal search page for ``keyword`` with retry/backoff."""
    url = config.SEARCH_URL.format(keyword=quote(keyword))
    last_err: Exception | None = None

    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            resp = requests.get(
                url,
                headers=config.REQUEST_HEADERS,
                timeout=config.REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            return resp.text
        except requests.RequestException as err:  # network / HTTP errors
            last_err = err
            if attempt < config.MAX_RETRIES:
                time.sleep(config.RETRY_BACKOFF * attempt)

    raise RuntimeError(
        f"Failed to fetch Chaldal search for '{keyword}' "
        f"after {config.MAX_RETRIES} attempts: {last_err}"
    )


def scrape_keyword(keyword: str) -> list[Product]:
    """Fetch + parse a single keyword into Product records."""
    html = fetch_search_html(keyword)
    return parse_products(html, keyword)
