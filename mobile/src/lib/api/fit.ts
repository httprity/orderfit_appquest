import { mutate } from '@/lib/api/client';
import type { MobileOrderReviewView } from '@/lib/api/orderfit';
import type { components } from '@/lib/api/mobile-generated-api';

export type FitRequest = {
  mode: 'preview' | 'minimum_advance';
  include_series?: boolean;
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

export type FitResponse = components['schemas']['FitPreviewResponse'];

export function previewOrderFit(business: string, review: MobileOrderReviewView, request: FitRequest) {
  return mutate<FitResponse>(`/businesses/${business}/orders/${review.order_id}/fit`, 'POST', {
    snapshot_id: review.confirmed_snapshot?.snapshot_id,
    expected_input_version: review.input_version,
    expected_financial_revision: review.financial_revision,
    request,
  });
}
