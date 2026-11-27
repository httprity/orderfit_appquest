# 02: Run a what-if preview from the mobile app

**What to build:** Let an authorized user ask how different payment terms would affect a confirmed order and see an engine-calculated comparison. Use the existing edit, confirmation, and evaluation workflow to adopt new terms. See the [integration spec](../spec.md).

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

Category: enhancement

- [ ] The order-scoped API authenticates and authorizes the caller and loads the current confirmed snapshot on the server. It validates snapshot identity, input version, financial revision, and applicable forecast freshness before computation and again before returning a successful comparison. Provider work runs outside the database transaction.
- [ ] The mobile app shows the interpretation, applied changes, comparison when available, and accurate provenance. It distinguishes clarification, unsupported requests, failures, template fallback, and stale-input refresh. Only live provenance displays **AI live**.
- [ ] Preview leaves the order, confirmed snapshot, and live evaluation unchanged. The provider receives only the question and interpretation instructions. Routine logs omit raw questions, and the app tells users their question may be sent to the provider in live mode.
- [ ] Verify the public API with a fake provider, including missing inputs, unauthorized and cross-tenant requests, stale inputs at admission, and a financial revision change while the request is running. Exercise the comparison and fallback in the app.
