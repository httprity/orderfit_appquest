# 02: Run a what-if preview from the mobile app

**What to build:** Let an authorized user ask how different payment terms would affect a confirmed order and see an engine-calculated comparison. Use the existing edit, confirmation, and evaluation workflow to adopt new terms. See the [integration spec](../spec.md).

**Blocked by:** None (can start immediately).

**Status:** resolved

Category: enhancement

- [x] The order-scoped API authenticates and authorizes the caller and loads the current confirmed snapshot on the server. It validates snapshot identity, input version, financial revision, and applicable forecast freshness before computation and again before returning a successful comparison. Provider work runs outside the database transaction.
- [x] The mobile app shows the interpretation, applied changes, comparison when available, and accurate provenance. It distinguishes clarification, unsupported requests, failures, template fallback, and stale-input refresh. Only live provenance displays **AI live**.
- [x] Preview leaves the order, confirmed snapshot, and live evaluation unchanged. The provider receives only the question and interpretation instructions. Routine logs omit raw questions, and the app tells users their question may be sent to the provider in live mode.
- [x] Verify the public API with a fake provider, including missing inputs, unauthorized and cross-tenant requests, stale inputs at admission, and a financial revision change while the request is running. Exercise the comparison and fallback in the app.

## Answer

Implemented on `ticket/mfei-02` (`96fdb44`) and merged into `feat/mobile-financial-engine-integration` (`aee007d`):

- **Implementation:**
  - Added order-scoped `POST /v1/orders/{order_id}/what-if` route (`backend/orderfit_mobile/api/routes/whatifs.py`, registered in `backend/orderfit_mobile/api/main.py`) and service (`backend/orderfit_mobile/services/whatifs.py`) that authenticates/authorizes the caller, loads the current confirmed snapshot on the server, validates snapshot identity, input version, financial revision, and forecast freshness before and after provider/engine work, runs provider interpretation outside any database transaction, and leaves the order, confirmed snapshot, and live evaluation unchanged.
  - Added mobile API types/client (`mobile/src/lib/api/orderfit.ts`), hook (`mobile/src/lib/api/hooks.ts`), i18n strings (`mobile/src/lib/i18n.tsx`), and `WhatIfPreview` component (`mobile/src/components/WhatIfPreview.tsx`) wired into `mobile/src/app/(app)/deals/[id]/negotiate.tsx` and `mobile/src/components/StandaloneOrderDraft.tsx` to display interpretation, applied changes, comparison, accurate provenance (`AI live` only for live provenance), clarification/unsupported/failure/template-fallback/stale-input states, and live-mode disclosure.
  - Added PostgreSQL integration and OpenAPI contract coverage in `backend/tests/test_mobile_postgres.py` and `backend/tests/test_openapi_contract.py`.
- **Changed files:**
  - `backend/orderfit_mobile/api/main.py`
  - `backend/orderfit_mobile/api/routes/whatifs.py`
  - `backend/orderfit_mobile/services/whatifs.py`
  - `backend/tests/test_mobile_postgres.py`
  - `backend/tests/test_openapi_contract.py`
  - `mobile/src/app/(app)/deals/[id]/negotiate.tsx`
  - `mobile/src/components/StandaloneOrderDraft.tsx`
  - `mobile/src/components/WhatIfPreview.tsx`
  - `mobile/src/lib/api/hooks.ts`
  - `mobile/src/lib/api/orderfit.ts`
  - `mobile/src/lib/i18n.tsx`
- **Verified tests (on `feat/mobile-financial-engine-integration` after merge `aee007d`):**
  - `cd backend; uv run --locked ruff check .` -> `All checks passed!`
  - `cd backend; uv run --locked pytest tests/test_openapi_contract.py tests/agent/ -q` -> `127 passed in 59.39s`
  - `cd mobile; npx tsc --noEmit; npx expo lint` -> exited with code 0.
