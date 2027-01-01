# ShopSmart AI — Agent Rules

Original ShopSmart rules, inspired by the general ideas in ECC
(github.com/affaan-m/ECC, MIT): specialized roles, plan-first,
test-driven changes, security-first review, persistent project memory,
and token/context economy. No ECC code, hooks, MCP config, or installer
is used here. Full workflow: `docs/dev-workflow/README.md`.

## Non-negotiables

- Production (`main`, shopsmartai-app.vercel.app, Render
  `shopsmartai-backend`) changes only with explicit owner approval.
  Work on a branch, verify on preview/staging first.
- Never fabricate products, prices, reviews, retailer offers, test
  results, or performance scores. Historical catalog prices are
  labelled "Old saved (historical) price"; retailer offers/reviews
  are 0 until authorized feeds exist. Secure Pay stays disabled
  until provider + merchant setup is approved.
- Never commit or print secrets. Credentials go through secure
  entry / host dashboards only. A pasted credential is exposed:
  rotate it, do not reuse it.
- No production data deletion or mass update without approval,
  backup, dry-run manifest, and rollback plan.
- Preserve: quiet light ivory theme, muted gold, borderless,
  chat-first opening (panels/settings hidden by default),
  plain-language chat (What I found / Why / Price note / Next step),
  validated generative-UI registry (no arbitrary HTML/JS from LLM).
- Free Render tier is the default; prove caching/TTL fixes before
  suggesting a paid upgrade.

## Roles (pick one per task, do not stack all)

| Role | Use for | Must produce |
|---|---|---|
| planner | multi-file features, specs | sequenced queue, risks, gates |
| backend | FastAPI, catalog, ranking, chat logic | tests + audit evidence |
| frontend | Vite UI, chat components, theme | frontend tests + preview check |
| security-reviewer | auth, CORS, headers, secrets, deps | scan output, findings list |
| verifier | pre-merge / pre-promotion | checklist in docs/dev-workflow |
| doc-updater | README, docs, memory notes | dated, evidence-linked notes |

## Working loop

1. Read before judging: live site, repo, attached files, latest docs.
2. One queue: fold overlapping specs into one sequence; latest owner
   decision overrides a pasted spec.
3. Regression test for every defect fixed; run the full relevant
   suite after fixing any failure and report the real count.
4. Verify live on preview/staging (exact commit), not only tests.
5. Report: running / queued / blocked, evidence, remaining gates.
   Label verified / partial / blocked / untested honestly.

## Commands

- Full local verification: `python3 scripts/dev_verify.py`
- Security scan (read-only): `python3 scripts/security_scan.py`
- Backend tests: `python3 -m pytest tests -q`
  (known: 1 optional semantic-deps failure without numpy/sklearn)
- Frontend: `cd frontend && npm run check && npm test && npm run build`
- Catalog audit: `python3 scripts/audit_27_categories.py`

## Context / token economy

- Read the smallest relevant files first; grep before opening big files.
- Keep one durable verification note per pass instead of re-deriving
  state from chat. Summarize long tool output; keep IDs, counts, URLs.
- Do not paste whole specs back; reference the doc and the delta.
