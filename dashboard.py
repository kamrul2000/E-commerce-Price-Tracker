"""Small Flask dashboard for the Chaldal price tracker.

Run:
    python dashboard.py
Then open http://127.0.0.1:5000

Shows: headline stats, latest prices (filterable by keyword), recent price
changes, and a per-product price-history chart (Chart.js).
"""
from __future__ import annotations

from flask import Flask, jsonify, render_template, request

from database import db

app = Flask(__name__)


@app.route("/")
def index():
    keyword = request.args.get("keyword") or None
    summary = db.get_summary()
    keywords = db.get_keywords()
    products = db.get_latest_prices(keyword)
    changes = db.get_price_changes()[:25]
    return render_template(
        "index.html",
        summary=summary,
        keywords=keywords,
        selected=keyword or "",
        products=products,
        changes=changes,
    )


@app.route("/api/history")
def api_history():
    """Price time-series for one product, as JSON for Chart.js."""
    product_id = request.args.get("product_id", type=int)
    if not product_id:
        return jsonify({"error": "product_id required"}), 400
    rows = db.get_product_history(product_id)
    return jsonify(
        labels=[r["ScrapedAt"].strftime("%Y-%m-%d %H:%M") for r in rows],
        prices=[float(r["Price"]) if r["Price"] is not None else None for r in rows],
    )


if __name__ == "__main__":
    app.run(debug=True)
