"""ShipBot: orders CSV -> one parcel per order -> address check -> FedEx label (PDF) -> results.csv

Usage:
    python src/shipbot.py                   # uses data/orders.csv
    python src/shipbot.py path/to/file.csv  # custom orders file
"""
import base64, csv, datetime, logging, os, sys
from collections import OrderedDict
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "output"
LOGS_DIR = ROOT / "logs"
LABELS = OUTPUT_DIR / "labels"
RESULTS = OUTPUT_DIR / "results.csv"
REQUIRED = ["customer_name", "phone", "street", "city", "state", "zip", "country"]

LOGS_DIR.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.FileHandler(LOGS_DIR / "shipbot.log", encoding="utf-8"),
              logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("shipbot")


def load_env(path=ROOT / ".env"):
    """Reads .env without extra libraries. Secrets never live in the code."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def load_orders(path):
    """Groups rows by order_id: several items = one parcel, weights are summed."""
    orders = OrderedDict()
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            oid = row["order_id"].strip()
            o = orders.setdefault(oid, {**row, "items": [], "weight": 0.0})
            o["items"].append(f'{row["item"]} x{row["qty"]}')
            o["weight"] += float(row["weight_lb"] or 0)
    return orders


def validate(o):
    missing = [f for f in REQUIRED if not (o.get(f) or "").strip()]
    if missing:
        return "Missing fields: " + ", ".join(missing)
    if o["weight"] <= 0:
        return "Weight is 0"
    return None


def done_orders():
    """Orders that already have a label, so a re-run never creates duplicates."""
    if not RESULTS.exists():
        return set()
    with open(RESULTS, newline="", encoding="utf-8") as f:
        return {r["order_id"] for r in csv.DictReader(f) if r["status"] == "OK"}


# ---------- MOCK: no FedEx account needed ----------
def mock_label(o):
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    tracking = "MOCK" + datetime.datetime.now().strftime("%H%M%S") + o["order_id"]
    path = LABELS / f'{o["order_id"]}.pdf'
    c = canvas.Canvas(str(path), pagesize=letter)
    y = 740
    for line in ["TEST LABEL - NOT FOR SHIPPING", f"Tracking: {tracking}",
                 f'To: {o["customer_name"]}', o["street"],
                 f'{o["city"]}, {o["state"]} {o["zip"]}',
                 f'Weight: {o["weight"]:.1f} lb', "Items: " + "; ".join(o["items"])]:
        c.drawString(72, y, line); y -= 22
    c.save()
    return tracking, path


# ---------- SANDBOX: real FedEx test API ----------
class FedEx:
    URL = "https://apis-sandbox.fedex.com"

    def __init__(self):
        r = requests.post(f"{self.URL}/oauth/token", timeout=30, data={
            "grant_type": "client_credentials",
            "client_id": os.environ["FEDEX_CLIENT_ID"],
            "client_secret": os.environ["FEDEX_CLIENT_SECRET"]})
        r.raise_for_status()
        self.token = r.json()["access_token"]

    def label(self, o):
        e = os.environ
        body = {
            "labelResponseOptions": "LABEL",
            "accountNumber": {"value": e["FEDEX_ACCOUNT_NUMBER"]},
            "requestedShipment": {
                "shipper": {
                    "contact": {"personName": e["SHIPPER_NAME"], "phoneNumber": e["SHIPPER_PHONE"]},
                    "address": {"streetLines": [e["SHIPPER_STREET"]], "city": e["SHIPPER_CITY"],
                                "stateOrProvinceCode": e["SHIPPER_STATE"],
                                "postalCode": e["SHIPPER_ZIP"], "countryCode": "US"}},
                "recipients": [{
                    "contact": {"personName": o["customer_name"], "phoneNumber": o["phone"]},
                    "address": {"streetLines": [o["street"]], "city": o["city"],
                                "stateOrProvinceCode": o["state"], "postalCode": o["zip"],
                                "countryCode": o["country"]}}],
                "shipDatestamp": datetime.date.today().isoformat(),
                "serviceType": "FEDEX_GROUND",
                "packagingType": "YOUR_PACKAGING",
                "pickupType": "DROPOFF_AT_FEDEX_LOCATION",
                "shippingChargesPayment": {"paymentType": "SENDER"},
                "labelSpecification": {"imageType": "PDF",
                                       "labelStockType": "PAPER_85X11_TOP_HALF_LABEL"},
                "requestedPackageLineItems": [
                    {"weight": {"units": "LB", "value": round(o["weight"], 1)}}],
            },
        }
        r = requests.post(f"{self.URL}/ship/v1/shipments", json=body, timeout=60,
                          headers={"Authorization": f"Bearer {self.token}"})
        if r.status_code >= 400:
            raise RuntimeError(f"FedEx {r.status_code}: {r.text[:300]}")
        ship = r.json()["output"]["transactionShipments"][0]
        tracking = ship["masterTrackingNumber"]
        pdf = ship["pieceResponses"][0]["packageDocuments"][0]["encodedLabel"]
        path = LABELS / f'{o["order_id"]}.pdf'
        path.write_bytes(base64.b64decode(pdf))
        return tracking, path


def main():
    load_env()
    mode = os.environ.get("MODE", "mock")
    LABELS.mkdir(parents=True, exist_ok=True)
    orders = load_orders(sys.argv[1] if len(sys.argv) > 1 else DATA_DIR / "orders.csv")
    skip = done_orders()
    fedex = FedEx() if mode == "sandbox" else None
    log.info("Mode: %s | orders: %d | already done: %d", mode, len(orders), len(skip))

    new_file = not RESULTS.exists()
    stats = {"OK": 0, "ERROR": 0, "SKIP": 0}
    with open(RESULTS, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["time", "order_id", "status", "tracking", "label", "note"])
        for oid, o in orders.items():
            now = datetime.datetime.now().isoformat(timespec="seconds")
            if oid in skip:
                stats["SKIP"] += 1; continue
            err = validate(o)
            if err:
                log.warning("Order %s: %s", oid, err)
                w.writerow([now, oid, "ERROR", "", "", err]); stats["ERROR"] += 1; continue
            try:
                tracking, path = fedex.label(o) if fedex else mock_label(o)
                log.info("Order %s: OK %s (%d items)", oid, tracking, len(o["items"]))
                w.writerow([now, oid, "OK", tracking, f"labels/{path.name}", "; ".join(o["items"])])
                stats["OK"] += 1
            except Exception as ex:
                log.error("Order %s: %s", oid, ex)
                w.writerow([now, oid, "ERROR", "", "", str(ex)[:200]]); stats["ERROR"] += 1
    log.info("Done: %s", stats)


if __name__ == "__main__":
    main()
