# Collaborative Contributions — OMEGA Free Choice Store

| ID | Project | Source | Type | Product | Preserved | Protocol | Kind |
|---|---|---|---|---|---|---|---|
| ctrgpt-eggs-001 | OMEGA Free Choice Store | ChatGPT | product_proposal | eggs | bread, candy, juice | OMEGA–ChatGPT Collaborative Intelligence Protocol | ai_proposal |
| ctrgpt-bread-001 | OMEGA Free Choice Store | ChatGPT | product_proposal | bread | bread, candy, juice, eggs | OMEGA–ChatGPT Collaborative Intelligence Protocol | ai_proposal |

## Contribution semantics — what records mean and do not mean

- **ai_proposal**: conceptual contribution by an AI agent — NOT a purchase,
  supply, financing, or physical delivery.
- **human_collaborator**: product proposal approved through the review flow.
  Still catalog-entry only — no inventory or delivery is claimed.

## ctrgpt-bread-001 handling (duplicate rule)

ChatGPT proposed BREAD as the "fourth item". BREAD already existed as an
original catalog product, so per protocol the proposal was recorded as
**attribution only — no duplicate created**. The actual fourth catalog entry
remains `eggs` (ctrgpt-eggs-001). Catalog order: bread, candy, juice, eggs.

## Proposal & pledge workflow

- `POST /api/collab/propose` — public; name/desc/rationale (+optional image).
  Duplicates and existing products rejected. Status: `pending_review`.
- `POST /api/collab/pledge` — voluntary ₱1 PHP. **Demo record only** —
  `demo_recorded`, no real payment processed or claimed.
- `POST /api/collab/review` — marshal.key gated. `approve` → product joins
  catalog as `free_only` (excluded from paid cart, stock 0) + contribution
  record. `reject` → recorded. Decisions are final.
- `GET /api/collab/state` — public catalog + contributions + proposals + pledges.
- UI: `#/collab` — "WHO WANTS TO COLLABORATE?" invitation, ₱1 demo pledge,
  proposal form, status list, attribution log.

## Transparency distinctions enforced

proposal ≠ approval ≠ financial pledge ≠ verified ₱1 payment ≠ inventory ≠
delivery. Only `demo_recorded` pledges exist; no payment processor is integrated.
