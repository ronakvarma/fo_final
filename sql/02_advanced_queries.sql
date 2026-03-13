


-- Top 10 Symbols by Open Interest Change Across Exchanges
--
-- Rank symbols by net CHG_IN_OI.
--           Positive = fresh long accumulation; negative = unwinding.
-- idx_trades_oi_covering (covering index – no heap read)
SELECT
    i.SYMBOL,
    e.exchange_code,
    i.INSTRUMENT,
    SUM(t.CHG_IN_OI)                AS total_chg_in_oi,
    SUM(t.OPEN_INT)                 AS total_open_int,
    SUM(t.CONTRACTS)                AS total_contracts,
    ROUND(SUM(t.VAL_INLAKH), 2)     AS total_val_inlakh,
    ROUND(AVG(t.CLOSE), 2)          AS avg_close
FROM trades      t
JOIN expiries    ex ON ex.expiry_id    = t.expiry_id
JOIN instruments i  ON i.instrument_id = t.instrument_id
JOIN exchanges   e  ON e.exchange_id   = i.exchange_id
GROUP BY i.SYMBOL, e.exchange_code, i.INSTRUMENT
ORDER BY total_chg_in_oi DESC
LIMIT 10;

/*
OUTPUT:
--- Top 10 Symbols by CHG_IN_OI ---
    SYMBOL exchange_code INSTRUMENT  total_chg_in_oi  total_open_int  total_contracts  total_val_inlakh  avg_close
      IDEA           NSE     OPTSTK      729134000.0    1.579967e+10         310878.0      5.279941e+05       2.85
      IDEA           NSE     FUTSTK      614530000.0    3.685867e+10         656444.0      9.318075e+05       5.27
     NIFTY           NSE     OPTIDX      553794075.0    7.380425e+09      427214568.0      3.622499e+09    1040.26
   YESBANK           NSE     OPTSTK      297517000.0    7.819926e+09        4574207.0      6.766193e+06      20.57
      SBIN           NSE     OPTSTK      226764000.0    5.575293e+09        3770642.0      3.359693e+07      31.60
 BANKNIFTY           NSE     OPTIDX      217968620.0    1.065935e+09      987200926.0      5.684589e+09    1291.92
      BHEL           NSE     OPTSTK      136230000.0    2.576572e+09         267679.0      1.140694e+06       7.34
  ASHOKLEY           NSE     OPTSTK      122728000.0    3.316884e+09         678612.0      2.966293e+06      11.02
IDFCFIRSTB           NSE     FUTSTK      120864000.0    1.423300e+10         365068.0      1.804634e+06      40.87
   YESBANK           NSE     FUTSTK      116514200.0    1.140777e+10        5586835.0      7.348985e+06      61.43
*/


-- Volatility Analysis: 7-Day Rolling Std Dev of CLOSE – NIFTY Options
--
-- Rolling realized volatility per strike/expiry combination.
-- window: ROWS BETWEEN 6 PRECEDING AND CURRENT ROW = 7 trading days
-- filter: OPTION_TYP IN ('CE','PE') explicitly excludes futures (XX)
WITH nifty_options AS (
    SELECT
        t.TIMESTAMP,
        ex.EXPIRY_DT,
        ex.STRIKE_PR,
        ex.OPTION_TYP,
        t.CLOSE,
        t.OPEN_INT
    FROM trades      t
    JOIN expiries    ex ON ex.expiry_id    = t.expiry_id
    JOIN instruments i  ON i.instrument_id = t.instrument_id
    WHERE i.SYMBOL      = 'NIFTY'
      AND i.INSTRUMENT  = 'OPTIDX'
      AND ex.OPTION_TYP IN ('CE', 'PE')
)
SELECT
    TIMESTAMP,
    EXPIRY_DT,
    STRIKE_PR,
    OPTION_TYP,
    CLOSE,
    OPEN_INT,
    ROUND(
        STDDEV(CLOSE) OVER (
            PARTITION BY STRIKE_PR, OPTION_TYP, EXPIRY_DT
            ORDER BY TIMESTAMP
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ), 4
    )                                AS rolling_7d_stddev,
    ROUND(
        AVG(CLOSE) OVER (
            PARTITION BY STRIKE_PR, OPTION_TYP, EXPIRY_DT
            ORDER BY TIMESTAMP
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ), 2
    )                                AS rolling_7d_avg_close
FROM nifty_options
ORDER BY TIMESTAMP DESC, EXPIRY_DT, STRIKE_PR, OPTION_TYP;

/*
OUTPUT:
--- NIFTY 7-Day Rolling Volatility ---
 TIMESTAMP  EXPIRY_DT  STRIKE_PR OPTION_TYP   CLOSE  OPEN_INT  rolling_7d_stddev  rolling_7d_avg_close
2019-11-15 2019-11-21     9200.0         CE 1605.55         0             0.0000               1605.55
2019-11-15 2019-11-21     9200.0         PE    0.35      2775             1.7500                  2.27
2019-11-15 2019-11-21     9250.0         CE 1556.95         0             0.0000               1556.95
2019-11-15 2019-11-21     9250.0         PE    0.45      3225             2.2492                  2.61
2019-11-15 2019-11-21     9300.0         CE 1508.60         0             0.0000               1508.60
2019-11-15 2019-11-21     9300.0         PE    0.35       300             2.8747                  3.75
2019-11-15 2019-11-21     9350.0         CE 1460.40         0             0.0000               1460.40
2019-11-15 2019-11-21     9350.0         PE    0.70        75             3.0957                  4.20
2019-11-15 2019-11-21     9400.0         CE 1412.45         0             0.0000               1412.45
2019-11-15 2019-11-21     9400.0         PE    0.55       225             3.1371                  7.66
2019-11-15 2019-11-21     9450.0         CE 1364.75         0             0.0000               1364.75
2019-11-15 2019-11-21     9450.0         PE    0.50       150             3.8363                  9.20
2019-11-15 2019-11-21     9500.0         CE 1317.35         0             0.0000               1317.35
2019-11-15 2019-11-21     9500.0         PE    0.40       225             4.6490                 10.94
2019-11-15 2019-11-21     9550.0         CE 1270.25         0             0.0000               1270.25
2019-11-15 2019-11-21     9550.0         PE    0.75         0             5.4238                 13.05
2019-11-15 2019-11-21     9600.0         CE 1223.55         0             0.0000               1223.55
2019-11-15 2019-11-21     9600.0         PE   17.90         0             0.0000                 17.90
2019-11-15 2019-11-21     9650.0         CE 1177.25         0             0.0000               1177.25
2019-11-15 2019-11-21     9650.0         PE   21.05         0             0.0000                 21.05
*/


-- Cross-Exchange Comparison: Avg SETTLE_PR
--   MCX Gold / CrudeOil Futures  vs  NSE Equity Index Futures (FUTIDX)
-- Benchmark settlement price statistics across exchanges.
--           MCX uses INSTRUMENT = 'FUTCOM'; NSE uses 'FUTIDX'.
SELECT
    e.exchange_code,
    i.INSTRUMENT,
    i.SYMBOL,
    COUNT(*)                            AS records,
    ROUND(AVG(t.SETTLE_PR), 2)          AS avg_settle_pr,
    ROUND(MIN(t.SETTLE_PR), 2)          AS min_settle_pr,
    ROUND(MAX(t.SETTLE_PR), 2)          AS max_settle_pr,
    ROUND(STDDEV(t.SETTLE_PR), 2)       AS stddev_settle_pr,
    SUM(t.CONTRACTS)                    AS total_contracts,
    ROUND(SUM(t.VAL_INLAKH), 2)         AS total_val_inlakh
FROM trades      t
JOIN instruments i ON i.instrument_id = t.instrument_id
JOIN exchanges   e ON e.exchange_id   = i.exchange_id
WHERE (e.exchange_code = 'MCX')                              -- commodity futures
   OR (e.exchange_code = 'NSE' AND i.INSTRUMENT = 'FUTIDX') -- NSE index futures
GROUP BY e.exchange_code, i.INSTRUMENT, i.SYMBOL
ORDER BY e.exchange_code, avg_settle_pr DESC;

/*
OUTPUT:
--- Cross-Exchange SETTLE_PR ---
exchange_code INSTRUMENT    SYMBOL  records  avg_settle_pr  min_settle_pr  max_settle_pr  stddev_settle_pr  total_contracts  total_val_inlakh
          NSE     FUTIDX BANKNIFTY      207       28818.47       26781.85       31315.70           1213.51       16040562.0       92211277.73
          NSE     FUTIDX   NIFTYIT      207       15592.01       14740.00       16264.00            307.33           9533.0          73907.97
          NSE     FUTIDX     NIFTY      207       11368.58       10711.30       12134.25            388.73       13440402.0      113795574.75
*/


-- Option Chain Summary: Grouped by EXPIRY_DT + STRIKE_PR
--   Calculates PCR (Put-Call Ratio by OI) and implied volume
--
-- Reconstruct full NIFTY option chain with directional bias.
--           PCR > 1 → bearish positioning; PCR < 1 → bullish positioning.
WITH option_chain AS (
    SELECT
        i.SYMBOL,
        ex.EXPIRY_DT,
        ex.STRIKE_PR,
        ex.OPTION_TYP,
        SUM(t.CONTRACTS)            AS total_contracts,
        SUM(t.OPEN_INT)             AS total_oi,
        SUM(t.CHG_IN_OI)            AS total_chg_oi,
        ROUND(AVG(t.CLOSE), 2)      AS avg_premium
    FROM trades      t
    JOIN expiries    ex ON ex.expiry_id    = t.expiry_id
    JOIN instruments i  ON i.instrument_id = t.instrument_id
    WHERE i.SYMBOL     = 'NIFTY'
      AND i.INSTRUMENT = 'OPTIDX'
      AND ex.OPTION_TYP IN ('CE', 'PE')
    GROUP BY i.SYMBOL, ex.EXPIRY_DT, ex.STRIKE_PR, ex.OPTION_TYP
)
SELECT
    SYMBOL,
    EXPIRY_DT,
    STRIKE_PR,
    -- Call side
    MAX(CASE WHEN OPTION_TYP = 'CE' THEN total_contracts END) AS call_contracts,
    MAX(CASE WHEN OPTION_TYP = 'CE' THEN total_oi        END) AS call_open_int,
    MAX(CASE WHEN OPTION_TYP = 'CE' THEN avg_premium     END) AS call_premium,
    -- Put side
    MAX(CASE WHEN OPTION_TYP = 'PE' THEN total_contracts END) AS put_contracts,
    MAX(CASE WHEN OPTION_TYP = 'PE' THEN total_oi        END) AS put_open_int,
    MAX(CASE WHEN OPTION_TYP = 'PE' THEN avg_premium     END) AS put_premium,
    -- PCR by OPEN_INT  (> 1 = bearish, < 1 = bullish)
    ROUND(
        MAX(CASE WHEN OPTION_TYP = 'PE' THEN total_oi END)::NUMERIC /
        NULLIF(MAX(CASE WHEN OPTION_TYP = 'CE' THEN total_oi END), 0)
    , 4)                                                        AS pcr_by_oi,
    -- Implied volume: net call minus put contract imbalance
    COALESCE(MAX(CASE WHEN OPTION_TYP = 'CE' THEN total_contracts END), 0) -
    COALESCE(MAX(CASE WHEN OPTION_TYP = 'PE' THEN total_contracts END), 0) AS implied_volume
FROM option_chain
GROUP BY SYMBOL, EXPIRY_DT, STRIKE_PR
ORDER BY EXPIRY_DT, STRIKE_PR;

/*
OUTPUT
--- NIFTY Option Chain (PCR + Implied Volume) ---
SYMBOL  EXPIRY_DT  STRIKE_PR  call_contracts  call_open_int  call_premium  put_contracts  put_open_int  put_premium  pcr_by_oi  implied_volume
 NIFTY 2019-08-01     9600.0             0.0            0.0       1514.65           10.0         750.0         0.10        NaN           -10.0
 NIFTY 2019-08-01     9650.0             0.0            0.0       1438.65            0.0           0.0         0.05        NaN             0.0
 NIFTY 2019-08-01     9700.0             0.0            0.0       1494.10           63.0        4725.0         0.05        NaN           -63.0
 NIFTY 2019-08-01     9750.0             0.0            0.0       1534.45            0.0         450.0         0.10        NaN             0.0
 NIFTY 2019-08-01     9800.0             0.0            0.0       1484.50           16.0        1875.0         0.15        NaN           -16.0
 NIFTY 2019-08-01     9850.0             0.0            0.0       1512.85            0.0           0.0         0.10        NaN             0.0
 NIFTY 2019-08-01     9900.0             0.0            0.0       1537.65            5.0         450.0         0.05        NaN            -5.0
 NIFTY 2019-08-01     9950.0             0.0            0.0       1487.75           41.0        2775.0         0.05        NaN           -41.0
 NIFTY 2019-08-01    10000.0            19.0          300.0        971.90         1394.0      184650.0         0.05     615.50         -1375.0
 NIFTY 2019-08-01    10050.0             0.0            0.0       1549.90          285.0        7500.0         0.05        NaN          -285.0
 NIFTY 2019-08-01    10100.0             0.0            0.0       1500.15            1.0        1050.0         0.20        NaN            -1.0
 NIFTY 2019-08-01    10150.0             0.0            0.0       1665.40            0.0         600.0         0.35        NaN             0.0
 NIFTY 2019-08-01    10200.0             0.0            0.0       1619.00            0.0         300.0         0.10        NaN             0.0
 NIFTY 2019-08-01    10250.0             0.0           75.0        795.90            4.0        1950.0         0.05      26.00            -4.0
 NIFTY 2019-08-01    10300.0             3.0           75.0        706.60            1.0        3000.0         0.20      40.00             2.0
 NIFTY 2019-08-01    10350.0             0.0            0.0       1481.70            0.0           0.0         0.05        NaN             0.0
 NIFTY 2019-08-01    10400.0            14.0          150.0        574.35            8.0        1200.0         0.05       8.00             6.0
 NIFTY 2019-08-01    10450.0             0.0            0.0       1392.15            0.0           0.0        43.95        NaN             0.0
 NIFTY 2019-08-01    10500.0           113.0         1875.0        482.85         3635.0      278475.0         0.05     148.52         -3522.0
 NIFTY 2019-08-01    10550.0             0.0            0.0       1304.35            4.0        1050.0         0.05        NaN            -4.0
*/


-- Performance-Optimized: Max CONTRACTS in Last 30 Days
--
-- BRIN index fires on TIMESTAMP predicate first, pruning ~80%
--            of data; RANK() window avoids correlated subquery (O(n) vs O(n²)).
-- Indexes  : idx_trades_timestamp_brin + idx_trades_oi_covering
WITH recent_trades AS (
    -- Date predicate first → BRIN index prunes block ranges before aggregation
    SELECT
        t.instrument_id,
        t.expiry_id,
        t.TIMESTAMP,
        t.CONTRACTS,
        t.OPEN_INT,
        t.CLOSE,
        RANK() OVER (
            PARTITION BY t.instrument_id
            ORDER BY t.CONTRACTS DESC
        )                           AS vol_rank
    FROM trades t
    WHERE t.TIMESTAMP >= CURRENT_DATE - INTERVAL '30 days'
)
SELECT
    r.TIMESTAMP         AS peak_date,
    i.SYMBOL,
    e.exchange_code,
    i.INSTRUMENT,
    ex.EXPIRY_DT,
    ex.STRIKE_PR,
    ex.OPTION_TYP,
    r.CONTRACTS         AS max_contracts,
    r.OPEN_INT,
    ROUND(r.CLOSE, 2)   AS CLOSE
FROM recent_trades   r
JOIN instruments     i  ON i.instrument_id = r.instrument_id
JOIN exchanges       e  ON e.exchange_id   = i.exchange_id
JOIN expiries        ex ON ex.expiry_id    = r.expiry_id
WHERE r.vol_rank = 1
ORDER BY r.CONTRACTS DESC
LIMIT 20;

/*
OUTPUT 
--- Max CONTRACTS in Last 30 Days ---
 peak_date     SYMBOL exchange_code INSTRUMENT  EXPIRY_DT  STRIKE_PR OPTION_TYP  max_contracts  OPEN_INT    CLOSE
2019-11-14  BANKNIFTY           NSE     OPTIDX 2019-11-14    31500.0         CE        4564524    726720     0.05
2019-11-07      NIFTY           NSE     OPTIDX 2019-11-07    12000.0         CE        1274605    852750    12.55
2019-10-24  BANKNIFTY           NSE     FUTIDX 2019-10-31        0.0         XX         269195   1328280 29180.50
2019-10-31    YESBANK           NSE     FUTSTK 2019-11-28        0.0         XX         215823 142676600    70.25
2019-10-29      NIFTY           NSE     FUTIDX 2019-10-31        0.0         XX         179353  11912925 11795.45
2019-10-22       INFY           NSE     FUTSTK 2019-10-31        0.0         XX          84779  64621200   638.05
2019-10-25       SBIN           NSE     FUTSTK 2019-10-31        0.0         XX          83986  99021000   282.40
2019-10-24 BHARTIARTL           NSE     FUTSTK 2019-10-31        0.0         XX          66343  44137095   373.50
2019-10-29 TATAMOTORS           NSE     FUTSTK 2019-10-31        0.0         XX          64754  31437000   171.90
2019-10-17 IBULHSGFIN           NSE     FUTSTK 2019-10-31        0.0         XX          62762  26944000   192.45
2019-10-29   RELIANCE           NSE     FUTSTK 2019-10-31        0.0         XX          62144  31906000  1465.85
2019-11-08  ICICIBANK           NSE     FUTSTK 2019-11-28        0.0         XX          54549  77739750   488.55
2019-10-23    RBLBANK           NSE     FUTSTK 2019-10-31        0.0         XX          54434  12972000   260.15
2019-11-07  TATASTEEL           NSE     FUTSTK 2019-11-28        0.0         XX          53188  24887877   404.75
2019-11-04       HDFC           NSE     FUTSTK 2019-11-28        0.0         XX          53088  33622750  2191.70
2019-10-18       ZEEL           NSE     FUTSTK 2019-10-31        0.0         XX          48273  26392600   251.00
2019-10-30        TCS           NSE     FUTSTK 2019-10-31        0.0         XX          40845   4481250  2247.10
2019-10-22 BAJFINANCE           NSE     FUTSTK 2019-10-31        0.0         XX          40508   7181250  4050.25
2019-10-25     INDIGO           NSE     FUTSTK 2019-10-31        0.0         XX          40218   3191400  1473.00
2019-10-25        PEL           NSE     FUTSTK 2019-10-31        0.0         XX          37946   5078432  1587.95
*/


-- OI Build-Up / Unwinding Signal Detection
--
-- Classify each trading day as LONG_BUILDUP / SHORT_BUILDUP /
--           SHORT_COVERING / LONG_UNWINDING using price + OI direction.
--           Useful for derivatives desk signal generation.
WITH daily_summary AS (
    SELECT
        t.TIMESTAMP,
        i.SYMBOL,
        ex.OPTION_TYP,
        SUM(t.OPEN_INT)             AS total_oi,
        SUM(t.CHG_IN_OI)            AS net_chg_in_oi,
        SUM(t.CONTRACTS)            AS total_contracts,
        ROUND(AVG(t.CLOSE), 2)      AS avg_close
    FROM trades      t
    JOIN expiries    ex ON ex.expiry_id    = t.expiry_id
    JOIN instruments i  ON i.instrument_id = t.instrument_id
    WHERE i.SYMBOL IN ('NIFTY', 'BANKNIFTY')
      AND i.INSTRUMENT IN ('FUTIDX', 'OPTIDX')
    GROUP BY t.TIMESTAMP, i.SYMBOL, ex.OPTION_TYP
)
SELECT
    TIMESTAMP,
    SYMBOL,
    OPTION_TYP,
    total_oi,
    net_chg_in_oi,
    total_contracts,
    avg_close,
    CASE
        WHEN avg_close > LAG(avg_close) OVER (PARTITION BY SYMBOL, OPTION_TYP ORDER BY TIMESTAMP)
         AND net_chg_in_oi > 0  THEN 'LONG_BUILDUP'
        WHEN avg_close < LAG(avg_close) OVER (PARTITION BY SYMBOL, OPTION_TYP ORDER BY TIMESTAMP)
         AND net_chg_in_oi > 0  THEN 'SHORT_BUILDUP'
        WHEN avg_close > LAG(avg_close) OVER (PARTITION BY SYMBOL, OPTION_TYP ORDER BY TIMESTAMP)
         AND net_chg_in_oi < 0  THEN 'SHORT_COVERING'
        WHEN avg_close < LAG(avg_close) OVER (PARTITION BY SYMBOL, OPTION_TYP ORDER BY TIMESTAMP)
         AND net_chg_in_oi < 0  THEN 'LONG_UNWINDING'
        ELSE 'NEUTRAL'
    END                             AS market_signal
FROM daily_summary
ORDER BY TIMESTAMP DESC, SYMBOL, OPTION_TYP;

/*
OUTPUT:
--- OI Market Signals ---
 TIMESTAMP    SYMBOL OPTION_TYP   total_oi  net_chg_in_oi  total_contracts  avg_close  market_signal
2019-11-15 BANKNIFTY         CE  4749240.0      1043980.0        3499369.0    1596.17  SHORT_BUILDUP
2019-11-15 BANKNIFTY         PE  5976700.0      2272340.0        2960750.0    1623.32   LONG_BUILDUP
2019-11-15 BANKNIFTY         XX  1925460.0       121860.0         208375.0   31157.48   LONG_BUILDUP
2019-11-15     NIFTY         CE 38639700.0      3527100.0        1896199.0    1677.20   LONG_BUILDUP
2019-11-15     NIFTY         PE 53737525.0      4358550.0        1770465.0     472.76  SHORT_BUILDUP
2019-11-15     NIFTY         XX 16482075.0       284250.0         134463.0   11985.30   LONG_BUILDUP
2019-11-14 BANKNIFTY         CE 10414300.0      2092820.0       22235548.0    1649.26   LONG_BUILDUP
2019-11-14 BANKNIFTY         PE 11284980.0      4926960.0       14427138.0    1418.41  SHORT_BUILDUP
2019-11-14 BANKNIFTY         XX  1803600.0        29600.0         220141.0   30879.43   LONG_BUILDUP
2019-11-14     NIFTY         CE 53654925.0      4427475.0        4905473.0    1657.19   LONG_BUILDUP
2019-11-14     NIFTY         PE 62777275.0      9364500.0        3992715.0     473.22  SHORT_BUILDUP
2019-11-14     NIFTY         XX 16197825.0      -169650.0         131982.0   11942.37 SHORT_COVERING
2019-11-13 BANKNIFTY         CE  8321480.0      3523000.0        6718289.0    1627.36  SHORT_BUILDUP
2019-11-13 BANKNIFTY         PE  6358020.0     -1261760.0        5883010.0    1461.56 SHORT_COVERING
2019-11-13 BANKNIFTY         XX  1774000.0      -179040.0         209072.0   30699.03 LONG_UNWINDING
2019-11-13     NIFTY         CE 49227450.0      6993300.0        2841582.0    1656.11  SHORT_BUILDUP
2019-11-13     NIFTY         PE 53412775.0      -818700.0        2434737.0     476.20 SHORT_COVERING
2019-11-13     NIFTY         XX 16367475.0       277875.0         117657.0   11907.15  SHORT_BUILDUP
2019-11-11 BANKNIFTY         CE  4798480.0       379660.0        3860339.0    1750.58   LONG_BUILDUP
2019-11-11 BANKNIFTY         PE  7619780.0      1985400.0        3320971.0    1429.57  SHORT_BUILDUP
2019-11-11 BANKNIFTY         XX  1953040.0       214840.0         171792.0   31211.03   LONG_BUILDUP
2019-11-11     NIFTY         CE 42234150.0      2008875.0        2181628.0    1657.37  SHORT_BUILDUP
2019-11-11     NIFTY         PE 54231475.0      3364050.0        1965152.0     475.79  SHORT_BUILDUP
2019-11-11     NIFTY         XX 16089600.0      -461700.0         108908.0   11987.58 LONG_UNWINDING
*/


-- Daily VAL_INLAKH Turnover + 5-Day Rolling Average by INSTRUMENT
--
-- Track notional turnover trend per instrument type.
--           5-day moving average smooths expiry-week volume spikes.
WITH daily_turnover AS (
    SELECT
        t.TIMESTAMP,
        i.INSTRUMENT,
        SUM(t.VAL_INLAKH)           AS daily_val_inlakh,
        SUM(t.CONTRACTS)            AS daily_contracts,
        SUM(t.OPEN_INT)             AS total_oi
    FROM trades      t
    JOIN instruments i ON i.instrument_id = t.instrument_id
    GROUP BY t.TIMESTAMP, i.INSTRUMENT
)
SELECT
    TIMESTAMP,
    INSTRUMENT,
    ROUND(daily_val_inlakh, 2)      AS VAL_INLAKH,
    daily_contracts,
    total_oi,
    ROUND(
        AVG(daily_val_inlakh) OVER (
            PARTITION BY INSTRUMENT
            ORDER BY TIMESTAMP
            ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
        ), 2
    )                               AS rolling_5d_avg_val_inlakh
FROM daily_turnover
ORDER BY TIMESTAMP DESC, INSTRUMENT;

/*
--- Daily VAL_INLAKH Turnover ---
 TIMESTAMP INSTRUMENT   VAL_INLAKH  daily_contracts     total_oi  rolling_5d_avg_val_inlakh
2019-11-15     FUTIDX   2500321.60         342900.0   18416285.0                 2474798.52
2019-11-15     FUTSTK   5012891.46         872221.0 4341037758.0                 4691349.83
2019-11-15     OPTIDX  73097123.14       10126783.0  103103165.0               133349847.63
2019-11-15     OPTSTK   5683550.51         905170.0 1853897846.0                 4755398.19
2019-11-14     FUTIDX   2523943.68         352204.0   18010225.0                 2433706.44
2019-11-14     FUTSTK   4316117.63         772370.0 4186449163.0                 4673643.59
2019-11-14     OPTIDX 304732311.93       45560874.0  138131480.0               173658460.31
2019-11-14     OPTSTK   4410581.95         735614.0 1767372408.0                 4519757.59
2019-11-13     FUTIDX   2341705.61         326838.0   18151825.0                 2476198.76
2019-11-13     FUTSTK   4630840.17         857334.0 4142088111.0                 4908603.70
2019-11-13     OPTIDX 125320825.80       17877618.0  117319725.0               141116512.02
2019-11-13     OPTSTK   4741264.90         807944.0 1682189340.0                 4668689.27
2019-11-11     FUTIDX   2035061.37         280784.0   18051690.0                 2401141.49
2019-11-11     FUTSTK   3876581.80         749436.0 4092828390.0                 4948390.79
2019-11-11     OPTIDX  81495593.02       11328090.0  108883885.0               132358598.27
2019-11-11     OPTSTK   3863004.56         681940.0 1597537173.0                 4586415.43
2019-11-08     FUTIDX   2972960.34         406416.0   18297950.0                 2405606.26
2019-11-08     FUTSTK   5620318.09        1044148.0 4028637704.0                 5208907.37
2019-11-08     OPTIDX  82103384.25       11323781.0  101145900.0               130003634.02
2019-11-08     OPTSTK   5078589.01         882989.0 1520068574.0                 4763697.88
*/





