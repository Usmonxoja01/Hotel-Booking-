-- Hotel database (primary). Runs once, when the container is first created.
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE ROLE replicator WITH REPLICATION LOGIN PASSWORD 'replicator';   -- P12: the replica connects as this role

CREATE TABLE rooms (
    id              text PRIMARY KEY,
    kind            text NOT NULL,
    price_per_night integer NOT NULL
);
INSERT INTO rooms VALUES ('R7', 'standard', 90), ('R8', 'deluxe', 140);

-- P09: ids R101, R102, ... come from a sequence so that two app copies never pick the same id.
CREATE SEQUENCE reservation_id_seq START 101;

CREATE TABLE reservations (
    id              text PRIMARY KEY,
    guest_name      text NOT NULL,
    guest_email     text NOT NULL,
    room            text NOT NULL REFERENCES rooms(id),
    check_in        date NOT NULL,
    check_out       date NOT NULL,
    status          text NOT NULL CHECK (status IN ('Pending', 'Confirmed', 'Cancelled')),
    special_request text NOT NULL DEFAULT '',
    special_vector  jsonb NOT NULL DEFAULT '{}',          -- P12c: one counter per machine
    CHECK (check_out > check_in),
    -- P09 step 7: the rule "one room, one night, at most one guest" lives in the database.
    -- No code path can bypass it. Check-out day is free for the next guest: range is [check_in, check_out).
    CONSTRAINT no_double_booking EXCLUDE USING gist (
        room WITH =,
        daterange(check_in, check_out, '[)') WITH &&
    ) WHERE (status <> 'Cancelled')
);

-- P11: one row per Idempotency-Key. The key is the primary key, so a second request with the same key collides.
CREATE TABLE idempotency_keys (
    key            text PRIMARY KEY,
    request_hash   text NOT NULL,
    reservation_id text,
    created_at     timestamptz NOT NULL DEFAULT now()
);

-- P12b: the coordinator's written-down decisions (two-phase commit).
CREATE TABLE decisions (
    gid        text PRIMARY KEY,
    decision   text NOT NULL CHECK (decision IN ('commit', 'rollback')),
    decided_at timestamptz NOT NULL DEFAULT now()
);

-- P12c: the outbox, the saga log, the email service's mailbox, the in-tray and the clash list.
CREATE TABLE outbox (
    id         bigserial PRIMARY KEY,
    topic      text NOT NULL,
    payload    jsonb NOT NULL,
    published  boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX outbox_unpublished ON outbox (id) WHERE NOT published;

CREATE TABLE saga_runs (
    reservation_id text PRIMARY KEY,
    state          text NOT NULL,        -- Held | Charged | Done | Declined | Expired | NeedsHuman
    payment_ref    text,
    started_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE emails (
    message_id text PRIMARY KEY,         -- the email service skips a message id it has already handled
    to_addr    text NOT NULL,
    body       text NOT NULL,
    sent_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE intray (
    id             bigserial PRIMARY KEY,
    kind           text NOT NULL,
    reservation_id text NOT NULL,
    detail         text NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE clashes (
    id             bigserial PRIMARY KEY,
    reservation_id text NOT NULL,
    kept_value     text NOT NULL,
    kept_vector    jsonb NOT NULL,
    other_value    text NOT NULL,
    other_vector   jsonb NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now()
);
