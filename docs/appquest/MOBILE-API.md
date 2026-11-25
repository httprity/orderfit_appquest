# Standalone mobile API

The standalone FastAPI service owns the mobile OpenAPI schema. The table covers
the first live milestone. [System design](SYSTEM-DESIGN.md) describes its scope.

| Method and path under `/api/v1` | Contract |
|---|---|
| POST `/auth/mobile/signin` | Email and password → opaque token and session. New sign-in creates a new session. |
| GET `/auth/me` | Bearer session → user identity and current business memberships. |
| POST `/auth/signout` | Revoke the presented Bearer token. Repeated requests with the same token return 204. |
| GET `/businesses/{business_id}/customers` | List customers in the selected business. |
| POST `/businesses/{business_id}/orders` | Save one complete draft. Owner, risk officer or commercial lead. Requires a UUID `Idempotency-Key`. |
| GET `/businesses/{business_id}/orders` | List up to 25 saved drafts for a current member, newest order dates first. |
| GET `/businesses/{business_id}/orders/{order_id}` | Read the saved order. |

A user ID and business ID are UUIDs. Business access requires current
membership. Invalid or expired sessions return 401. A missing membership or
insufficient role returns 403 and an unknown in-scope resource returns 404.
Errors use `{"error":{"code":"…","message":"…"}}`. Login failures use a generic
message. The server admits a bounded number of sign-in attempts before verifying
passwords and returns 429 with `Retry-After` when the limit is reached. Passwords
use Argon2id. Session tokens expire after eight hours or 30 minutes of inactivity.
Auth responses use `Cache-Control: no-store`.

Order dates use ISO calendar dates. Amounts are positive BDT minor units encoded
as decimal strings. Payment days are counted from the order date. The optional
supplier cost requires its own date. The server resolves opening cash and the
cash reserve during review from business records.

```json
{
  "public_ref": "PO-0841",
  "customer_id": "177ab512-7925-469b-8a28-87e0f9414424",
  "order_date": "2026-11-25",
  "delivery_date": "2026-12-14",
  "payment_days": 45,
  "order_value_minor": "360000000",
  "supplier_cost": {"amount_minor": "90000000", "event_date": "2026-12-01"}
}
```

Dates before the order date, amounts sent as JSON numbers, and client-supplied
cash and reserve fields are invalid. A customer from another business is
unavailable. An exact draft retry by the same actor and business returns the
same resource, and a different payload for that key returns 409.

The order list returns `{"items": [OrderView], "next_cursor": UUID or null}`.
Use `?cursor=<next_cursor>` to continue. Drafts with the same order date sort
by descending ID. A cursor outside the current business returns 404.

## Mobile client inventory

Paths in this table omit `/api/v1`. `{b}` means business ID and `{o}` means
the order ID. The client still calls legacy routes for screens that have not
migrated to the standalone API.

| Screen or workflow | Current client calls | Standalone status |
|---|---|---|
| Session | `signIn`, `me`, `signOut` | Available using the standalone schema |
| Overview | Live app links to Orders | Overview and profile reads remain pending |
| Orders | `orders`, `createOrder`, `order` | Live users can list, save and read drafts through the standalone API. Reopening a previously confirmed order for editing remains pending. |
| Review and verdict | `review`, `confirm`, `evaluate`, `evaluation`, `catalogue`, `series`, `operation` | Missing. Agree result fields with Samprity under EN-08. |
| What-if | `fork`, `whatif`, `applyWhatif` | Missing |
| Message draft and review | `draft`, `preparation`, `messages`, `reviewMessage` | Missing. First milestone targets one deterministic customer email. |
| Approval | `prepareBundle`, `stepUp`, `approve`, `execute`, `execution` | Missing under BE-02 |
| Reply thread | `intakeReply`, `reviewReply` | Missing |
| Cash | `cashFlow`, `cashEvents`, `createCashEvent`, `constraints` | Missing cash and reserve reads and writes. Receipt and cheque lifecycle is BE-10. |
| Records | `mobileCustomers`, `payees`, `offers`, `members`, `audit`, `notifications` | The draft form and customer register share the standalone customer list. Other reads are pending. |

Advanced Order Fitting, the advance policy, saving plans, and self-service
registration have no standalone endpoint. Applink has its own
[proposed contract](APPLINK-INTEGRATION.md).

From `backend/`, export the standalone schema and generate the types consumed
by mobile auth.

```sh
uv run --locked python -c "from orderfit_mobile.api.main import app; import json; from pathlib import Path; Path('.venv/mobile-openapi.json').write_text(json.dumps(app.openapi()), encoding='utf-8')"
npm exec --yes --package=openapi-typescript@7.10.1 -- openapi-typescript .venv/mobile-openapi.json -o ../mobile/src/lib/api/mobile-generated-api.d.ts
```

The mobile app's `generated-api.d.ts` still supplies the older screen bindings.
Migrate each screen to the standalone generated types with its backend slice.

## Remaining contract work

### Review and verdict

Review resolves a dated opening balance, existing obligations, and a reserve
policy revision from the business. Confirmation binds the order revision and
those exact inputs. Changed terms, obligations, or reserve require fresh review.
If a required input or coverage is missing, return a finding for the user to
resolve before evaluation. The engine owns the persisted verdict and cash series.
Evaluation recovery must return the same operation for an exact retry.

### First sandbox approval

Prepare one customer email from a current, feasible engine option using a
deterministic template. Show the recipient, channel, and complete preview.
The demo uses the owner role and a synthetic email address. Server authorization
must enforce the applicable approval policy independently of the screen.

| Boundary | Expected behavior |
|---|---|
| Bundle | Bind business, order and financial revisions, evaluation and option, recipient, exact content, purpose, expiry, and sandbox mode. |
| Password step-up | Check the current session, approver permission, password, and bundle freshness. Issue a short-lived grant bound to this user, session, business, purpose, and bundle. |
| Approval | Consume the grant in the same transaction that records the approval. Reuse the original approval for an exact retry. Reject stale, expired, or cross-business grants. |
| Sandbox dispatch | Check that the exact approved bundle is still current. Persist one simulated dispatch receipt and audit evidence. Two retries must recover the same dispatch. |

The phone needs distinct states for ready to review, approved, dispatch pending,
and dispatch recorded. If the dispatch outcome is unknown after a timeout, read
the saved run before enabling a new action. The negotiation and approval screens
must show the same channel.
