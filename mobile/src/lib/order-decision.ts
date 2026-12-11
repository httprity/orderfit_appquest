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
  bps: number;
  exactAdvanceMinor?: string;
  advanceDate: string;
  remainingDate: string;
};

export function fitKey(context: string, draft: PaymentDraft) {
  return JSON.stringify([context, draft.bps, draft.exactAdvanceMinor, draft.advanceDate, draft.remainingDate]);
}

export function currentFit<T>(key: string | null, result: { key: string; value: T } | undefined): T | undefined {
  return result?.key === key ? result?.value : undefined;
}

export function chatScope(business: string, order: string, context: string) {
  return JSON.stringify([business, order, context]);
}
