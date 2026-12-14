CREATE TABLE IF NOT EXISTS deliveries (
    source text NOT NULL,
    delivery_id text NOT NULL,
    received_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (source, delivery_id)
);
CREATE TABLE IF NOT EXISTS workflows (
    workflow_id text PRIMARY KEY,
    team text NOT NULL,
    ticket text NOT NULL,
    status text NOT NULL DEFAULT 'running',
    attempt integer NOT NULL DEFAULT 1,
    repo text,
    pr_number integer,
    ticket_hash text
);
CREATE TABLE IF NOT EXISTS runs (
    id bigserial PRIMARY KEY,
    team text NOT NULL,
    ticket text NOT NULL,
    stage text NOT NULL,
    model text NOT NULL,
    input_tokens integer NOT NULL,
    output_tokens integer NOT NULL,
    cost_usd double precision,
    result text NOT NULL,
    at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS a2a_tasks (
    task_id text PRIMARY KEY,
    workflow_id text,
    caller text NOT NULL,
    rejection text
);
