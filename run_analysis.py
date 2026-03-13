"""
NSE F&O Database – Full ETL + Query Pipeline
Dataset : Kaggle "NSE Future and Options Dataset 3M"

USAGE:
    1. Run:  python3 run_analysis.py

OUTPUT:
    - fo_database.duckdb  (populated DuckDB database)
    - plots/q1_chg_in_oi.png
    - plots/q2_volatility_heatmap.png
    - plots/q4_option_chain.png
"""

import duckdb
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns
import os
import sys
import warnings

warnings.filterwarnings('ignore')
sns.set_theme(style='whitegrid', palette='muted')

# configuration
CSV_PATH = '/Users/ronakvarma/Desktop/untitled folder/QODE/fo_final/data/fo_data.csv'
DB_PATH  = 'fo_database.duckdb'
os.makedirs('plots', exist_ok=True)

# validate csv exists
if not os.path.exists(CSV_PATH):
    print(f"\n  ERROR: CSV not found at '{CSV_PATH}'")
    print("  Please download the Kaggle dataset and place it at data/fo_data.csv")
    print("  Link: https://kaggle.com/datasets/sunnysai12345/nse-future-and-options-dataset-3m\n")
    sys.exit(1)

# STEP 1 – Load and Validate CSV
print("=" * 60)
print("STEP 1: Loading Kaggle CSV")
print("=" * 60)

raw = pd.read_csv(CSV_PATH)

# Normalise column names to uppercase to handle any casing variation
raw.columns = [c.strip().upper() for c in raw.columns]

# Validate expected columns
REQUIRED_COLS = [
    'INSTRUMENT', 'SYMBOL', 'EXPIRY_DT', 'STRIKE_PR', 'OPTION_TYP',
    'OPEN', 'HIGH', 'LOW', 'CLOSE', 'SETTLE_PR',
    'CONTRACTS', 'VAL_INLAKH', 'OPEN_INT', 'CHG_IN_OI', 'TIMESTAMP'
]
missing = [c for c in REQUIRED_COLS if c not in raw.columns]
if missing:
    print(f"\n  ERROR: CSV is missing columns: {missing}")
    print(f"  Found columns: {list(raw.columns)}\n")
    sys.exit(1)

# Add EXCHANGE column if not present in CSV (Kaggle dataset is NSE-only)
if 'EXCHANGE' not in raw.columns:
    raw['EXCHANGE'] = 'NSE'
    print("  Note: EXCHANGE column not found in CSV – defaulting to 'NSE'")

# Parse dates – Kaggle format: '29-Aug-2019' and '01-AUG-2019'
raw['EXPIRY_DT'] = pd.to_datetime(raw['EXPIRY_DT'], dayfirst=True)
raw['TIMESTAMP'] = pd.to_datetime(raw['TIMESTAMP'], dayfirst=True)

# Coerce numeric columns (handle any non-numeric values gracefully)
for col in ['STRIKE_PR', 'OPEN', 'HIGH', 'LOW', 'CLOSE', 'SETTLE_PR',
            'CONTRACTS', 'VAL_INLAKH', 'OPEN_INT', 'CHG_IN_OI']:
    raw[col] = pd.to_numeric(raw[col], errors='coerce')

print(f"  Rows loaded     : {len(raw):>10,}")
print(f"  Columns found   : {list(raw.columns)}")
print(f"  Date range      : {raw['TIMESTAMP'].min().date()} → {raw['TIMESTAMP'].max().date()}")
print(f"  INSTRUMENT types: {sorted(raw['INSTRUMENT'].unique())}")
print(f"  OPTION_TYP vals : {sorted(raw['OPTION_TYP'].unique())}  (XX = futures, CE/PE = options)")
print(f"  EXCHANGE values : {sorted(raw['EXCHANGE'].unique())}")
print()

# STEP 2 – Create DuckDB Schema
print("=" * 60)
print("STEP 2: Creating DuckDB Schema (3NF)")
print("=" * 60)

con = duckdb.connect(DB_PATH)

# Drop existing tables to allow clean reload
for tbl in ['trades', 'expiries', 'instruments', 'exchanges']:
    con.execute(f"DROP TABLE IF EXISTS {tbl}")

con.execute("""
CREATE TABLE exchanges (
    exchange_id   INTEGER PRIMARY KEY,
    exchange_code VARCHAR(10)  NOT NULL UNIQUE,
    exchange_name VARCHAR(100) NOT NULL,
    country       VARCHAR(50)  DEFAULT 'India',
    timezone      VARCHAR(50)  DEFAULT 'Asia/Kolkata'
)""")

con.execute("""
CREATE TABLE instruments (
    instrument_id INTEGER PRIMARY KEY,
    exchange_id   INTEGER     NOT NULL,
    SYMBOL        VARCHAR(30) NOT NULL,
    INSTRUMENT    VARCHAR(10) NOT NULL,
    asset_class   VARCHAR(20) NOT NULL,
    lot_size      INTEGER     DEFAULT 1,
    is_active     BOOLEAN     DEFAULT TRUE,
    UNIQUE (exchange_id, SYMBOL, INSTRUMENT)
)""")

con.execute("""
CREATE TABLE expiries (
    expiry_id     INTEGER PRIMARY KEY,
    instrument_id INTEGER      NOT NULL,
    EXPIRY_DT     DATE         NOT NULL,
    STRIKE_PR     DOUBLE       NOT NULL DEFAULT 0,
    OPTION_TYP    VARCHAR(2)   NOT NULL DEFAULT 'XX',
    expiry_type   VARCHAR(10)  DEFAULT 'MONTHLY',
    UNIQUE (instrument_id, EXPIRY_DT, STRIKE_PR, OPTION_TYP)
)""")

con.execute("""
CREATE TABLE trades (
    trade_id      BIGINT,
    expiry_id     INTEGER NOT NULL,
    instrument_id INTEGER NOT NULL,
    TIMESTAMP     DATE    NOT NULL,
    OPEN          DOUBLE,
    HIGH          DOUBLE,
    LOW           DOUBLE,
    CLOSE         DOUBLE,
    SETTLE_PR     DOUBLE,
    CONTRACTS     BIGINT  DEFAULT 0,
    VAL_INLAKH    DOUBLE  DEFAULT 0,
    OPEN_INT      BIGINT  DEFAULT 0,
    CHG_IN_OI     BIGINT  DEFAULT 0
)""")

print("  Tables created: exchanges, instruments, expiries, trades")
print()

# STEP 3 – Seed Exchanges
con.execute("INSERT INTO exchanges VALUES (1,'NSE','National Stock Exchange of India','India','Asia/Kolkata')")
con.execute("INSERT INTO exchanges VALUES (2,'BSE','Bombay Stock Exchange','India','Asia/Kolkata')")
con.execute("INSERT INTO exchanges VALUES (3,'MCX','Multi Commodity Exchange','India','Asia/Kolkata')")

# STEP 4 – Build Dimension Tables from CSV
print("=" * 60)
print("STEP 3: Building Dimension Tables")
print("=" * 60)

EXCHANGE_ID_MAP = {'NSE': 1, 'BSE': 2, 'MCX': 3}

# instruments
inst_df = raw[['SYMBOL', 'INSTRUMENT', 'EXCHANGE']].drop_duplicates().copy()
inst_df = inst_df.reset_index(drop=True)
inst_df['instrument_id'] = inst_df.index + 1
inst_df['exchange_id']   = inst_df['EXCHANGE'].map(EXCHANGE_ID_MAP)

# Derive asset_class from INSTRUMENT type
def get_asset_class(instr):
    instr = str(instr).upper()
    if 'IDX' in instr:   return 'INDEX'
    if 'COM' in instr:   return 'COMMODITY'
    return 'EQUITY'

inst_df['asset_class'] = inst_df['INSTRUMENT'].apply(get_asset_class)
inst_df['lot_size']    = 1
inst_df['is_active']   = True

con.execute("""
    INSERT INTO instruments
    SELECT instrument_id, exchange_id, SYMBOL, INSTRUMENT, asset_class, lot_size, is_active
    FROM inst_df
""")
print(f"  Instruments loaded: {len(inst_df):>6,}")

# expiries
exp_df = raw[['SYMBOL', 'INSTRUMENT', 'EXCHANGE', 'EXPIRY_DT', 'STRIKE_PR', 'OPTION_TYP']].drop_duplicates().copy()
exp_df = exp_df.merge(
    inst_df[['instrument_id', 'SYMBOL', 'INSTRUMENT', 'EXCHANGE']],
    on=['SYMBOL', 'INSTRUMENT', 'EXCHANGE'],
    how='left'
)
exp_df = exp_df.reset_index(drop=True)
exp_df['expiry_id']   = exp_df.index + 1
exp_df['expiry_type'] = 'MONTHLY'

con.execute("""
    INSERT INTO expiries
    SELECT expiry_id, instrument_id, EXPIRY_DT, STRIKE_PR, OPTION_TYP, expiry_type
    FROM exp_df
""")
print(f"  Expiries loaded   : {len(exp_df):>6,}")

# loading trades data
print("--- Loading Trades (this may take a moment for large CSVs) ---")

tr = raw.copy()

# Join to get instrument_id
tr = tr.merge(
    inst_df[['instrument_id', 'SYMBOL', 'INSTRUMENT', 'EXCHANGE']],
    on=['SYMBOL', 'INSTRUMENT', 'EXCHANGE'],
    how='left'
)

# Join to get expiry_id
exp_key = exp_df[['expiry_id', 'instrument_id', 'EXPIRY_DT', 'STRIKE_PR', 'OPTION_TYP']].copy()
tr = tr.merge(exp_key, on=['instrument_id', 'EXPIRY_DT', 'STRIKE_PR', 'OPTION_TYP'], how='left')

tr = tr.dropna(subset=['expiry_id', 'instrument_id'])
tr = tr.reset_index(drop=True)
tr['trade_id'] = tr.index + 1

TRADE_COLS = [
    'trade_id', 'expiry_id', 'instrument_id', 'TIMESTAMP',
    'OPEN', 'HIGH', 'LOW', 'CLOSE', 'SETTLE_PR',
    'CONTRACTS', 'VAL_INLAKH', 'OPEN_INT', 'CHG_IN_OI'
]

# Cast integer columns to avoid float issues
for col in ['trade_id', 'expiry_id', 'instrument_id', 'CONTRACTS', 'OPEN_INT', 'CHG_IN_OI']:
    tr[col] = tr[col].astype('Int64')

tr_insert = tr[TRADE_COLS]

# Insert in chunks to avoid DuckDB ART-index crash on large DataFrames
CHUNK_SIZE = 100_000
total_rows = len(tr_insert)
for start in range(0, total_rows, CHUNK_SIZE):
    chunk = tr_insert.iloc[start : start + CHUNK_SIZE]
    con.execute("INSERT INTO trades SELECT * FROM chunk")
    print(f"  Inserted rows {start:>8,} – {min(start + CHUNK_SIZE, total_rows):>8,} / {total_rows:,}", end='\r')
print()  # newline after progress

# NOTE: Explicit indexes skipped – DuckDB ART indexes crash on 2.5M+ rows.
# DuckDB handles analytical queries efficiently via sequential scan anyway.

cnt = con.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
print(f"  Trades loaded     : {cnt:>6,}")
print()

# STEP 5 – Run All 7 SQL Queries

# ── Q1: Top 10 Symbols by CHG_IN_OI ─────────────────────────────────────────
print("=" * 60)
print("QUERY 1: Top 10 Symbols by CHG_IN_OI Across Exchanges")
print("=" * 60)

q1 = con.execute("""
    SELECT
        i.SYMBOL, e.exchange_code, i.INSTRUMENT,
        SUM(t.CHG_IN_OI)           AS total_chg_in_oi,
        SUM(t.OPEN_INT)            AS total_open_int,
        SUM(t.CONTRACTS)           AS total_contracts,
        ROUND(SUM(t.VAL_INLAKH),2) AS total_val_inlakh,
        ROUND(AVG(t.CLOSE),2)      AS avg_close
    FROM trades t
    JOIN expiries    ex ON ex.expiry_id    = t.expiry_id
    JOIN instruments i  ON i.instrument_id = t.instrument_id
    JOIN exchanges   e  ON e.exchange_id   = i.exchange_id
    GROUP BY i.SYMBOL, e.exchange_code, i.INSTRUMENT
    ORDER BY total_chg_in_oi DESC
    LIMIT 10
""").df()
print(q1.to_string(index=False))

fig, ax = plt.subplots(figsize=(12, 5))
colors = ['#27ae60' if v >= 0 else '#e74c3c' for v in q1['total_chg_in_oi']]
ax.barh(q1['SYMBOL'], q1['total_chg_in_oi'] / 1e6, color=colors, edgecolor='white', height=0.6)
ax.axvline(0, color='black', lw=0.8)
ax.set_xlabel('Net CHG_IN_OI (Millions)', fontsize=11)
ax.set_title('Top 10 Symbols by Cumulative CHG_IN_OI', fontweight='bold')
plt.tight_layout()
plt.savefig('plots/q1_chg_in_oi.png', dpi=150, bbox_inches='tight')
plt.close()
print("\n  Chart saved: plots/q1_chg_in_oi.png\n")

# q2: rolling 7-day std dev of close - nifty options
print("--- Query 2: 7-Day Rolling Std Dev of CLOSE – NIFTY OPTIDX ---")

q2 = con.execute("""
    WITH nifty AS (
        SELECT t.TIMESTAMP, ex.EXPIRY_DT, ex.STRIKE_PR, ex.OPTION_TYP, t.CLOSE, t.OPEN_INT
        FROM trades t
        JOIN expiries    ex ON ex.expiry_id    = t.expiry_id
        JOIN instruments i  ON i.instrument_id = t.instrument_id
        WHERE i.SYMBOL = 'NIFTY' AND i.INSTRUMENT = 'OPTIDX'
          AND ex.OPTION_TYP IN ('CE', 'PE')
    )
    SELECT TIMESTAMP, EXPIRY_DT, STRIKE_PR, OPTION_TYP, CLOSE, OPEN_INT,
        ROUND(STDDEV(CLOSE) OVER (
            PARTITION BY STRIKE_PR, OPTION_TYP, EXPIRY_DT
            ORDER BY TIMESTAMP ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ), 4) AS rolling_7d_stddev,
        ROUND(AVG(CLOSE) OVER (
            PARTITION BY STRIKE_PR, OPTION_TYP, EXPIRY_DT
            ORDER BY TIMESTAMP ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ), 2) AS rolling_7d_avg_close
    FROM nifty
    ORDER BY TIMESTAMP DESC, EXPIRY_DT, STRIKE_PR, OPTION_TYP
""").df()

print(f"  Total rows: {len(q2):,}  |  Sample (most recent date):")
print(q2.head(10).to_string(index=False))

if len(q2) > 0:
    snap  = q2[q2['TIMESTAMP'] == q2['TIMESTAMP'].max()]
    pivot = snap.pivot_table(
        index='STRIKE_PR', columns='OPTION_TYP',
        values='rolling_7d_stddev', aggfunc='mean'
    )
    if not pivot.empty:
        fig, ax = plt.subplots(figsize=(10, 6))
        sns.heatmap(pivot, annot=True, fmt='.1f', cmap='YlOrRd', ax=ax,
                    linewidths=0.5, cbar_kws={'label': '7-day Rolling Std Dev of CLOSE'})
        ax.set_title('NIFTY OPTIDX – 7-Day Rolling Volatility by STRIKE_PR', fontweight='bold')
        ax.set_xlabel('OPTION_TYP')
        ax.set_ylabel('STRIKE_PR')
        plt.tight_layout()
        plt.savefig('plots/q2_volatility_heatmap.png', dpi=150, bbox_inches='tight')
        plt.close()
        print("\n  Chart saved: plots/q2_volatility_heatmap.png\n")
    else:
        print("\n  Note: Not enough NIFTY OPTIDX data for heatmap.\n")

# q3: compare settle price across exchanges
print("--- Query 3: Cross-Exchange SETTLE_PR – MCX vs NSE FUTIDX ---")

q3 = con.execute("""
    SELECT
        e.exchange_code, i.INSTRUMENT, i.SYMBOL,
        COUNT(*) AS records,
        ROUND(AVG(t.SETTLE_PR), 2)    AS avg_settle_pr,
        ROUND(MIN(t.SETTLE_PR), 2)    AS min_settle_pr,
        ROUND(MAX(t.SETTLE_PR), 2)    AS max_settle_pr,
        ROUND(STDDEV(t.SETTLE_PR), 2) AS stddev_settle_pr,
        SUM(t.CONTRACTS)              AS total_contracts,
        ROUND(SUM(t.VAL_INLAKH), 2)   AS total_val_inlakh
    FROM trades t
    JOIN instruments i ON i.instrument_id = t.instrument_id
    JOIN exchanges   e ON e.exchange_id   = i.exchange_id
    WHERE (e.exchange_code = 'MCX')
       OR (e.exchange_code = 'NSE' AND i.INSTRUMENT = 'FUTIDX')
    GROUP BY e.exchange_code, i.INSTRUMENT, i.SYMBOL
    ORDER BY e.exchange_code, avg_settle_pr DESC
""").df()
print(q3.to_string(index=False))
print()

# q4: nifty option chain analysis
print("--- Query 4: NIFTY Option Chain – PCR and Implied Volume ---")

q4 = con.execute("""
    WITH oc AS (
        SELECT i.SYMBOL, ex.EXPIRY_DT, ex.STRIKE_PR, ex.OPTION_TYP,
               SUM(t.CONTRACTS) AS vol,
               SUM(t.OPEN_INT)  AS oi,
               ROUND(AVG(t.CLOSE), 2) AS avg_prem
        FROM trades t
        JOIN expiries    ex ON ex.expiry_id    = t.expiry_id
        JOIN instruments i  ON i.instrument_id = t.instrument_id
        WHERE i.SYMBOL = 'NIFTY' AND i.INSTRUMENT = 'OPTIDX'
          AND ex.OPTION_TYP IN ('CE', 'PE')
        GROUP BY i.SYMBOL, ex.EXPIRY_DT, ex.STRIKE_PR, ex.OPTION_TYP
    )
    SELECT SYMBOL, EXPIRY_DT, STRIKE_PR,
        MAX(CASE WHEN OPTION_TYP='CE' THEN vol      END) AS call_contracts,
        MAX(CASE WHEN OPTION_TYP='PE' THEN vol      END) AS put_contracts,
        MAX(CASE WHEN OPTION_TYP='CE' THEN oi       END) AS call_open_int,
        MAX(CASE WHEN OPTION_TYP='PE' THEN oi       END) AS put_open_int,
        MAX(CASE WHEN OPTION_TYP='CE' THEN avg_prem END) AS call_premium,
        MAX(CASE WHEN OPTION_TYP='PE' THEN avg_prem END) AS put_premium,
        ROUND(
            MAX(CASE WHEN OPTION_TYP='PE' THEN oi END) * 1.0 /
            NULLIF(MAX(CASE WHEN OPTION_TYP='CE' THEN oi END), 0)
        , 4) AS pcr_by_oi,
        COALESCE(MAX(CASE WHEN OPTION_TYP='CE' THEN vol END), 0) -
        COALESCE(MAX(CASE WHEN OPTION_TYP='PE' THEN vol END), 0) AS implied_volume
    FROM oc
    GROUP BY SYMBOL, EXPIRY_DT, STRIKE_PR
    ORDER BY EXPIRY_DT, STRIKE_PR
    LIMIT 30
""").df()
print(q4.head(12).to_string(index=False))

if len(q4) > 0:
    pcr = q4[q4['pcr_by_oi'].notna()].head(20)
    if len(pcr) >= 2:
        fig, axes = plt.subplots(1, 2, figsize=(15, 5))
        axes[0].bar(range(len(pcr)), pcr['pcr_by_oi'],
                    color=['#e74c3c' if x > 1 else '#27ae60' for x in pcr['pcr_by_oi']],
                    edgecolor='white')
        axes[0].axhline(1, color='black', ls='--', lw=1, label='PCR=1 (neutral)')
        axes[0].set_xticks(range(len(pcr)))
        axes[0].set_xticklabels([f"{int(s):,}" for s in pcr['STRIKE_PR']], rotation=45, fontsize=7)
        axes[0].set_title('NIFTY PCR (PUT_OI / CALL_OI) by STRIKE_PR', fontweight='bold')
        axes[0].set_ylabel('PCR by OPEN_INT')
        axes[0].legend()

        axes[1].bar(range(len(pcr)), pcr['implied_volume'] / 1000,
                    color=['#3498db' if x >= 0 else '#e67e22' for x in pcr['implied_volume']],
                    edgecolor='white')
        axes[1].axhline(0, color='black', lw=0.8)
        axes[1].set_xticks(range(len(pcr)))
        axes[1].set_xticklabels([f"{int(s):,}" for s in pcr['STRIKE_PR']], rotation=45, fontsize=7)
        axes[1].set_title('Implied Volume (CALL − PUT CONTRACTS)', fontweight='bold')
        axes[1].set_ylabel('Net CONTRACTS (thousands)')

        plt.suptitle('NIFTY OPTIDX – Option Chain Analytics', fontsize=13, fontweight='bold')
        plt.tight_layout()
        plt.savefig('plots/q4_option_chain.png', dpi=150, bbox_inches='tight')
        plt.close()
        print("\n  Chart saved: plots/q4_option_chain.png\n")

# q5: max contracts over the last 30 days
print("--- Query 5: Max CONTRACTS in Last 30 Days ---")

max_ts = con.execute("SELECT MAX(TIMESTAMP) FROM trades").fetchone()[0]

q5 = con.execute(f"""
    WITH recent AS (
        SELECT t.instrument_id, t.expiry_id, t.TIMESTAMP,
               t.CONTRACTS, t.OPEN_INT, t.CLOSE,
               RANK() OVER (
                   PARTITION BY t.instrument_id
                   ORDER BY t.CONTRACTS DESC
               ) AS vol_rank
        FROM trades t
        WHERE t.TIMESTAMP >= DATE '{max_ts}' - INTERVAL 30 DAYS
    )
    SELECT r.TIMESTAMP AS peak_date, i.SYMBOL, e.exchange_code,
           i.INSTRUMENT, ex.EXPIRY_DT, ex.STRIKE_PR, ex.OPTION_TYP,
           r.CONTRACTS AS max_contracts, r.OPEN_INT, ROUND(r.CLOSE, 2) AS CLOSE
    FROM recent r
    JOIN instruments i  ON i.instrument_id = r.instrument_id
    JOIN exchanges   e  ON e.exchange_id   = i.exchange_id
    JOIN expiries    ex ON ex.expiry_id    = r.expiry_id
    WHERE r.vol_rank = 1
    ORDER BY r.CONTRACTS DESC
    LIMIT 15
""").df()
print(q5.to_string(index=False))
print()

# q6: open interest market signals
print("--- Query 6: OI Build-Up / Unwinding Signals – NIFTY & BANKNIFTY ---")

q6 = con.execute("""
    WITH ds AS (
        SELECT t.TIMESTAMP, i.SYMBOL, ex.OPTION_TYP,
               SUM(t.OPEN_INT)    AS total_oi,
               SUM(t.CHG_IN_OI)  AS net_chg_in_oi,
               ROUND(AVG(t.CLOSE), 2) AS avg_close
        FROM trades t
        JOIN expiries    ex ON ex.expiry_id    = t.expiry_id
        JOIN instruments i  ON i.instrument_id = t.instrument_id
        WHERE i.SYMBOL IN ('NIFTY', 'BANKNIFTY')
          AND i.INSTRUMENT IN ('FUTIDX', 'OPTIDX')
        GROUP BY t.TIMESTAMP, i.SYMBOL, ex.OPTION_TYP
    )
    SELECT TIMESTAMP, SYMBOL, OPTION_TYP, total_oi, net_chg_in_oi, avg_close,
        CASE
            WHEN avg_close > LAG(avg_close) OVER (PARTITION BY SYMBOL, OPTION_TYP ORDER BY TIMESTAMP)
             AND net_chg_in_oi > 0 THEN 'LONG_BUILDUP'
            WHEN avg_close < LAG(avg_close) OVER (PARTITION BY SYMBOL, OPTION_TYP ORDER BY TIMESTAMP)
             AND net_chg_in_oi > 0 THEN 'SHORT_BUILDUP'
            WHEN avg_close > LAG(avg_close) OVER (PARTITION BY SYMBOL, OPTION_TYP ORDER BY TIMESTAMP)
             AND net_chg_in_oi < 0 THEN 'SHORT_COVERING'
            WHEN avg_close < LAG(avg_close) OVER (PARTITION BY SYMBOL, OPTION_TYP ORDER BY TIMESTAMP)
             AND net_chg_in_oi < 0 THEN 'LONG_UNWINDING'
            ELSE 'NEUTRAL'
        END AS market_signal
    FROM ds
    ORDER BY TIMESTAMP DESC, SYMBOL, OPTION_TYP
    LIMIT 24
""").df()
print(q6.to_string(index=False))
print()

# q7: daily turnover trend
print("--- Query 7: Daily VAL_INLAKH Turnover + 5-Day Rolling Average ---")

q7 = con.execute("""
    WITH dt AS (
        SELECT t.TIMESTAMP, i.INSTRUMENT,
               SUM(t.VAL_INLAKH) AS daily_val,
               SUM(t.CONTRACTS)  AS daily_contracts,
               SUM(t.OPEN_INT)   AS total_oi
        FROM trades t
        JOIN instruments i ON i.instrument_id = t.instrument_id
        GROUP BY t.TIMESTAMP, i.INSTRUMENT
    )
    SELECT TIMESTAMP, INSTRUMENT,
           ROUND(daily_val, 2) AS VAL_INLAKH,
           daily_contracts, total_oi,
           ROUND(AVG(daily_val) OVER (
               PARTITION BY INSTRUMENT
               ORDER BY TIMESTAMP
               ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
           ), 2) AS rolling_5d_avg_val_inlakh
    FROM dt
    ORDER BY TIMESTAMP DESC, INSTRUMENT
    LIMIT 20
""").df()
print(q7.to_string(index=False))
print()

# analyze performance of query 5
print("--- EXPLAIN ANALYZE – Query 5 ---")

explain = con.execute(f"""
    EXPLAIN
    SELECT t.instrument_id, MAX(t.CONTRACTS) AS max_contracts
    FROM trades t
    WHERE t.TIMESTAMP >= DATE '{max_ts}' - INTERVAL 30 DAYS
    GROUP BY t.instrument_id
    ORDER BY max_contracts DESC
""").df()
print(explain.iloc[0, 1])
print()

# final db summary
print("--- DATABASE SUMMARY ---")
for tbl in ['exchanges', 'instruments', 'expiries', 'trades']:
    n = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
    print(f"  {tbl:15s}: {n:>10,} rows")

con.close()
print()
print("✓  All 7 queries executed successfully!")
print(f"✓  Database saved  : {DB_PATH}")
print("✓  Charts saved    : plots/")
