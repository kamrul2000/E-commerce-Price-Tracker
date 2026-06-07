"""SQL Server persistence for scraped products (pyodbc, Windows auth)."""
from __future__ import annotations

import re

import pyodbc

import config
from scraper.parser import Product


# --------------------------------------------------------------------------- #
# Connections
# --------------------------------------------------------------------------- #
def get_connection(database: str = config.DB_NAME) -> pyodbc.Connection:
    """Open a connection to the given database (PriceTracker by default)."""
    return pyodbc.connect(config.conn_str(database), autocommit=False)


def ensure_database() -> None:
    """Create the PriceTracker database if it does not already exist."""
    # CREATE DATABASE cannot run inside a multi-statement transaction.
    conn = pyodbc.connect(config.conn_str("master"), autocommit=True)
    try:
        cur = conn.cursor()
        cur.execute(
            "IF DB_ID(?) IS NULL EXEC('CREATE DATABASE [" + config.DB_NAME + "]')",
            config.DB_NAME,
        )
    finally:
        conn.close()


def _split_batches(sql: str) -> list[str]:
    """Split a T-SQL script on GO batch separators."""
    parts = re.split(r"(?im)^\s*GO\s*$", sql)
    return [p.strip() for p in parts if p.strip()]


def init_schema() -> None:
    """Ensure the database exists and apply schema.sql."""
    ensure_database()
    with open(config.SCHEMA_FILE, "r", encoding="utf-8") as fh:
        script = fh.read()

    conn = get_connection()
    try:
        cur = conn.cursor()
        for batch in _split_batches(script):
            cur.execute(batch)
        conn.commit()
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# Writes
# --------------------------------------------------------------------------- #
_UPSERT_SQL = """
MERGE dbo.Products AS tgt
USING (SELECT ? AS Name, ISNULL(?, N'') AS UnitKey) AS src
    ON tgt.Name = src.Name AND tgt.UnitKey = src.UnitKey
WHEN MATCHED THEN
    UPDATE SET Keyword = ?, Unit = ?, ImageUrl = ?, ProductUrl = ?
WHEN NOT MATCHED THEN
    INSERT (Keyword, Name, Unit, ImageUrl, ProductUrl)
    VALUES (?, ?, ?, ?, ?)
OUTPUT inserted.ProductId;
"""

_INSERT_PRICE_SQL = """
INSERT INTO dbo.PriceHistory (ProductId, Price, OldPrice, DeliveryTime, ScrapedAt)
VALUES (?, ?, ?, ?, ?);
"""

_LAST_PRICE_SQL = """
SELECT TOP (1) Price
FROM dbo.PriceHistory
WHERE ProductId = ?
ORDER BY ScrapedAt DESC, PriceId DESC;
"""


def _upsert_product(cur: pyodbc.Cursor, p: Product) -> int:
    cur.execute(
        _UPSERT_SQL,
        p.name, p.unit,                              # USING src
        p.keyword, p.unit, p.image_url, p.product_url,  # UPDATE
        p.keyword, p.name, p.unit, p.image_url, p.product_url,  # INSERT
    )
    row = cur.fetchone()
    return int(row[0])


def _insert_price(cur: pyodbc.Cursor, product_id: int, p: Product) -> None:
    cur.execute(
        _INSERT_PRICE_SQL,
        product_id,
        p.price,
        p.old_price,
        p.delivery_time,
        p.scraped_at.replace(tzinfo=None),  # store as naive UTC
    )


def _last_price(cur: pyodbc.Cursor, product_id: int):
    """Most recent stored price for a product, or None if it's brand new."""
    cur.execute(_LAST_PRICE_SQL, product_id)
    row = cur.fetchone()
    return row[0] if row else None


def save_products(products: list[Product]) -> tuple[int, list[dict]]:
    """Upsert products and append one PriceHistory row each.

    Returns ``(saved_count, drops)`` where ``drops`` is a list of price-drop
    dicts (one per product whose new price is below its previous snapshot).
    """
    if not products:
        return 0, []

    conn = get_connection()
    try:
        cur = conn.cursor()
        saved = 0
        drops: list[dict] = []
        for p in products:
            product_id = _upsert_product(cur, p)

            # Compare against the previous snapshot BEFORE inserting the new one.
            if p.price is not None:
                prev = _last_price(cur, product_id)
                if prev is not None and p.price < prev:
                    drops.append({
                        "name": p.name,
                        "unit": p.unit,
                        "keyword": p.keyword,
                        "prev_price": prev,
                        "new_price": p.price,
                        "delta": p.price - prev,
                        "pct": float((prev - p.price) / prev * 100),
                        "product_url": p.product_url,
                    })

            _insert_price(cur, product_id, p)
            saved += 1
        conn.commit()
        return saved, drops
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# Reads (reporting)
# --------------------------------------------------------------------------- #
def get_price_changes() -> list[dict]:
    """Return rows from vw_PriceChanges, newest first."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT Keyword, Name, Unit, PrevPrice, NewPrice, PriceDelta,
                   PrevScrapedAt, ChangedAt
            FROM dbo.vw_PriceChanges
            ORDER BY ChangedAt DESC, Name
            """
        )
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        conn.close()


def get_latest_prices(keyword: str | None = None) -> list[dict]:
    """Return the latest price per product, optionally filtered by keyword."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        sql = """
            SELECT ProductId, Keyword, Name, Unit, Price, OldPrice,
                   DeliveryTime, ScrapedAt, ProductUrl, ImageUrl
            FROM dbo.vw_LatestPrices
        """
        params = []
        if keyword:
            sql += " WHERE Keyword = ?"
            params.append(keyword)
        sql += " ORDER BY Keyword, Name"
        cur.execute(sql, *params)
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        conn.close()


def get_keywords() -> list[str]:
    """Distinct keywords currently in the database."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT DISTINCT Keyword FROM dbo.Products ORDER BY Keyword")
        return [r[0] for r in cur.fetchall()]
    finally:
        conn.close()


def get_product_history(product_id: int) -> list[dict]:
    """Full price time-series for one product (oldest -> newest)."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT ScrapedAt, Price, OldPrice
            FROM dbo.PriceHistory
            WHERE ProductId = ?
            ORDER BY ScrapedAt, PriceId
            """,
            product_id,
        )
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        conn.close()


def get_summary() -> dict:
    """Headline counts for the dashboard."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM dbo.Products")
        products = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM dbo.PriceHistory")
        snapshots = cur.fetchone()[0]
        cur.execute("SELECT MAX(ScrapedAt) FROM dbo.PriceHistory")
        last = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM dbo.vw_PriceChanges")
        changes = cur.fetchone()[0]
        return {
            "products": products,
            "snapshots": snapshots,
            "changes": changes,
            "last_scraped": last,
        }
    finally:
        conn.close()
