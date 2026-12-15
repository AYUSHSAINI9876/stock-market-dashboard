-- Portfolio Manager schema (PostgreSQL).
-- Applied automatically by docker-compose (mounted into /docker-entrypoint-initdb.d);
-- the API also runs SQLAlchemy create_all() on startup, which is idempotent.

CREATE TABLE IF NOT EXISTS tickers (
    symbol        VARCHAR(12)  PRIMARY KEY,
    name          VARCHAR(120),
    in_watchlist  BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS positions (
    id           SERIAL        PRIMARY KEY,
    symbol       VARCHAR(12)   NOT NULL REFERENCES tickers(symbol) ON DELETE CASCADE,
    quantity     NUMERIC(18,4) NOT NULL CONSTRAINT ck_positions_quantity_positive CHECK (quantity > 0),
    entry_price  NUMERIC(18,4) NOT NULL CONSTRAINT ck_positions_entry_price_positive CHECK (entry_price > 0),
    opened_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_positions_symbol ON positions(symbol);

CREATE TABLE IF NOT EXISTS alerts (
    id               SERIAL        PRIMARY KEY,
    symbol           VARCHAR(12)   NOT NULL REFERENCES tickers(symbol) ON DELETE CASCADE,
    condition        VARCHAR(5)    NOT NULL CONSTRAINT ck_alerts_condition CHECK (condition IN ('above', 'below')),
    target_price     NUMERIC(18,4) NOT NULL CONSTRAINT ck_alerts_target_positive CHECK (target_price > 0),
    is_active        BOOLEAN       NOT NULL DEFAULT TRUE,
    triggered_at     TIMESTAMPTZ,
    triggered_price  NUMERIC(18,4),
    notified         BOOLEAN       NOT NULL DEFAULT FALSE,  -- fired-alert notification delivered to UI
    created_at       TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_alerts_symbol ON alerts(symbol);
-- The alert worker only ever scans active alerts.
CREATE INDEX IF NOT EXISTS ix_alerts_active ON alerts(symbol) WHERE is_active;
