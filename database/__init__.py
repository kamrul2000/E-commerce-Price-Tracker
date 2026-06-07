"""SQL Server persistence package."""
from .db import (
    ensure_database,
    init_schema,
    get_connection,
    save_products,
    get_price_changes,
    get_latest_prices,
    get_keywords,
    get_product_history,
    get_summary,
)

__all__ = [
    "ensure_database",
    "init_schema",
    "get_connection",
    "save_products",
    "get_price_changes",
    "get_latest_prices",
    "get_keywords",
    "get_product_history",
    "get_summary",
]
