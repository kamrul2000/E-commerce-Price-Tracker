"""Central configuration for the Chaldal price tracker."""
from __future__ import annotations

import os

# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
REPORTS_DIR = os.path.join(BASE_DIR, "reports")
SCHEMA_FILE = os.path.join(BASE_DIR, "database", "schema.sql")

# Email-alert settings live in a gitignored JSON file (it holds an SMTP
# password). Copy alert_config.example.json -> alert_config.json and fill it in.
ALERT_CONFIG_FILE = os.path.join(BASE_DIR, "alert_config.json")

# --------------------------------------------------------------------------- #
# SQL Server connection (Windows Authentication / Trusted Connection)
# --------------------------------------------------------------------------- #
DB_SERVER = r"(localdb)\MSSQLLocalDB"
DB_NAME = "PriceTracker"
DB_DRIVER = "ODBC Driver 17 for SQL Server"


def conn_str(database: str = DB_NAME) -> str:
    """Build a pyodbc connection string using Windows Authentication."""
    return (
        f"DRIVER={{{DB_DRIVER}}};"
        f"SERVER={DB_SERVER};"
        f"DATABASE={database};"
        f"Trusted_Connection=yes;"
        f"Encrypt=no;"
    )


# --------------------------------------------------------------------------- #
# Scraper settings
# --------------------------------------------------------------------------- #
SEARCH_URL = "https://chaldal.com/search/{keyword}"
SITE_BASE = "https://chaldal.com"

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

REQUEST_TIMEOUT = 25          # seconds
MAX_RETRIES = 3
RETRY_BACKOFF = 2             # seconds (multiplied by attempt number)

# Default keywords scraped when none are passed on the command line.
DEFAULT_KEYWORDS = ["milk", "rice", "egg", "sugar", "oil"]

# How often the --loop mode (and the scheduled task) re-runs.
SCRAPE_INTERVAL_HOURS = 3
