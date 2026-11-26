# 14: Show feature availability in the release build

**What to build:** Give users an accurate account of which visible features are available against the standalone API in the release build.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Visible release features work against the standalone contract or explicitly show that they are unavailable. Unavailable actions cannot report a simulated success.
- [x] Cover document extraction, interactive Order Fitting, buyer replies, legacy-only registers and Applink Plan actions wherever they appear in the release UI.
- [x] Preserve development mock mode and verify that the release mode does not substitute mock data during an API failure. Inspect loading, error and unavailable states.

## Answer

Merged `ticket/14-show-release-feature-availability` (tip `16685bd`) into `backend/integration-mobile`.

- Added `mobile/src/lib/api/availability.ts` and updated `mobile/src/lib/api/hooks.ts` and `mobile/src/lib/i18n.tsx` to explicitly gate release-mode vs. mock-mode capabilities and prevent mock data fallback on live API failures.
- Updated release UI screens (`cash.tsx`, `index.tsx`, `more.tsx`, `negotiate.tsx`, `thread.tsx`, `more/[kind].tsx`, `more/messages.tsx`, `more/settings.tsx`, `plan/index.tsx`, `plan/link-number.tsx`, `sign-up.tsx`) to surface unavailable states rather than simulated success.
- Verified on `backend/integration-mobile`: `npm run typecheck`, `npm run lint`, `node --experimental-strip-types scripts/check-availability.mjs`, and `node --experimental-strip-types scripts/check-prototype.mjs` all passed.
