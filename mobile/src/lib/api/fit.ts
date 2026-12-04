import { mutate } from '@/lib/api/client';
import type { MobileOrderReviewView } from '@/lib/api/orderfit';
import type { components } from '@/lib/api/mobile-generated-api';

export type FitRequest = {
  mode: 'preview' | 'minimum_advance';
  advance?: ({ amount_minor: number } | { bps: number }) & { date?: string };
  advance_date?: string;
  remaining?: { date: string };
  cost_dates?: Record<string, string>;
  hypothetical_financing?: {
    principal_minor: number;
    disbursement_date: string;
    repayment_date: string;
    fee_minor: number;
    fee_timing: 'paid_at_repayment';
    interest_basis: 'none';
  };
};

export type FitResponse = {
  policy: { max_advance_bps: number | null; reserve_buffer_minor: number | null };
  saved: components['schemas']['FinancialSummary'];
  result: components['schemas']['FinancialSummary'] | null;
  result_role: 'preview' | 'minimum_within_policy' | 'minimum_outside_policy' | null;
  comparisons: {
    scenario: 'base' | 'downside' | 'severe';
    saved_lowest_cash_minor: number;
    plan_lowest_cash_minor: number;
    saved_extra_cash_needed_minor: number;
    plan_extra_cash_needed_minor: number;
    saved_net_profit_minor: number;
    plan_net_profit_minor: number;
  }[];
  minimum_advance: components['schemas']['MinimumAdvanceView'] | null;
  notices: { code: string; message: string }[];
};

export function previewOrderFit(business: string, review: MobileOrderReviewView, request: FitRequest) {
  return mutate<FitResponse>(`/businesses/${business}/orders/${review.order_id}/fit`, 'POST', {
    snapshot_id: review.confirmed_snapshot?.snapshot_id,
    expected_input_version: review.input_version,
    expected_financial_revision: review.financial_revision,
    request,
  });
}
