# Data — Mini #30 SAMPLE data

**SAMPLE / DEMO data only.** Sawan Traders is a fictional store
invented for this pack (a fresh name, not reused from earlier
minis). Every row is synthetic and deterministically seeded
(`src/generate_data.py`, seed 31). Never claimed as real client work.

| File | Rows | What |
|---|---|---|
| `raw/customers_SAMPLE.csv` | 246 | 240 customers + 6 planted duplicates (3 exact, 3 city changes) |
| `raw/products_SAMPLE.csv` | 24 | Catalogue, 4 categories; prices as comma text ("68,500") |
| `raw/orders_SAMPLE.csv` | 1,017 | Batch 1: Jan-Dec 2025 orders |
| `raw/order_items_SAMPLE.csv` | 2,021 | Batch 1 order lines |
| `raw/batch2/customers_batch2_SAMPLE.csv` | 8 | Batch 2: new Jan-2026 customers |
| `raw/batch2/orders_batch2_SAMPLE.csv` | 103 | 95 new Jan-2026 orders + 3 corrected Dec orders + 5 exact duplicate re-sends |
| `raw/batch2/order_items_batch2_SAMPLE.csv` | 199 | Batch 2 order lines |
| `schema.sql` | — | Raw table definitions (messy text stays messy) |
| `demo.db` | — | Built SQLite DB; gitignored, rebuilt by `src/build.py`, not uploaded |

Planted messiness (each item cleaned in staging or caught by a test):
mixed-case/padded cities, channels, statuses, categories; ~5% of
order dates as DD/MM/YYYY; 11 WhatsApp-channel orders (accepted-
values test warns); 4 orders at 45% discount vs a 30% policy cap
(singular test fails, honestly reported).
