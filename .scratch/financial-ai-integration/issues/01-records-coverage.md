# 01: Confirm records coverage and show withheld assessments

**Status:** resolved

**Category:** enhancement

**Blocked by:** None (can start immediately)

**Spec:** [Financial AI integration](../spec.md)

## What to build

An owner can declare or clear the date through which cash records are complete. Order review shows what date is required, and the result screen shows available figures and a reason when the engine withholds a verdict.

## Acceptance criteria

- [x] Only the owner can set or clear coverage. Omission preserves it, an identical value is a no-op, unauthorized mixed writes fail atomically, and a changed value records attribution and increments the financial revision.
- [x] The current review candidate returns the required date and its basis with current versions, or structured findings when it cannot produce a date. Confirmation freezes the statement and attribution in the snapshot hash.
- [x] OF-01 gives a final verdict with coverage through 2027-01-27 and a withheld result on 2027-01-26. Missing and cleared coverage remain unknown and old decisions become stale.
- [x] A coverage-withheld evaluation completes with a persisted `review` summary and available figures. The app explains the coverage gap and disables acceptance. Older response fields cannot present the result as safe.
- [x] Exercise the existing 202, poll and resume path, plus stale settings, review and operation cases. Keep unsupported computations, conflicts and execution failures on their existing error paths.

## Answer

Commit `50cb95b` adds the owner coverage statement, attribution and financial revision updates, the versioned coverage requirement API, and persisted withheld assessments. The mobile app displays the coverage requirement and withheld reason and gates acceptance on a final legacy verdict.

The targeted disposable PostgreSQL run passed five cases. It exercised the OF-01 date boundary and unknown coverage, settings authorization and audit, stale evidence, and operation polling and lease recovery. The focused API, review and what-if suite passed 24 cases. Backend application Ruff, mobile lint and mobile typecheck passed. Installed mobile and hosted acceptance remain release checks.
