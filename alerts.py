"""Email alerts for price drops.

Settings are read from a gitignored JSON file (config.ALERT_CONFIG_FILE).
Copy ``alert_config.example.json`` -> ``alert_config.json`` and fill it in.

For Gmail: enable 2-Step Verification and create an *App Password*
(https://myaccount.google.com/apppasswords) — use that as "password".
"""
from __future__ import annotations

import json
import os
import smtplib
import ssl
from email.message import EmailMessage

import config


def load_config() -> dict | None:
    """Return the alert config dict, or None if it doesn't exist."""
    if not os.path.exists(config.ALERT_CONFIG_FILE):
        return None
    with open(config.ALERT_CONFIG_FILE, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _fmt(value) -> str:
    """Format a Decimal/number as a whole-taka string."""
    return f"৳{float(value):.0f}"


def _build_message(cfg: dict, drops: list[dict], subject: str) -> EmailMessage:
    rows_text = []
    rows_html = []
    for d in sorted(drops, key=lambda x: x["pct"], reverse=True):
        unit = f" ({d['unit']})" if d.get("unit") else ""
        line = (f"{d['name']}{unit}: {_fmt(d['prev_price'])} -> {_fmt(d['new_price'])} "
                f"(-{d['pct']:.1f}%)")
        rows_text.append(line)
        link = d.get("product_url") or "#"
        rows_html.append(
            f"<tr>"
            f"<td style='padding:6px 10px'><a href='{link}'>{d['name']}</a>{unit}</td>"
            f"<td style='padding:6px 10px;color:#64748b'>{_fmt(d['prev_price'])}</td>"
            f"<td style='padding:6px 10px;font-weight:700'>{_fmt(d['new_price'])}</td>"
            f"<td style='padding:6px 10px;color:#16a34a;font-weight:700'>-{d['pct']:.1f}%</td>"
            f"</tr>"
        )

    text = "Chaldal price drops:\n\n" + "\n".join(rows_text)
    html = (
        "<div style='font-family:Segoe UI,sans-serif'>"
        "<h2>🛒 Chaldal price drops</h2>"
        "<table style='border-collapse:collapse;font-size:14px'>"
        "<tr style='text-align:left;color:#64748b'>"
        "<th style='padding:6px 10px'>Product</th><th style='padding:6px 10px'>Was</th>"
        "<th style='padding:6px 10px'>Now</th><th style='padding:6px 10px'>Drop</th></tr>"
        + "".join(rows_html) +
        "</table></div>"
    )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.get("from_addr", cfg["username"])
    to_addrs = cfg["to_addrs"]
    msg["To"] = ", ".join(to_addrs) if isinstance(to_addrs, list) else to_addrs
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    return msg


def _send(cfg: dict, msg: EmailMessage) -> None:
    host = cfg["smtp_host"]
    port = int(cfg.get("smtp_port", 587))
    user = cfg["username"]
    pwd = cfg["password"]

    if port == 465:  # implicit SSL
        with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context()) as s:
            s.login(user, pwd)
            s.send_message(msg)
    else:            # STARTTLS (587)
        with smtplib.SMTP(host, port) as s:
            s.starttls(context=ssl.create_default_context())
            s.login(user, pwd)
            s.send_message(msg)


def send_drop_alert(drops: list[dict]) -> int:
    """Email a price-drop alert. Returns the number of drops emailed (0 = none).

    Respects ``enabled`` and ``min_drop_pct`` in the config. Silently returns 0
    when alerts are not configured/enabled or no drop meets the threshold.
    """
    cfg = load_config()
    if not cfg or not cfg.get("enabled", False):
        return 0

    threshold = float(cfg.get("min_drop_pct", 0))
    qualifying = [d for d in drops if d["pct"] >= threshold]
    if not qualifying:
        return 0

    subject = f"🛒 {len(qualifying)} Chaldal price drop(s)"
    msg = _build_message(cfg, qualifying, subject)
    _send(cfg, msg)
    return len(qualifying)


def send_test_email() -> bool:
    """Send a dummy alert to verify SMTP settings. Returns True on success."""
    cfg = load_config()
    if not cfg:
        raise FileNotFoundError(
            f"No alert config found. Copy alert_config.example.json to "
            f"{config.ALERT_CONFIG_FILE} and fill it in."
        )
    sample = [{
        "name": "Test Product", "unit": "1 kg", "keyword": "test",
        "prev_price": 100, "new_price": 80, "delta": -20, "pct": 20.0,
        "product_url": config.SITE_BASE,
    }]
    msg = _build_message(cfg, sample, "🛒 Chaldal price tracker — test email")
    _send(cfg, msg)
    return True
