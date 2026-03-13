import duckdb
import pandas as pd

# Connect to the existing database (already populated by run_analysis.py)
con = duckdb.connect('fo_database.duckdb')

# ── QUERY 1: Top 10 symbols by OI change ─────────────────────
print("\n=== Q1: Top 10 Symbols by CHG_IN_OI ===")
q1 = con.execute("""
    SELECT i.SYMBOL, e.exchange_code, i.INSTRUMENT,
           SUM(t.CHG_IN_OI)       AS total_chg_in_oi,
           SUM(t.OPEN_INT)        AS total_open_int,
           SUM(t.CONTRACTS)       AS total_contracts,
           ROUND(AVG(t.CLOSE), 2) AS avg_close
    FROM trades t
    JOIN expiries    ex ON ex.expiry_id    = t.expiry_id
    JOIN instruments i  ON i.instrument_id = t.instrument_id
    JOIN exchanges   e  ON e.exchange_id   = i.exchange_id
    GROUP BY i.SYMBOL, e.exchange_code, i.INSTRUMENT
    ORDER BY total_chg_in_oi DESC
    LIMIT 10
""").df()
print(q1.to_string(index=False))

# ── QUERY 2: 7-day rolling volatility for NIFTY options ──────
print("\n=== Q2: NIFTY 7-Day Rolling Volatility ===")
q2 = con.execute("""
    WITH nifty AS (
        SELECT t.TIMESTAMP, ex.EXPIRY_DT, ex.STRIKE_PR, ex.OPTION_TYP, t.CLOSE
        FROM trades t
        JOIN expiries    ex ON ex.expiry_id    = t.expiry_id
        JOIN instruments i  ON i.instrument_id = t.instrument_id
        WHERE i.SYMBOL = 'NIFTY' AND i.INSTRUMENT = 'OPTIDX'
          AND ex.OPTION_TYP IN ('CE', 'PE')
    )
    SELECT TIMESTAMP, STRIKE_PR, OPTION_TYP, CLOSE,
        ROUND(STDDEV(CLOSE) OVER (
            PARTITION BY STRIKE_PR, OPTION_TYP, EXPIRY_DT
            ORDER BY TIMESTAMP
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ), 4) AS rolling_7d_stddev
    FROM nifty
    ORDER BY TIMESTAMP DESC, STRIKE_PR, OPTION_TYP
    LIMIT 20
""").df()
print(q2.to_string(index=False))

# ── QUERY 3: Cross-exchange SETTLE_PR comparison ──────────────
print("\n=== Q3: Cross-Exchange SETTLE_PR ===")
q3 = con.execute("""
    SELECT e.exchange_code, i.INSTRUMENT, i.SYMBOL,
           COUNT(*)                    AS records,
           ROUND(AVG(t.SETTLE_PR), 2)  AS avg_settle_pr,
           ROUND(MIN(t.SETTLE_PR), 2)  AS min_settle_pr,
           ROUND(MAX(t.SETTLE_PR), 2)  AS max_settle_pr,
           SUM(t.CONTRACTS)            AS total_contracts
    FROM trades t
    JOIN instruments i ON i.instrument_id = t.instrument_id
    JOIN exchanges   e ON e.exchange_id   = i.exchange_id
    WHERE (e.exchange_code = 'MCX')
       OR (e.exchange_code = 'NSE' AND i.INSTRUMENT = 'FUTIDX')
    GROUP BY e.exchange_code, i.INSTRUMENT, i.SYMBOL
    ORDER BY e.exchange_code, avg_settle_pr DESC
""").df()
print(q3.to_string(index=False))

# ── QUERY 4: NIFTY option chain with PCR ─────────────────────
print("\n=== Q4: NIFTY Option Chain (PCR + Implied Volume) ===")
q4 = con.execute("""
    WITH oc AS (
        SELECT i.SYMBOL, ex.EXPIRY_DT, ex.STRIKE_PR, ex.OPTION_TYP,
               SUM(t.CONTRACTS) AS vol, SUM(t.OPEN_INT) AS oi,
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
    LIMIT 20
""").df()
print(q4.to_string(index=False))

# ── QUERY 5: Max contracts in last 30 days ────────────────────
print("\n=== Q5: Max CONTRACTS in Last 30 Days ===")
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

# ── QUERY 6: OI build-up / unwinding signals ──────────────────
print("\n=== Q6: OI Market Signals ===")
q6 = con.execute("""
    WITH ds AS (
        SELECT t.TIMESTAMP, i.SYMBOL, ex.OPTION_TYP,
               SUM(t.OPEN_INT)   AS total_oi,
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
    ORDER BY TIMESTAMP DESC, SYMBOL
    LIMIT 20
""").df()
print(q6.to_string(index=False))

# ── QUERY 7: Daily turnover + 5-day rolling average ───────────
print("\n=== Q7: Daily VAL_INLAKH Turnover ===")
q7 = con.execute("""
    WITH dt AS (
        SELECT t.TIMESTAMP, i.INSTRUMENT,
               SUM(t.VAL_INLAKH) AS daily_val,
               SUM(t.CONTRACTS)  AS daily_contracts
        FROM trades t
        JOIN instruments i ON i.instrument_id = t.instrument_id
        GROUP BY t.TIMESTAMP, i.INSTRUMENT
    )
    SELECT TIMESTAMP, INSTRUMENT,
           ROUND(daily_val, 2) AS VAL_INLAKH,
           daily_contracts,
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

con.close()
print("\nAll 7 queries done.")