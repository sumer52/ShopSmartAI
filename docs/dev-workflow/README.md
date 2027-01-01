# ShopSmart Dev Workflow (ECC-inspired, original)

Adopted ideas from ECC (affaan-m/ECC, MIT, v2.2.3 inspected
2027-01-01: 72 agents, 330 skills, 99 commands, hooks, MCP configs,
installers): role specialization, plan-before-execute, TDD,
security-first review, persistent memory, verification loops,
context economy.

Rejected, and why:
- Installers / hooks / MCP configs / npm packages: untrusted code
  execution and broad local access; not needed for this repo.
- Copying its agents/skills/rules wholesale: 71 MB, generic,
  conflicts with ShopSmart's settled decisions (theme, plain
  language, free tier, honest retailer limits).
- Continuous-learning / instinct memory daemons: opaque state;
  ShopSmart keeps dated docs + explicit memory notes instead.
- Paid/hosted tiers and sponsor integrations: no owner approval.

## Verification checklist (before merge, and again before promotion)

- [ ] Branch from current `main`; production untouched
- [ ] `python3 scripts/dev_verify.py` green (or failures explained)
- [ ] `python3 scripts/security_scan.py` clean
- [ ] Backend suite count recorded; frontend check/test/build recorded
- [ ] Preview/staging serves the exact commit; exercise the changed
      flow live (search, chat, compare, deep link as relevant)
- [ ] Catalog claims checked: 45,650 / 27 unless a manifest says else
- [ ] No fabricated retailer/review/price-history data; labels intact
- [ ] Rollback recorded (previous Vercel + Render deployment IDs)
- [ ] Owner approval before production promotion / DB write / spend

## Security scanning

`scripts/security_scan.py` is read-only: greps tracked text files for
secret-shaped strings and risky patterns (hardcoded tokens, eval,
dangerously-set HTML, wildcard CORS with credentials), and prints
dependency-audit commands to run manually (`pip-audit`,
`npm audit`) — it never installs anything or sends data anywhere.
Findings are leads to review, not proof of a vulnerability.

## Memory

Durable state lives in dated docs (`docs/*_VERIFICATION.md`,
`docs/PROMOTION_CHECKLIST.md`) with commit, checks, and open gates —
so a new session resumes from evidence, not chat memory.

## Token / context budget

- Start from `AGENTS.md` + the one relevant doc; expand only on need.
- Prefer targeted tests during iteration, full suite once at the end.
- Keep reports short: verdict, evidence counts, blockers, next choice.
