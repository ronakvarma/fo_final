
-- exchanges lookup table
CREATE TABLE IF NOT EXISTS exchanges (
    exchange_id   SERIAL        PRIMARY KEY,
    exchange_code VARCHAR(10)   NOT NULL UNIQUE,   -- 'NSE' | 'BSE' | 'MCX'
    exchange_name VARCHAR(100)  NOT NULL,
    country       VARCHAR(50)   DEFAULT 'India',
    timezone      VARCHAR(50)   DEFAULT 'Asia/Kolkata',
    created_at    TIMESTAMP     DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO exchanges (exchange_code, exchange_name) VALUES
    ('NSE', 'National Stock Exchange of India'),
    ('BSE', 'Bombay Stock Exchange'),
    ('MCX', 'Multi Commodity Exchange')
ON CONFLICT (exchange_code) DO NOTHING;


-- instruments table
--    INSTRUMENT values from CSV: FUTIDX | FUTSTK | OPTIDX | OPTSTK
CREATE TABLE IF NOT EXISTS instruments (
    instrument_id   SERIAL        PRIMARY KEY,
    exchange_id     INT           NOT NULL REFERENCES exchanges(exchange_id),
    SYMBOL          VARCHAR(30)   NOT NULL,
    INSTRUMENT      VARCHAR(10)   NOT NULL,   -- FUTIDX | FUTSTK | OPTIDX | OPTSTK
    asset_class     VARCHAR(20)   NOT NULL,   -- INDEX | EQUITY | COMMODITY
    lot_size        INT           NOT NULL DEFAULT 1,
    is_active       BOOLEAN       DEFAULT TRUE,
    created_at      TIMESTAMP     DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (exchange_id, SYMBOL, INSTRUMENT)
);

-- Doc requirement: "Index symbol and exchange for time-series queries"
CREATE INDEX IF NOT EXISTS idx_instruments_symbol
    ON instruments (SYMBOL);
CREATE INDEX IF NOT EXISTS idx_instruments_exchange
    ON instruments (exchange_id);
CREATE INDEX IF NOT EXISTS idx_instruments_type
    ON instruments (INSTRUMENT);


-- expiries table for contract identites
--    OPTION_TYP = 'CE' | 'PE' for options;  'XX' for futures (CSV convention)
--    STRIKE_PR  = actual strike for options;   0  for futures (CSV convention)
CREATE TABLE IF NOT EXISTS expiries (
    expiry_id     SERIAL        PRIMARY KEY,
    instrument_id INT           NOT NULL REFERENCES instruments(instrument_id),
    EXPIRY_DT     DATE          NOT NULL,
    STRIKE_PR     NUMERIC(12,2) NOT NULL DEFAULT 0,
    OPTION_TYP    VARCHAR(2)    NOT NULL DEFAULT 'XX',
    expiry_type   VARCHAR(10)   DEFAULT 'MONTHLY',   -- WEEKLY | MONTHLY | QUARTERLY
    created_at    TIMESTAMP     DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (instrument_id, EXPIRY_DT, STRIKE_PR, OPTION_TYP)
);

CREATE INDEX IF NOT EXISTS idx_expiries_instrument ON expiries (instrument_id);
CREATE INDEX IF NOT EXISTS idx_expiries_date       ON expiries (EXPIRY_DT);
CREATE INDEX IF NOT EXISTS idx_expiries_strike     ON expiries (STRIKE_PR);
CREATE INDEX IF NOT EXISTS idx_expiries_option     ON expiries (OPTION_TYP);


-- trades table for fact data
--    PARTITION STRATEGY (assignment requirement):
--    "Partition Trades table by expiry_dt or exchange"
--    → Partitioned by EXPIRY_DT range; each monthly expiry cycle
--      is a natural query boundary for option chain analytics.
--    → Alternative: partition by TIMESTAMP (trade date) shown as comment.
CREATE TABLE IF NOT EXISTS trades (
    trade_id      BIGSERIAL     PRIMARY KEY,
    expiry_id     INT           NOT NULL REFERENCES expiries(expiry_id),
    instrument_id INT           NOT NULL REFERENCES instruments(instrument_id),
    TIMESTAMP     DATE          NOT NULL,          -- trade date (CSV column name preserved)
    OPEN          NUMERIC(14,4),
    HIGH          NUMERIC(14,4),
    LOW           NUMERIC(14,4),
    CLOSE         NUMERIC(14,4),
    SETTLE_PR     NUMERIC(14,4),
    CONTRACTS     BIGINT        DEFAULT 0,
    VAL_INLAKH    NUMERIC(18,4) DEFAULT 0,
    OPEN_INT      BIGINT        DEFAULT 0,
    CHG_IN_OI     BIGINT        DEFAULT 0,
    created_at    TIMESTAMP     DEFAULT CURRENT_TIMESTAMP
) PARTITION BY RANGE (TIMESTAMP);

-- Monthly partitions – extend as needed for your dataset date range
-- Kaggle dataset: Aug–Oct 2019
CREATE TABLE IF NOT EXISTS trades_2019_08 PARTITION OF trades
    FOR VALUES FROM ('2019-08-01') TO ('2019-09-01');
CREATE TABLE IF NOT EXISTS trades_2019_09 PARTITION OF trades
    FOR VALUES FROM ('2019-09-01') TO ('2019-10-01');
CREATE TABLE IF NOT EXISTS trades_2019_10 PARTITION OF trades
    FOR VALUES FROM ('2019-10-01') TO ('2019-11-01');
-- Catch-all for any other months in the dataset
CREATE TABLE IF NOT EXISTS trades_overflow PARTITION OF trades
    FOR VALUES FROM ('2019-01-01') TO ('2019-08-01');
CREATE TABLE IF NOT EXISTS trades_future PARTITION OF trades
    FOR VALUES FROM ('2019-11-01') TO ('2030-01-01');

-- Alternative: Partition by EXPIRY_DT (use this instead if preferred)
-- CREATE TABLE trades_expiry_2019_08 PARTITION OF trades
--     FOR VALUES FROM ('2019-08-01') TO ('2019-09-01');
-- CREATE TABLE trades_expiry_2019_09 PARTITION OF trades
--     FOR VALUES FROM ('2019-09-01') TO ('2019-10-01');
-- CREATE TABLE trades_expiry_2019_10 PARTITION OF trades
--     FOR VALUES FROM ('2019-10-01') TO ('2019-11-01');


-- trades indexes
--    Doc requirement: "Index timestamp, symbol, and exchange"

-- Composite B-tree: instrument (carries SYMBOL+EXCHANGE via FK) + TIMESTAMP
-- Serves: WHERE instrument_id = X AND TIMESTAMP BETWEEN ...
CREATE INDEX IF NOT EXISTS idx_trades_instrument_date
    ON trades (instrument_id, TIMESTAMP DESC);

-- BRIN on TIMESTAMP: ~200KB vs ~500MB B-tree at 10M rows.
-- Effective because rows are ingested in chronological order.
CREATE INDEX IF NOT EXISTS idx_trades_timestamp_brin
    ON trades USING BRIN (TIMESTAMP) WITH (pages_per_range = 128);

-- Covering index: avoids heap fetch for OI/volume aggregation queries.
-- Serves Q1 (CHG_IN_OI ranking) and Q5 (max CONTRACTS) without touching heap.
CREATE INDEX IF NOT EXISTS idx_trades_oi_covering
    ON trades (instrument_id, TIMESTAMP DESC)
    INCLUDE (OPEN_INT, CHG_IN_OI, CONTRACTS);

-- FK index for JOIN trades → expiries
CREATE INDEX IF NOT EXISTS idx_trades_expiry
    ON trades (expiry_id, TIMESTAMP DESC);
