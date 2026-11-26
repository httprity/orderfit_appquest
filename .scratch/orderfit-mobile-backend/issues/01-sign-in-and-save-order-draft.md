# 01: Sign in and save an Order draft

Status: ready-for-agent
Category: enhancement
AppQuest: BE-01
Blocked by: None (can start immediately)

Give a provisioned user a live path from Expo sign-in to saving and reopening an Order draft in their business. Start by reviewing the existing session routes, draft persistence and PostgreSQL tests in the working tree. Finish the mobile flow and verify it through the standalone API and device. Coordinate shared contracts and screen behavior with Tayeb.

## Acceptance criteria

- [ ] Mobile password sign-in returns a Bearer token and session. The app stores the token in SecureStore, restores the session on launch, and clears authenticated caches and revokes the session at sign-out. A revocation failure is visible.
- [ ] Tests against disposable PostgreSQL with the restricted runtime role show that invalid, expired and revoked sessions, removed memberships, insufficient roles and cross-business access cannot write. Test idle and absolute expiry, generic sign-in failure, rate limiting and transaction context cleanup.
- [ ] The phone can choose a customer in the authorized business, save the entire draft in one request and reopen it. Show the payment anchor and validate dates, positive BDT minor units and the optional dated supplier cost. Resolve opening cash and reserve separately from the draft.
- [ ] Parallel or lost-response retries with the same write identity return the original draft. A changed payload under the same key conflicts. Rejected drafts leave no partial record.
- [ ] Record the API/PostgreSQL results and a device walkthrough. Verify the mock journey remains usable.
