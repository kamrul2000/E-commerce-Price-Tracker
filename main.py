"""E-Commerce Price Tracker — CLI entry point.

Flow:  search keyword -> scrape products -> save CSV -> save SQL Server
       -> append price history -> write price-change report.

Examples:
    python main.py --init-db
    python main.py --keyword milk --keyword rice
    python main.py                       # uses DEFAULT_KEYWORDS
    python main.py --loop                # re-run every SCRAPE_INTERVAL_HOURS
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from datetime import datetime, timezone

import config
import alerts
from scraper import scrape_keyword
from scraper.parser import CSV_FIELDS
from database import db


# Make ৳ and other non-ASCII text print safely on Windows consoles.
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass


def _log(msg: str) -> None:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{stamp}] {msg}", flush=True)


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def export_csv(products: list, keyword: str) -> str:
    """Write products for one keyword to data/chaldal_<kw>_<stamp>.csv."""
    os.makedirs(config.DATA_DIR, exist_ok=True)
    safe_kw = "".join(c if c.isalnum() else "_" for c in keyword)
    path = os.path.join(config.DATA_DIR, f"chaldal_{safe_kw}_{_timestamp()}.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for p in products:
            writer.writerow(p.as_csv_row())
    return path


def write_report() -> str | None:
    """Write a price-change report from vw_PriceChanges. Returns path or None."""
    changes = db.get_price_changes()
    if not changes:
        _log("No price changes recorded yet (need at least two scrapes).")
        return None

    os.makedirs(config.REPORTS_DIR, exist_ok=True)
    path = os.path.join(config.REPORTS_DIR, f"price_changes_{_timestamp()}.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(changes[0].keys()))
        writer.writeheader()
        writer.writerows(changes)
    _log(f"Price-change report: {len(changes)} change(s) -> {path}")
    return path


def run_once(keywords: list[str], send_alerts: bool = True) -> None:
    """Scrape every keyword, export CSV, persist to SQL Server, then report."""
    total = 0
    all_drops: list[dict] = []
    for keyword in keywords:
        try:
            products = scrape_keyword(keyword)
        except Exception as err:
            _log(f"ERROR scraping '{keyword}': {err}")
            continue

        if not products:
            _log(f"'{keyword}': no products found.")
            continue

        csv_path = export_csv(products, keyword)
        saved, drops = db.save_products(products)
        total += saved
        all_drops.extend(drops)
        _log(f"'{keyword}': {len(products)} products -> CSV {os.path.basename(csv_path)}, "
             f"{saved} saved to DB"
             + (f", {len(drops)} price drop(s)." if drops else "."))

    _log(f"Run complete. {total} price rows saved across {len(keywords)} keyword(s).")
    write_report()

    if all_drops:
        _log(f"Detected {len(all_drops)} price drop(s) this run.")
        if send_alerts:
            try:
                sent = alerts.send_drop_alert(all_drops)
                if sent:
                    _log(f"Email alert sent for {sent} price drop(s).")
                else:
                    _log("Email alerts not configured/enabled (skipped). "
                         "See alert_config.example.json.")
            except Exception as err:
                _log(f"ERROR sending email alert: {err}")


def loop(keywords: list[str], send_alerts: bool = True) -> None:
    """Run immediately, then re-run every SCRAPE_INTERVAL_HOURS using schedule."""
    import schedule

    _log(f"Loop mode: scraping every {config.SCRAPE_INTERVAL_HOURS}h. Ctrl-C to stop.")
    run_once(keywords, send_alerts=send_alerts)
    schedule.every(config.SCRAPE_INTERVAL_HOURS).hours.do(
        run_once, keywords=keywords, send_alerts=send_alerts)
    try:
        while True:
            schedule.run_pending()
            time.sleep(30)
    except KeyboardInterrupt:
        _log("Loop stopped.")


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Chaldal price tracker.")
    ap.add_argument("--keyword", "-k", action="append", dest="keywords",
                    help="Search keyword (repeatable). Defaults to config.DEFAULT_KEYWORDS.")
    ap.add_argument("--init-db", action="store_true",
                    help="Create the PriceTracker database + schema, then exit.")
    ap.add_argument("--loop", action="store_true",
                    help=f"Re-run every {config.SCRAPE_INTERVAL_HOURS} hours.")
    ap.add_argument("--report-only", action="store_true",
                    help="Skip scraping; just write the price-change report.")
    ap.add_argument("--no-alerts", action="store_true",
                    help="Do not send price-drop email alerts for this run.")
    ap.add_argument("--test-email", action="store_true",
                    help="Send a sample alert to verify SMTP settings, then exit.")
    return ap.parse_args()


def main() -> None:
    args = parse_args()

    if args.test_email:
        _log("Sending test email...")
        alerts.send_test_email()
        _log("Test email sent. Check your inbox.")
        return

    if args.init_db:
        _log("Initialising database + schema...")
        db.init_schema()
        _log(f"Database '{config.DB_NAME}' ready on {config.DB_SERVER}.")
        return

    if args.report_only:
        write_report()
        return

    # Ensure schema exists before any scraping run.
    db.init_schema()

    keywords = args.keywords or config.DEFAULT_KEYWORDS
    send_alerts = not args.no_alerts
    if args.loop:
        loop(keywords, send_alerts=send_alerts)
    else:
        run_once(keywords, send_alerts=send_alerts)


if __name__ == "__main__":
    main()
