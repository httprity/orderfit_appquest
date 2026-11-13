/**
 * Synthetic demo data for dataMode "mock". Clearly fictional; never real subscriber data
 * (AppQuest rules 10(c)). Figures here are display fixtures only: in live mode every number
 * comes from the backend engine.
 */
import type { SubscriptionView } from '@/lib/api/applink';

export const mockSession = {
  email: 'owner@example.test',
  businessId: '00000000-0000-4000-8000-000000000001',
  businessName: 'Demo Garments Ltd (synthetic)',
  role: 'owner' as const,
};

export const mockDeals = [
  { id: 'deal-1', ref: 'OF-1001', customer: 'Apex Retail (synthetic)', status: 'awaiting_approval', verdict: 'accept_with_changes' },
  { id: 'deal-2', ref: 'OF-1002', customer: 'River Traders (synthetic)', status: 'awaiting_confirm', verdict: null },
] as const;

export const mockSubscription: SubscriptionView = {
  state: 'NOT_LINKED',
  msisdn_display: null,
  plan: { name: 'OrderFit Pro', amount_bdt: 'TBD', frequency: 'monthly' },
  confirmed_at: null,
};
