import type { MobileCashSettingsInput, MobileCashSettingsUpdate, MobileCashSettingsView } from '@/lib/api/orderfit';
import { ApiError } from '@/lib/api/client';

import { mockBaseline, mockConstraints } from '@/lib/mock/data';

const settings = new Map<string, MobileCashSettingsView>();

export function startMockCashSettings(business: string, input?: MobileCashSettingsInput | null) {
  settings.set(business, {
    financial_revision: 1,
    max_advance_bps: null,
    reserve_buffer_minor: null,
    opening_cash: input?.opening_cash ?? null,
    reserve_policy: input?.reserve_policy ?? null,
    records_coverage: { complete_through: null },
  });
}

export function readMockCashSettings(business: string): MobileCashSettingsView {
  return settings.get(business) ?? {
    financial_revision: 1,
    max_advance_bps: null,
    reserve_buffer_minor: null,
    opening_cash: { amount_minor: mockBaseline.opening_cash_minor, as_of_date: mockBaseline.opening_date, source: 'Demo cash ledger' },
    records_coverage: { complete_through: null },
    reserve_policy: { min_reserve_minor: mockConstraints[0].reserve_minor, effective_date: mockBaseline.opening_date, source: 'Demo reserve policy' },
  };
}

export function updateMockCashSettings(business: string, update: MobileCashSettingsUpdate) {
  const current = readMockCashSettings(business);
  if (update.expected_financial_revision !== current.financial_revision) {
    throw new ApiError('Cash settings changed', 'STALE_CASH_SETTINGS', 409);
  }
  const saved = {
    financial_revision: current.financial_revision + 1,
    max_advance_bps: update.max_advance_bps === undefined ? current.max_advance_bps : update.max_advance_bps,
    reserve_buffer_minor: update.reserve_buffer_minor === undefined ? current.reserve_buffer_minor : update.reserve_buffer_minor,
    opening_cash: update.opening_cash ?? current.opening_cash,
    reserve_policy: update.reserve_policy ?? current.reserve_policy,
    records_coverage: current.records_coverage,
  };
  settings.set(business, saved);
  return saved;
}
