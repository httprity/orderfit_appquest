import { mutate } from '@/lib/api/client';
import type { MobileOrderReviewView } from '@/lib/api/orderfit';
import type { components } from '@/lib/api/mobile-generated-api';

const ASK_TIMEOUT_MS = 210_000;

export type AskPending = {
  question: string;
  need: string;
  input_hash: string;
  turn: number;
};

export type AskQuestion = {
  question: string;
  pending?: AskPending;
  savedInputHash?: string;
  replyLanguage: 'en' | 'bn';
};

type Notice = { code: string; message: string };

export type AskResponse = {
  status: 'completed' | 'needs_clarification' | 'unsupported' | 'rejected' | 'failed';
  saved_input_hash: string | null;
  provenance: {
    interpretation: 'template' | 'live' | 'recorded' | 'mock';
    fallback_code: string | null;
  };
  changes: { kind: string; text: string }[];
  answer: string[];
  notices: Notice[];
  warnings: Notice[];
  advisory: string;
  clarification: string | null;
  options: string[];
  pending: AskPending | null;
  error: Notice | null;
  original?: components['schemas']['FinancialSummaryResponse'] | null;
  hypothetical?: components['schemas']['FinancialSummaryResponse'] | null;
};

export function askConfirmedOrder(businessId: string, review: MobileOrderReviewView, input: AskQuestion) {
  return mutate<AskResponse>(`/businesses/${businessId}/orders/${review.order_id}/ask`, 'POST', {
    question: input.question,
    context: {
      order_id: review.order_id,
      snapshot_id: review.confirmed_snapshot?.snapshot_id,
      input_version: review.input_version,
      financial_revision: review.financial_revision,
      saved_input_hash: input.savedInputHash,
    },
    pending: input.pending,
    reply_language: input.replyLanguage,
  }, { timeoutMs: ASK_TIMEOUT_MS });
}
