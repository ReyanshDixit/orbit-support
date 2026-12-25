CREATE TABLE tenants (
    slug text PRIMARY KEY,
    revision bigint NOT NULL DEFAULT 0
);
CREATE TABLE accounts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant text NOT NULL REFERENCES tenants,
    username text NOT NULL,
    role text NOT NULL CHECK (role IN ('customer','staff')),
    password_hash text NOT NULL,
    revision bigint NOT NULL DEFAULT 0,
    UNIQUE (tenant,username),
    UNIQUE (tenant,id)
);
CREATE TABLE sessions (
    digest text PRIMARY KEY,
    account bigint NOT NULL REFERENCES accounts ON DELETE CASCADE,
    expires timestamptz NOT NULL
);
CREATE INDEX session_expiry ON sessions(expires);
CREATE TABLE tickets (
    id text PRIMARY KEY,
    tenant text NOT NULL,
    owner bigint NOT NULL,
    body text NOT NULL,
    created timestamptz NOT NULL DEFAULT now(),
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','answered','closed')),
    FOREIGN KEY (tenant,owner) REFERENCES accounts(tenant,id),
    UNIQUE (tenant,owner,id)
);
CREATE INDEX queue_order ON tickets(tenant,created DESC);
CREATE INDEX customer_order ON tickets(tenant,owner,created DESC);
CREATE TABLE replies (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant text NOT NULL,
    owner bigint NOT NULL,
    ticket text NOT NULL,
    body text NOT NULL,
    created timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant,owner,ticket) REFERENCES tickets(tenant,owner,id) ON DELETE CASCADE
);
CREATE INDEX reply_order ON replies(ticket,id);
