-- Owner-only additive grant for the existing shopsmart_app role.
-- Apply only after confirming the target branch and authorized release/rollback.
-- Tested on isolated Neon staging: no application data is changed.
GRANT DELETE ON TABLE public.workspaces, public.user_preferences TO shopsmart_app;
-- Manual rollback if needed: REVOKE DELETE ON TABLE public.workspaces, public.user_preferences FROM shopsmart_app;
