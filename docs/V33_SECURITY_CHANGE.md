# Local verification checkpoint — 2026-12-28
- 98 unit/API tests, 98 passed, local isolated SQLite; includes adversarial guest/session erasure requests.
- `node --check frontend/app.js` passed.
- Prior initial regression failure was a direct Python route test that lacked the new Request argument; fixed invocation, expected results unchanged.
- Run: `python -m unittest discover -s tests -p 'test_*.py'` and `node --check frontend/app.js`.
- New headers: X-ShopSmart-Guest (64 lowercase hex), X-ShopSmart-Workspace-Epoch (32 lowercase hex, signed workspace mutations). Missing epoch: 428; stale epoch: 409; wrong session owner: 403; missing/deleted session: 404. New frontend obtains these automatically. Existing detached guest records require a separately authorized retention policy.
- Staging/hosted PostgreSQL migration, real auth, hosted browser and release verification remain pending at this checkpoint. Production untouched, NO-GO.
