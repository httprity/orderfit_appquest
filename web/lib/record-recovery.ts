import { ApiError, get, type Deal } from "./orderfit-api";

export const UUID_REGEX = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export type DealPage = { items?: Deal[]; next_cursor?: string | null };

export type ReviewLoadError = {
  kind: "permission" | "readiness" | "transient";
  message: string;
  retryable: boolean;
};

/**
 * Resolve either a UUID or a human order reference (`public_ref`) to a deal UUID
 * within the business scope, using the server's `public_ref` filter and cursor
 * continuation if multiple pages are returned.
 */
export async function resolveDealId(
  businessId: string,
  idOrRef: string,
  fetchPage: (path: string) => Promise<DealPage> = (path) => get<DealPage>(path),
): Promise<string | null> {
  if (UUID_REGEX.test(idOrRef)) {
    return idOrRef;
  }
  const needle = idOrRef.trim().toLowerCase();
  if (!needle) return null;

  const base = `/businesses/${businessId}/deals?public_ref=${encodeURIComponent(idOrRef.trim())}&limit=50`;
  const seenCursors = new Set<string>();
  const normalizedMatches = new Set<string>();
  let cursor: string | null = null;

  while (true) {
    const path = cursor ? `${base}&cursor=${encodeURIComponent(cursor)}` : base;
    const page = await fetchPage(path);
    for (const deal of page.items ?? []) {
      if (deal.public_ref === idOrRef) return deal.id;
      if (deal.public_ref?.trim().toLowerCase() === needle) normalizedMatches.add(deal.id);
    }
    const next = page.next_cursor ?? null;
    if (!next) break;
    if (seenCursors.has(next)) {
      throw new Error("Order reference lookup could not finish. Try opening the order from the order list.");
    }
    seenCursors.add(next);
    cursor = next;
  }
  if (normalizedMatches.size > 1) {
    throw new Error("Multiple orders match this reference. Open the order from the order list.");
  }
  return normalizedMatches.values().next().value ?? null;
}

/**
 * Classify a `/review` read failure so the UI can distinguish permission (403),
 * workflow readiness (409), and transient network/server failures with retry.
 */
export function classifyReviewError(error: unknown): ReviewLoadError {
  if (error instanceof ApiError) {
    if (error.status === 401 || error.status === 403) {
      return {
        kind: "permission",
        message: error.message || "You do not have permission to view review checks for this order.",
        retryable: false,
      };
    }
    if (error.status === 409) {
      return {
        kind: "readiness",
        message: error.message || "Review checks are not available in the order's current state.",
        retryable: false,
      };
    }
    return {
      kind: "transient",
      message: error.message || "Could not load review checks.",
      retryable: true,
    };
  }
  return {
    kind: "transient",
    message: error instanceof Error ? error.message : "Could not load review checks.",
    retryable: true,
  };
}
