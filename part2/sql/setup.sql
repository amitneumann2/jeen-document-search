-- Part 2 database setup: support_requests table + read-only role for Langflow.
--
-- Run from the repo root (reads LANGFLOW_RO_PASSWORD from .env without printing it):
--   set -a; source .env; set +a
--   docker exec -i -e LANGFLOW_RO_PASSWORD jeen-pgvector \
--     psql -U jeen -d jeen_docs -v ON_ERROR_STOP=1 < part2/sql/setup.sql
--
-- Safe to re-run: it resets support_requests to the 5 sample rows and
-- re-applies the role's password and privileges.

\set ON_ERROR_STOP on

-- The password comes from the environment, so it is never stored in this file.
-- (`docker exec -e NAME` copies the variable from the host shell; \getenv needs psql 15+.)
\getenv ro_password LANGFLOW_RO_PASSWORD
\if :{?ro_password}
\else
  DO $$ BEGIN RAISE EXCEPTION 'LANGFLOW_RO_PASSWORD is not set in the environment'; END $$;
\endif

BEGIN;

-- ---------------------------------------------------------------------------
-- Table + sample data: copied exactly from the assignment.
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS support_requests;

CREATE TABLE support_requests (
    id SERIAL PRIMARY KEY,
    customer_name VARCHAR(100),
    email VARCHAR(255),
    category VARCHAR(100),
    priority VARCHAR(50),
    status VARCHAR(50),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO support_requests
(customer_name, email, category, priority, status)
VALUES
('John Smith', 'john@example.com', 'Login Issue', 'High', 'Open'),
('Sarah Cohen', 'sarah@example.com', 'Billing', 'Medium', 'In Progress'),
('David Levi', 'david@example.com', 'Technical Support', 'Low', 'Closed'),
('Emma Johnson', 'emma@example.com', 'Account Access', 'High', 'Open'),
('Michael Brown', 'michael@example.com', 'Subscription', 'Medium', 'Open');

-- ---------------------------------------------------------------------------
-- Read-only role used by Langflow's SQL Database tool.
-- The LLM writes the SQL, so the database itself must make writes impossible:
-- the role may only SELECT from support_requests and cannot see document_chunks.
-- ---------------------------------------------------------------------------
SELECT 'CREATE ROLE langflow_ro'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'langflow_ro')
\gexec

ALTER ROLE langflow_ro WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT
    PASSWORD :'ro_password';

-- Start from zero (covers document_chunks and any table added later), then grant the minimum.
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM langflow_ro;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM langflow_ro;

GRANT CONNECT ON DATABASE jeen_docs TO langflow_ro;
GRANT USAGE ON SCHEMA public TO langflow_ro;
GRANT SELECT ON support_requests TO langflow_ro;

COMMIT;
