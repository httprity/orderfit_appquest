export type DecisionVerdict = 'safe' | 'adjust' | 'risk';

export function decisionVerdict(status: string | undefined): DecisionVerdict | null {
  switch (status) {
    case 'safe':
    case 'accept_as_is': return 'safe';
    case 'adjust':
    case 'accept_with_changes': return 'adjust';
    case 'unsafe':
    case 'not_safe':
    case 'decline_or_renegotiate': return 'risk';
    default: return null;
  }
}

export function approvalChecks(cash: boolean, policy: boolean, permission: boolean) {
  return { cash, policy, permission, allowed: cash && policy && permission };
}

export type PaymentDraft = {
  /** The slider position. With an exact amount it is only where the thumb sits, never used to compute the amount. */
  bps: number;
  /** An exact upfront amount (the engine's recommendation, or saved amount terms). Sent as is; never rounded. */
  exactAdvanceMinor?: string;
  /** The engine's own display percentage for `exactAdvanceMinor` (rounded up by the engine). A label only. */
  labelBps?: number;
  advanceDate: string;
  remainingDate: string;
};

export function fitKey(context: string, draft: PaymentDraft) {
  return JSON.stringify([context, draft.exactAdvanceMinor == null ? draft.bps : null, draft.exactAdvanceMinor, draft.advanceDate, draft.remainingDate]);
}

export function currentFit<T>(key: string | null, result: { key: string; value: T } | undefined): T | undefined {
  return result?.key === key ? result?.value : undefined;
}

export function chatScope(business: string, order: string, context: string) {
  return JSON.stringify([business, order, context]);
}
