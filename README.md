# 🛒 E-Commerce Price Tracker (Chaldal → SQL Server)

Track product prices on [Chaldal](https://chaldal.com) over time. Search any
keyword, scrape the product results, export to CSV, store everything in **SQL
Server**, and build a **price-change history** so you can see when prices move.

```
Search keyword → Scrape products → Save CSV → Save to SQL Server → Compare prices → Report
```

## ✨ Features

- 🔍 Search **any** product keyword (e.g. `milk`, `rice`, `egg`)
- 🧺 Collects **name, unit, current price, old/discounted price, delivery time, image, product link**
- 📄 **CSV export** per run (`data/`)
- 🗄️ **SQL Server** storage with full **price history** (one snapshot per scrape)
- 📈 **Price-change report** (detects increases/decreases between runs)
- 📊 **Web dashboard** (Flask + Chart.js): stats, latest prices, price-history charts
- 📧 **Price-drop email alerts** (SMTP/Gmail) when a tracked price falls
- ⏱️ Runs **on a schedule** — built-in loop *or* Windows Task Scheduler (every 3h)
- 🖥️ Uses **Windows Authentication** — no passwords stored

## 🏗️ Project Structure

```
E-commerce Price Tracker/
├── data/                   # CSV exports (gitignored)
├── reports/                # price-change reports (gitignored)
├── screenshots/            # images for this README
├── scraper/
│   ├── chaldal_scraper.py  # fetch search HTML (requests + retry)
│   └── parser.py           # BeautifulSoup → Product records
├── database/
│   ├── db.py               # pyodbc: connect, upsert, history, reports
│   └── schema.sql          # SQL Server tables + views
├── templates/
│   └── index.html          # dashboard UI
├── config.py               # connection string + settings
├── main.py                 # CLI entry point
├── alerts.py               # price-drop email alerts (SMTP)
├── alert_config.example.json  # template -> copy to alert_config.json
├── dashboard.py            # Flask web dashboard
├── run_once.bat            # Task Scheduler entry point
├── schedule_task.ps1       # registers the scheduled task
├── requirements.txt
└── README.md
```

## ⚙️ Requirements

- **Python 3.10+**
- **SQL Server** (this project targets LocalDB: `(localdb)\MSSQLLocalDB`)
- **ODBC Driver 17 for SQL Server** (already on most Windows machines with SQL Server)

> **Different SQL Server?** Edit `DB_SERVER` in [`config.py`](config.py).
> Examples: `(localdb)\MSSQLLocalDB`, `localhost\SQLEXPRESS`, `localhost`.

## 🚀 Setup

```powershell
# 1. Install dependencies
pip install -r requirements.txt

# 2. Create the PriceTracker database + tables/views
python main.py --init-db
```

## ▶️ Usage

```powershell
# Scrape specific keywords
python main.py --keyword milk --keyword rice

# Short flag, single keyword
python main.py -k milk

# Default keyword set (milk, rice, egg, sugar, oil)
python main.py

# Just (re)generate the price-change report from existing history
python main.py --report-only

# Run continuously, re-scraping every few hours (Ctrl-C to stop)
python main.py --loop
```

Each run:
1. fetches the Chaldal search page for the keyword,
2. writes a CSV to `data/chaldal_<keyword>_<timestamp>.csv`,
3. **upserts** products and appends a price snapshot in SQL Server,
4. writes a price-change report to `reports/` (once there are ≥ 2 scrapes).

## 📊 Dashboard

```powershell
python dashboard.py
```

Then open <http://127.0.0.1:5000>. The dashboard shows headline stats, the
latest price for every product (filter by keyword), recent price changes, and a
**price-history line chart** — click any product row to chart its history.

## 🗃️ Database Schema

| Table / View        | Purpose                                                        |
|---------------------|----------------------------------------------------------------|
| `Products`          | One row per distinct product `(Name, Unit)` — upserted         |
| `PriceHistory`      | One row **per product per scrape** — the time series           |
| `vw_LatestPrices`   | Most recent price for each product                             |
| `vw_PriceChanges`   | Consecutive scrapes where the price changed (uses `LAG`)       |

Handy queries (run in SSMS against **PriceTracker**):

```sql
SELECT * FROM dbo.vw_LatestPrices ORDER BY Keyword, Name;
SELECT * FROM dbo.vw_PriceChanges ORDER BY ChangedAt DESC;
```

## 📧 Price-Drop Email Alerts

Get an email whenever a tracked product's price drops below its previous snapshot.

1. Copy the template and fill in your SMTP details:
   ```powershell
   copy alert_config.example.json alert_config.json
   ```
   ```json
   {
     "enabled": true,
     "smtp_host": "smtp.gmail.com",
     "smtp_port": 587,
     "username": "your_email@gmail.com",
     "password": "your_16_char_app_password",
     "from_addr": "your_email@gmail.com",
     "to_addrs": ["your_email@gmail.com"],
     "min_drop_pct": 0
   }
   ```
   > **Gmail:** turn on 2-Step Verification, then create an
   > [App Password](https://myaccount.google.com/apppasswords) and use it as
   > `password`. `alert_config.json` is **gitignored** so your password is never
   > committed. Set `min_drop_pct` to only alert on bigger drops (e.g. `5`).

2. Test your settings:
   ```powershell
   python main.py --test-email
   ```

3. From then on, every scrape that detects a price drop emails you automatically.
   Disable for a single run with `--no-alerts`.

## ⏰ Scheduling (every 3 hours)

**Option A — Windows Task Scheduler (recommended, survives reboot):**

```powershell
powershell -ExecutionPolicy Bypass -File .\schedule_task.ps1
```

This registers a task named **ChaldalPriceTracker** that runs `run_once.bat`
every 3 hours and logs to `data\scheduler.log`. Remove it with:

```powershell
Unregister-ScheduledTask -TaskName "ChaldalPriceTracker" -Confirm:$false
```

**Option B — keep a process running:**

```powershell
python main.py --loop
```

Adjust the cadence via `SCRAPE_INTERVAL_HOURS` in [`config.py`](config.py).

## 📸 Screenshots

_Add screenshots to `screenshots/` and reference them here:_

```markdown
![Scrape run](screenshots/run.png)
![SQL Server data](screenshots/ssms.png)
![Price-change report](screenshots/report.png)
```

## ⚠️ Notes & Limitations

- Chaldal's search page is server-rendered and returns roughly the **first ~49
  results** per keyword. Deeper paging needs Chaldal's gated internal API, so
  this tracker follows the **top results** for each keyword — plenty for price
  monitoring. Track more by adding more **specific** keywords.
- Prices are in **BDT (৳)**. Output is UTF-8; the console is reconfigured so the
  ৳ symbol prints correctly on Windows.
- For **education / personal use**. Scrape responsibly and respect Chaldal's
  Terms of Service — keep the interval modest (the default is 3 hours).
