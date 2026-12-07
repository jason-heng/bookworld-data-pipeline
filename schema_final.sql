-- =============================================================================
-- schema_final.sql — Base finale BookWorld (SQLite)
--
-- Créée et alimentée par pipeline.py.
--
-- RGPD : les noms et prénoms des clients présents dans sales_raw.csv ne sont
-- PAS stockés ici. Ils ne servent pas à l'indicateur « ventes par pays »
-- (principe de minimisation des données, RGPD art. 5.1.c).
-- =============================================================================

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS sales_by_country;
DROP TABLE IF EXISTS sales;
DROP TABLE IF EXISTS exchange_rates;
DROP TABLE IF EXISTS books;
DROP TABLE IF EXISTS channels;
DROP TABLE IF EXISTS countries;

-- Référentiel pays (issu de bookworld_reference.db, complété si besoin)
CREATE TABLE countries (
    country_code   TEXT PRIMARY KEY CHECK (length(country_code) = 2),
    country_name   TEXT NOT NULL,
    currency_code  TEXT NOT NULL CHECK (length(currency_code) = 3),
    vat_rate       REAL NOT NULL CHECK (vat_rate >= 0 AND vat_rate <= 100),
    region         TEXT NOT NULL,
    is_active      INTEGER NOT NULL CHECK (is_active IN (0, 1)),
    source         TEXT NOT NULL DEFAULT 'reference_db'  -- 'reference_db' ou 'ajout_pipeline'
);

-- Référentiel canaux de vente (issu de bookworld_reference.db)
CREATE TABLE channels (
    channel_code          TEXT PRIMARY KEY,
    channel_name          TEXT NOT NULL,
    channel_group         TEXT NOT NULL,
    acquisition_cost_gbp  REAL NOT NULL CHECK (acquisition_cost_gbp >= 0)
);

-- Catalogue (issu du scraping de la 1re page de books.toscrape.com)
CREATE TABLE books (
    book_id       TEXT PRIMARY KEY,
    title         TEXT NOT NULL UNIQUE,
    price_gbp     REAL NOT NULL CHECK (price_gbp >= 0),
    product_url   TEXT
);

-- Taux de change utilisé pour la conversion (issu de l'API Frankfurter)
CREATE TABLE exchange_rates (
    id               INTEGER PRIMARY KEY,         -- numéro attribué automatiquement par SQLite
    rate_date        TEXT NOT NULL,
    base_currency    TEXT NOT NULL,
    target_currency  TEXT NOT NULL,
    rate             REAL NOT NULL CHECK (rate > 0),
    source           TEXT NOT NULL
);

-- Ventes nettoyées et enrichies. Minimisation RGPD : sans nom ni prénom des clients.
-- Attention : ces données ne sont pas anonymes au sens strict, car order_id permet
-- de retrouver le client dans le fichier brut sales_raw.csv.
CREATE TABLE sales (
    order_id        TEXT PRIMARY KEY,
    order_date      TEXT NOT NULL,                -- format ISO AAAA-MM-JJ
    book_id         TEXT NOT NULL REFERENCES books (book_id),
    country_code    TEXT NOT NULL REFERENCES countries (country_code),
    channel_code    TEXT NOT NULL REFERENCES channels (channel_code),
    quantity        INTEGER NOT NULL CHECK (quantity > 0),
    discount_rate   REAL NOT NULL CHECK (discount_rate >= 0 AND discount_rate <= 1),
    unit_price_gbp  REAL NOT NULL CHECK (unit_price_gbp >= 0),
    revenue_gbp     REAL NOT NULL,
    revenue_eur     REAL NOT NULL
);

CREATE INDEX idx_sales_country ON sales (country_code);

-- Indicateur métier exposé par l'API
CREATE TABLE sales_by_country (
    country_code       TEXT PRIMARY KEY REFERENCES countries (country_code),
    country_name       TEXT NOT NULL,
    total_orders       INTEGER NOT NULL,
    total_quantity     INTEGER NOT NULL,
    total_revenue_gbp  REAL NOT NULL,
    total_revenue_eur  REAL NOT NULL
);
