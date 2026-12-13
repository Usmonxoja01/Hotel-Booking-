-- Payments database: the guests' money, kept apart from the hotel database (P12b).
CREATE TABLE payments (
    id             bigserial PRIMARY KEY,
    reservation_id text NOT NULL UNIQUE,
    amount_eur     integer NOT NULL CHECK (amount_eur > 0),
    status         text NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now()
);
