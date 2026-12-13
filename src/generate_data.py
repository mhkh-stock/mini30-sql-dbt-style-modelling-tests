"""Deterministic SAMPLE data generator for Mini #30 — SQL dbt-Style
Modelling & Tests Pack.

Fictional store: Sawan Traders (invented for this pack; not used in
any earlier mini). Every row is synthetic, seeded, and labelled
SAMPLE. Never claimed as real client work.

Batch 1 = Jan-Dec 2025 (the initial load).
Batch 2 = Jan 2026 drop (the incremental load): new orders, 8 new
customers, 3 corrected December orders re-sent with changed values,
and 5 exact duplicate re-sends — so the incremental merge has real
inserts, real updates, and real duplicates to absorb.

Planted messiness (each item is a teaching point, cleaned or caught
downstream — never hidden):
  * customer duplicates: 3 exact, 3 with a changed city (SCD1);
  * mixed-case / padded text: cities, channels, statuses, categories;
  * product prices as text with thousands commas ("12,500");
  * ~5% of order dates in DD/MM/YYYY instead of ISO;
  * 9 batch-1 + 2 batch-2 orders on a "WhatsApp" channel that is not
    in the accepted-values list  -> generic test WARNS;
  * 4 orders with a 45% discount, above the 30% policy cap
    -> singular test FAILS, honestly reported.

Run: python3 src/generate_data.py   (rewrites data/raw/*_SAMPLE.csv)
"""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
BATCH2 = RAW / "batch2"
SEED = 31

FIRST = ["Ahmed", "Fatima", "Ali", "Ayesha", "Bilal", "Hira", "Usman",
         "Maryam", "Hassan", "Zainab", "Omar", "Iqra", "Hamza", "Noor",
         "Shahid", "Rabia", "Tariq", "Sana", "Imran", "Mahnoor"]
LAST = ["Khan", "Ahmed", "Malik", "Sheikh", "Raza", "Iqbal", "Hussain",
        "Aslam", "Butt", "Chaudhry", "Qureshi", "Farooq", "Nawaz",
        "Akhtar", "Saleem", "Anwar"]
CITIES = ["Lahore", "Karachi", "Islamabad", "Rawalpindi", "Faisalabad",
          "Multan", "Peshawar", "Quetta", "Sialkot", "Gujranwala"]

# code, name, category, price_pkr, cost_pkr
PRODUCTS = [
    ("PROD-01", "LED TV 43in", "Electronics", 68500, 54200),
    ("PROD-02", "Ceiling Fan", "Electronics", 8900, 6400),
    ("PROD-03", "Microwave Oven", "Electronics", 24500, 18900),
    ("PROD-04", "Electric Kettle", "Electronics", 4200, 2900),
    ("PROD-05", "Bluetooth Speaker", "Electronics", 6500, 4300),
    ("PROD-06", "Room Heater", "Electronics", 11800, 8600),
    ("PROD-07", "Wooden Dining Table", "Furniture", 42000, 31500),
    ("PROD-08", "Office Chair", "Furniture", 16500, 11800),
    ("PROD-09", "Bookshelf", "Furniture", 13800, 9700),
    ("PROD-10", "Sofa Set 3-Seater", "Furniture", 78000, 59000),
    ("PROD-11", "Study Desk", "Furniture", 11900, 8200),
    ("PROD-12", "Wardrobe 2-Door", "Furniture", 36500, 27400),
    ("PROD-13", "Non-Stick Pan Set", "Kitchen", 5400, 3600),
    ("PROD-14", "Pressure Cooker 7L", "Kitchen", 7800, 5300),
    ("PROD-15", "Dinner Set 32pc", "Kitchen", 9200, 6400),
    ("PROD-16", "Knife Block Set", "Kitchen", 3800, 2400),
    ("PROD-17", "Water Dispenser", "Kitchen", 21500, 16800),
    ("PROD-18", "Tea Set 15pc", "Kitchen", 4600, 3000),
    ("PROD-19", "Notebook A4 Pack", "Stationery", 850, 520),
    ("PROD-20", "Ballpoint Pen Box", "Stationery", 600, 340),
    ("PROD-21", "Desk Organizer", "Stationery", 1450, 900),
    ("PROD-22", "Printer Paper Ream", "Stationery", 1350, 980),
    ("PROD-23", "File Folder Pack", "Stationery", 720, 430),
    ("PROD-24", "Whiteboard 2x3ft", "Stationery", 4900, 3400),
]

MONTH_ORDERS_2025 = [72, 68, 76, 80, 84, 79, 82, 86, 90, 94, 98, 108]
BATCH2_ORDERS = 95          # Jan 2026
N_CUSTOMERS = 240
N_NEW_CUSTOMERS_B2 = 8


def messy(rng, text, p=0.18):
    """Randomly mangle case / padding the way raw feeds arrive."""
    r = rng.random()
    if r < p / 3:
        return text.upper()
    if r < 2 * p / 3:
        return text.lower()
    if r < p:
        return f"  {text} "
    return text


def make_customers(rng, start, count, loaded_at):
    rows = []
    for i in range(start, start + count):
        signup = date(2023, 1, 1) + timedelta(days=rng.randrange(0, 900))
        rows.append({
            "customer_code": f"CUST-{i:03d}",
            "customer_name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
            "city": messy(rng, rng.choice(CITIES)),
            "segment": messy(rng, rng.choice(
                ["Retail"] * 7 + ["Wholesale"] * 3)),
            "signup_date": signup.isoformat(),
            "_loaded_at": loaded_at,
        })
    return rows


def make_orders(rng, order_seq, year, month, count, customer_codes,
                loaded_at, whatsapp=0, big_discount=0):
    orders, items = [], []
    channels = ["In-Store"] * 5 + ["Online"] * 3 + ["Phone"] * 2
    for n in range(count):
        order_seq += 1
        oid = f"ORD-{order_seq:05d}"
        day = rng.randrange(1, 29)
        odate = date(year, month, day)
        # ~5% of raw dates arrive as DD/MM/YYYY
        date_text = (odate.strftime("%d/%m/%Y")
                     if rng.random() < 0.05 else odate.isoformat())
        channel = "WhatsApp" if n < whatsapp else rng.choice(channels)
        status = rng.choices(["Completed", "Cancelled", "Returned"],
                             weights=[92, 5, 3])[0]
        discount = (0.45 if n < big_discount else
                    rng.choice([0.0, 0.0, 0.05, 0.10, 0.10, 0.15, 0.20]))
        orders.append({
            "order_id": oid,
            "customer_code": rng.choice(customer_codes),
            "order_date": date_text,
            "channel": messy(rng, channel) if channel != "WhatsApp"
                       else channel,
            "status": messy(rng, status),
            "discount_pct": f"{discount:.2f}",
            "_loaded_at": loaded_at,
        })
        for line_no, prod in enumerate(
                rng.sample(PRODUCTS, rng.choices([1, 2, 3, 4],
                                                 weights=[4, 3, 2, 1])[0]),
                start=1):
            items.append({
                "order_id": oid,
                "line_no": line_no,
                "product_code": prod[0],
                "qty": rng.choices([1, 2, 3], weights=[7, 2, 1])[0],
                "unit_price_pkr": prod[3],
                "_loaded_at": loaded_at,
            })
    return order_seq, orders, items


def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {path.relative_to(ROOT)}: {len(rows)} rows")


def main():
    rng = random.Random(SEED)

    customers = make_customers(rng, 1, N_CUSTOMERS, "2026-01-01 02:00:00")
    codes = [c["customer_code"] for c in customers]
    # planted duplicates: 3 exact re-sends, 3 city changes (SCD1),
    # all with a LATER _loaded_at so "latest wins" is testable.
    dupes = []
    for src in customers[10:13]:
        dupes.append({**src, "_loaded_at": "2026-01-02 02:00:00"})
    for src, new_city in zip(customers[20:23],
                             ["Islamabad", "Lahore", "Karachi"]):
        dupes.append({**src, "city": new_city,
                      "_loaded_at": "2026-01-02 02:00:00"})
    customers_raw = customers + dupes

    products_raw = [{
        "product_code": code,
        "product_name": name,
        "category": messy(rng, cat),
        "unit_price_pkr": f"{price:,}",       # text with commas
        "unit_cost_pkr": cost,
        "is_active": 1,
        "_loaded_at": "2026-01-01 02:00:00",
    } for code, name, cat, price, cost in PRODUCTS]

    seq, orders, items = 0, [], []
    for month, count in enumerate(MONTH_ORDERS_2025, start=1):
        seq, o, it = make_orders(
            rng, seq, 2025, month, count, codes, "2026-01-01 02:00:00",
            whatsapp=9 if month == 12 else 0,
            big_discount=4 if month == 11 else 0)
        orders += o
        items += it
    batch1_orders, batch1_items = list(orders), list(items)

    # ---- batch 2: Jan 2026 incremental drop -------------------------
    new_customers = make_customers(rng, N_CUSTOMERS + 1,
                                   N_NEW_CUSTOMERS_B2,
                                   "2026-02-01 02:00:00")
    all_codes = codes + [c["customer_code"] for c in new_customers]
    seq, b2_orders, b2_items = make_orders(
        rng, seq, 2026, 1, BATCH2_ORDERS, all_codes,
        "2026-02-01 02:00:00", whatsapp=2)

    # 3 corrected December orders: same order_id, changed values.
    dec = [o for o in batch1_orders
           if o["order_date"].startswith("2025-12")][:3]
    corrections, correction_items = [], []
    for o in dec:
        # Every correction must actually CHANGE a value: an order
        # already Completed at 10% is corrected to 5%, not re-sent
        # identical (that would be a duplicate, not a correction).
        fixed = {**o, "status": "Completed",
                 "discount_pct": "0.05" if o["discount_pct"] == "0.10"
                 else "0.10",
                 "_loaded_at": "2026-02-01 02:00:00"}
        corrections.append(fixed)
        correction_items += [
            {**it, "_loaded_at": "2026-02-01 02:00:00"}
            for it in batch1_items if it["order_id"] == o["order_id"]]
    # 5 exact duplicate re-sends of November orders.
    nov = [o for o in batch1_orders
           if o["order_date"].startswith("2025-11")][:5]
    dup_orders = [{**o, "_loaded_at": "2026-02-01 02:00:00"} for o in nov]
    dup_items = [{**it, "_loaded_at": "2026-02-01 02:00:00"}
                 for it in batch1_items
                 if it["order_id"] in {o["order_id"] for o in nov}]

    b2_orders_all = b2_orders + corrections + dup_orders
    b2_items_all = b2_items + correction_items + dup_items

    write_csv(RAW / "customers_SAMPLE.csv", customers_raw,
              ["customer_code", "customer_name", "city", "segment",
               "signup_date", "_loaded_at"])
    write_csv(RAW / "products_SAMPLE.csv", products_raw,
              ["product_code", "product_name", "category",
               "unit_price_pkr", "unit_cost_pkr", "is_active",
               "_loaded_at"])
    write_csv(RAW / "orders_SAMPLE.csv", batch1_orders,
              ["order_id", "customer_code", "order_date", "channel",
               "status", "discount_pct", "_loaded_at"])
    write_csv(RAW / "order_items_SAMPLE.csv", batch1_items,
              ["order_id", "line_no", "product_code", "qty",
               "unit_price_pkr", "_loaded_at"])
    write_csv(BATCH2 / "customers_batch2_SAMPLE.csv", new_customers,
              ["customer_code", "customer_name", "city", "segment",
               "signup_date", "_loaded_at"])
    write_csv(BATCH2 / "orders_batch2_SAMPLE.csv", b2_orders_all,
              ["order_id", "customer_code", "order_date", "channel",
               "status", "discount_pct", "_loaded_at"])
    write_csv(BATCH2 / "order_items_batch2_SAMPLE.csv", b2_items_all,
              ["order_id", "line_no", "product_code", "qty",
               "unit_price_pkr", "_loaded_at"])


if __name__ == "__main__":
    main()
