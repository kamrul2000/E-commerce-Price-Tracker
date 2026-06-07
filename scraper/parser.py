"""Parse Chaldal search-result HTML into structured Product records.

Chaldal renders search results server-side. Each product is a
``div.productV2Catalog`` card with this inner structure (verified live):

    .pvName                  -> product name
    .price                   -> current price, e.g. "৳ 60"
    .productV2discountedPrice -> original price (only when on offer)
    .subText                 -> unit + delivery, e.g. "500 ml 1 hr"
    .deliveryTimeText        -> delivery time, e.g. "1 hr"
    img[src]                 -> image URL with the product slug embedded
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Optional
from urllib.parse import urlparse

from bs4 import BeautifulSoup

import config

# "৳ 1,250" / "Tk 60" / "60.00"  ->  capture the numeric part(s)
_PRICE_RE = re.compile(r"[\d][\d,]*\.?\d*")
# Slug lives between "/_mpimage/" and the first "?" in the image URL.
_SLUG_RE = re.compile(r"/_mpimage/([^?]+)")


@dataclass
class Product:
    keyword: str
    name: str
    unit: Optional[str]
    delivery_time: Optional[str]
    price: Optional[Decimal]
    old_price: Optional[Decimal]
    image_url: Optional[str]
    product_url: Optional[str]
    scraped_at: datetime

    def as_csv_row(self) -> dict:
        d = asdict(self)
        d["price"] = "" if self.price is None else f"{self.price}"
        d["old_price"] = "" if self.old_price is None else f"{self.old_price}"
        d["scraped_at"] = self.scraped_at.isoformat()
        return d


CSV_FIELDS = [
    "keyword", "name", "unit", "delivery_time",
    "price", "old_price", "image_url", "product_url", "scraped_at",
]


def _text(node) -> Optional[str]:
    return node.get_text(" ", strip=True) if node else None


def _all_decimals(raw: Optional[str]) -> list[Decimal]:
    """Extract every number from a price string, in order, as Decimals."""
    out: list[Decimal] = []
    if not raw:
        return out
    for token in _PRICE_RE.findall(raw):
        try:
            out.append(Decimal(token.replace(",", "")))
        except InvalidOperation:
            continue
    return out


def _to_decimal(raw: Optional[str]) -> Optional[Decimal]:
    """Extract the first number from a price string -> Decimal."""
    nums = _all_decimals(raw)
    return nums[0] if nums else None


def _extract_prices(card) -> tuple[Optional[Decimal], Optional[Decimal]]:
    """Return (current_price, old_price).

    On a normal card the current price is in ``.price``.  On a discounted card
    the ``.productV2discountedPrice`` wrapper holds two numbers in DOM order:
    the current (selling) price first, then the struck-through original price
    (nested as ``.price``). e.g. "৳ 449 ৳ 480" -> current=449, old=480.
    """
    disc = card.select_one(".productV2discountedPrice")
    if disc:
        nums = _all_decimals(disc.get_text(" ", strip=True))
        current = nums[0] if nums else None
        old = nums[1] if len(nums) > 1 else None
        return current, old
    return _to_decimal(_text(card.select_one(".price"))), None


def _product_url(image_url: Optional[str]) -> Optional[str]:
    """Derive the product page URL from the slug embedded in the image URL."""
    if not image_url:
        return None
    m = _SLUG_RE.search(image_url)
    if not m:
        return None
    return f"{config.SITE_BASE}/{m.group(1)}"


def _unit_only(sub_text: Optional[str], delivery: Optional[str]) -> Optional[str]:
    """`.subText` is "<unit> <delivery>"; strip the delivery suffix off."""
    if not sub_text:
        return None
    unit = sub_text
    if delivery and unit.endswith(delivery):
        unit = unit[: -len(delivery)]
    return unit.strip() or None


def parse_products(html: str, keyword: str) -> list[Product]:
    """Turn a Chaldal search page into a list of Product records."""
    soup = BeautifulSoup(html, "lxml")
    scraped_at = datetime.now(timezone.utc)
    products: list[Product] = []

    for card in soup.select("div.productV2Catalog"):
        name = _text(card.select_one(".pvName"))
        price, old_price = _extract_prices(card)

        # Skip non-product sentinel cards (e.g. the "Loading more…" placeholder).
        if not name or price is None:
            continue

        delivery = _text(card.select_one(".deliveryTimeText"))
        unit = _unit_only(_text(card.select_one(".subText")), delivery)

        img = card.select_one("img")
        image_url = (img.get("src") or img.get("data-src")) if img else None

        products.append(
            Product(
                keyword=keyword,
                name=name,
                unit=unit,
                delivery_time=delivery,
                price=price,
                old_price=old_price,
                image_url=image_url,
                product_url=_product_url(image_url),
                scraped_at=scraped_at,
            )
        )

    return products
