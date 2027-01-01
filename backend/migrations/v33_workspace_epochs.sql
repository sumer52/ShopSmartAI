-- Owner-only migration. Execute on the intended isolated staging database first.
-- Retain this compact generation marker after shopping deletion to reject stale writes.
CREATE TABLE IF NOT EXISTS public.workspace_epochs (
  user_id TEXT PRIMARY KEY,
  epoch TEXT NOT NULL
);
GRANT SELECT, INSERT, UPDATE ON TABLE public.workspace_epochs TO shopsmart_app;
-- Never grant DELETE to runtime; clearing the barrier can admit stale writes.
-- No rows in existing tables are modified. A coordinated code rollback may leave this table intact.
