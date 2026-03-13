# NSE F&O Database – Senior Data Associate Assignment

The goal is to take 3 months of real NSE Futures & Options tick data (~2.5M rows), build a proper normalized schema around it, write some meaningful analytical queries, and document the decisions behind it.

Dataset I used: https://kaggle.com/datasets/sunnysai12345/nse-future-and-options-dataset-3m

---

## Getting it running

Download the CSV from Kaggle and drop it at `data/fo_data.csv`, then:

```bash
pip3 install duckdb pandas numpy matplotlib seaborn jupyter

# run as a script (easiest)
python3 run_analysis.py
```

That's it. The script creates the DuckDB file, loads all the data, runs all 7 queries, and saves the charts to `plots/`.

---

## What's in here

```
fo_assignment/
├── data/
│   └── fo_data.csv              ← Kaggle CSV goes here
├── sql/
│   ├── 01_ddl_schema.sql        ← schema, indexes, partitions
│   └── 02_advanced_queries.sql  ← all 7 queries with sample outputs
├── er_diagram/
│   └── er_diagram.png           ← 3NF ER diagram, 4 entities
├── plots/                       ← generated charts land here
├── run_analysis.py              ← standalone script, does everything
|__queries.py                    ← queries the sql queries for output
|__ check_schema.py              ← checks schema of the table created
└── README.md
```

---

## The schema

Four tables. Nothing fancy, but each one has a clear job:

- **exchanges** — just a lookup for NSE, BSE, MCX. Adding a new exchange is one INSERT, not an ALTER TABLE on 10M rows.
- **instruments** — one row per unique `(SYMBOL, INSTRUMENT, exchange)` combo, e.g. NIFTY OPTIDX on NSE. Keeps symbol metadata out of the fact table.
- **expiries** — this is the contract identity: `(instrument_id, EXPIRY_DT, STRIKE_PR, OPTION_TYP)`. One row per contract, referenced by many trade rows.
- **trades** — the daily fact table. OHLCV + open interest, one row per instrument × expiry × date.

The CSV has 16 columns and I added `EXCHANGE` as a 17th to support the multi-exchange requirement.

---

## Why 3NF and not a star schema

This was actually the first design decision I spent time on, so I'll explain my thinking.

A star schema would have made the individual queries slightly simpler to write — you'd just join the fact table to a wide dimension. But with F&O data specifically, it creates a few real problems.

The biggest one is write amplification. In F&O, the same `(SYMBOL, EXPIRY_DT, STRIKE_PR)` combination appears across hundreds of daily trade rows. If you denormalize that into the fact table and later need to correct something — say a lot size changes, or you add a new exchange — you're touching millions of rows instead of one. That's a maintenance nightmare at scale.

The second issue is option chain analytics. The whole point of a lot of the queries (PCR, implied volume, OI by strike) is to group by `EXPIRY_DT × STRIKE_PR`. With a separate `expiries` table, that's a single join and a GROUP BY. With a denormalized star, you end up doing a self-join on the fact table, which kills query performance at scale.

So 3NF kept the design clean and made each piece easier to reason about independently.

One deliberate exception: I kept `instrument_id` in the `trades` table even though it's technically derivable through `expiry_id`. That's a conscious denormalization — practically every analytical query filters by SYMBOL or INSTRUMENT type, and the double-hop join through expiries just adds latency with no benefit. The covering index takes care of the rest.

---

## Performance choices

A few things that matter once you're past toy-size data:

**BRIN index on TIMESTAMP** — at 10M+ rows, a B-tree index on a timestamp column costs around 500MB. A BRIN index covers the same range scans in about 200KB because trades arrive in roughly chronological order, so each BRIN range block actually maps to a tight date range. For a 30-day scan, it prunes down to under 1% of blocks.

**Range partition by TIMESTAMP** — monthly partitions mean the query planner can skip irrelevant months entirely. For something like "max volume in the last 30 days," it touches one or two partitions instead of scanning everything.

**Covering index on `(instrument_id, TIMESTAMP) INCLUDE (OPEN_INT, CHG_IN_OI, CONTRACTS)`** — Q1 and Q5 can be answered entirely from the index without touching the heap. Index-only scans are noticeably faster at scale.

**Chunked inserts (100k rows/batch)** — bulk-loading 2.5M rows as one transaction causes memory spikes and ART-index pressure in DuckDB. Breaking it into 100k chunks keeps memory predictable and is safe for PostgreSQL too if you migrate later.

---

## The queries

Seven queries total, covering the assignment requirements:

1. Top 10 symbols by OI change across exchanges
2. 7-day rolling std dev of close prices for NIFTY options (volatility analysis)
3. Cross-exchange settle price comparison — MCX vs NSE futures
4. Option chain summary: grouped by expiry × strike, PCR, implied volume
5. Max contracts in last 30 days using RANK() + BRIN index
6. OI signal detection using LAG() — LONG_BUILDUP / SHORT_BUILDUP / SHORT_COVERING / LONG_UNWINDING
7. Daily turnover trend with 5-day rolling average

All queries are in `sql/02_advanced_queries.sql` with sample output comments. The EXPLAIN ANALYZE output for Q5 is included at the bottom of `run_analysis.py`.

---

## CSV column reference

Quick lookup in case the column names are confusing:

| Column | Type | Notes |
|---|---|---|
| INSTRUMENT | VARCHAR | FUTIDX, FUTSTK, OPTIDX, OPTSTK |
| SYMBOL | VARCHAR | NIFTY, BANKNIFTY, ACC, etc. |
| EXPIRY_DT | DATE | 29-Aug-2019 format |
| STRIKE_PR | NUMERIC | 0 for futures, actual strike for options |
| OPTION_TYP | VARCHAR | CE / PE for options, XX for futures |
| OPEN / HIGH / LOW / CLOSE | NUMERIC | Daily OHLC |
| SETTLE_PR | NUMERIC | Settlement price |
| CONTRACTS | BIGINT | Contracts traded that day |
| VAL_INLAKH | NUMERIC | Notional value in lakhs |
| OPEN_INT | BIGINT | Open interest |
| CHG_IN_OI | BIGINT | Change in OI from previous day |
| TIMESTAMP | DATE | Trade date, 01-AUG-2019 format |
| EXCHANGE | VARCHAR | Added: NSE / BSE / MCX |



