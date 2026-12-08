# ShipBot — shipping labels from your orders in seconds

**Stop copy-pasting addresses into FedEx.** ShipBot takes your orders export (CSV), turns each order into one parcel,
checks the address, and creates a ready-to-print FedEx label — for every order, in one run.

Built for small online stores (Shopify, Etsy, eBay, WooCommerce, or just a spreadsheet) that still create labels by hand.

![ShipBot: orders CSV in, labels and a clear report out](media/shipbot-card.png)

## What it does

```
orders.csv  ──►  group items by order  ──►  check address  ──►  FedEx label (PDF)  ──►  results.csv + log
```

- **One order = one parcel.** Several items in the same order are combined and their weights are summed.
- **Catches bad addresses before you pay for a label.** Orders with missing fields are flagged as `ERROR` with the reason.
- **Never creates a duplicate label.** Re-run it any time — orders that already have a label are skipped.
- **Clear report.** `results.csv` shows every order's status, tracking number and label file; `logs/shipbot.log` keeps the full history.
- **Two modes:**
  - `mock` — works instantly with no FedEx account (test PDF labels), great for a demo;
  - `sandbox` — real FedEx Ship API (test environment).

## Example run

Input (`data/orders.csv`, 5 rows, 4 orders — one with a missing ZIP code):

```
INFO Mode: mock | orders: 4 | already done: 0
INFO Order 1001: OK MOCK1530121001 (2 items)
INFO Order 1002: OK MOCK1530121002 (1 items)
INFO Order 1003: OK MOCK1530121003 (1 items)
WARNING Order 1004: Missing fields: zip
INFO Done: {'OK': 3, 'ERROR': 1, 'SKIP': 0}
```

Result: 3 labels in `output/labels/`, and order 1004 is flagged for a fix instead of producing an undeliverable label.

## Quick start (Windows)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python src/shipbot.py
```

Use your own file: `python src/shipbot.py path\to\orders.csv`

### Real FedEx (sandbox)

1. Create a project with the **Ship API** at [developer.fedex.com](https://developer.fedex.com) and get test keys.
2. In `.env` set `MODE=sandbox` and fill in `FEDEX_CLIENT_ID`, `FEDEX_CLIENT_SECRET`, `FEDEX_ACCOUNT_NUMBER` and your shipper address.
3. Run `python src/shipbot.py`.

`.env` holds your keys — it is ignored by git and should never be shared.

## Input format

| Column | Example |
|---|---|
| order_id | 1001 |
| customer_name | Olena Kovalenko |
| phone | 3105550101 |
| street, city, state, zip, country | 123 Main St, Los Angeles, CA, 90012, US |
| item, qty | Ceramic mug, 2 |
| weight_lb | 1.5 |

Your export has different columns? That's a quick mapping change.

## Project structure

```
shipbot-demo/
├── README.md        what it is and how to run it
├── src/             code (shipbot.py)
├── data/            input files (sample orders.csv)
├── output/          labels/ (PDF) and results.csv
├── logs/            shipbot.log
├── .env.example     settings and API keys template
└── requirements.txt
```

## Can be extended to

- Pull orders directly from Shopify / Etsy / WooCommerce instead of CSV
- UPS, USPS, DHL, or ShipStation / Shippo instead of FedEx
- Write tracking numbers back to the store and email customers
- Address validation via carrier API, batch printing, daily schedule

**Need this for your store?** I build custom shipping and order automations for small e-commerce businesses — get in touch.
