import { useState } from 'react';
import { View } from 'react-native';

import { Banner, Card, Field, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import type { MobileCashSettingsInput } from '@/lib/api/orderfit';
import { asciiDigits } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

type Draft = { amount: string; date: string; source: string };

function toDraft(minor?: string, date = '', source = ''): Draft {
  const digits = minor?.padStart(3, '0');
  return { amount: digits ? digits.slice(0, -2) + '.' + digits.slice(-2) : '', date, source };
}

function parseDraft(draft: Draft) {
  const amount = asciiDigits(draft.amount.trim());
  const date = asciiDigits(draft.date.trim());
  const source = draft.source.trim();
  if (!amount && !date && !source) return null;

  const parts = /^(\d{1,16})(?:\.(\d{1,2}))?$/.exec(amount);
  const day = new Date(date + 'T00:00:00Z');
  if (!parts || !source || source.length > 240 || !/^\d{4}-\d{2}-\d{2}$/.test(date) ||
    date.startsWith('0000') || isNaN(day.getTime()) || day.toISOString().slice(0, 10) !== date) return undefined;

  return {
    minor: (parts[1] + (parts[2] ?? '').padEnd(2, '0')).replace(/^0+(?=\d)/, ''),
    date,
    source,
  };
}

export function useCashSettingsForm(initial?: MobileCashSettingsInput) {
  const cash = initial?.opening_cash;
  const policy = initial?.reserve_policy;
  const [opening, setOpening] = useState(() => toDraft(cash?.amount_minor, cash?.as_of_date, cash?.source));
  const [reserve, setReserve] = useState(() => toDraft(policy?.min_reserve_minor, policy?.effective_date, policy?.source));
  const balance = parseDraft(opening);
  const minimum = parseDraft(reserve);
  const valid = balance !== undefined && minimum !== undefined &&
    (balance !== null || cash == null) && (minimum !== null || policy == null);
  const value: MobileCashSettingsInput = {
    opening_cash: balance ? { amount_minor: balance.minor, as_of_date: balance.date, source: balance.source } : null,
    reserve_policy: minimum ? { min_reserve_minor: minimum.minor, effective_date: minimum.date, source: minimum.source } : null,
  };

  return { opening, setOpening, reserve, setReserve, value, valid };
}

export function CashSettingsFields({ form, editable = true }: { form: ReturnType<typeof useCashSettingsForm>; editable?: boolean }) {
  const { t, colors } = usePrefs();
  return (
    <>
      <Card style={{ gap: 10 }}>
        <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{t('openingCash')}</T>
        <CashFields draft={form.opening} onChange={form.setOpening} editable={editable} />
      </Card>
      <Card style={{ gap: 10 }}>
        <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{t('cashReservePolicy')}</T>
        <T style={{ color: colors.muted }}>{t('cashReserveHelp')}</T>
        <CashFields draft={form.reserve} onChange={form.setReserve} editable={editable} reserve />
      </Card>
      {editable && !form.valid ? <Banner tone="soft">{t('cashSettingsInvalid')}</Banner> : null}
    </>
  );
}

function CashFields({ draft, onChange, editable, reserve = false }: {
  draft: Draft;
  onChange: (draft: Draft) => void;
  editable: boolean;
  reserve?: boolean;
}) {
  const { t } = usePrefs();
  return (
    <View style={{ gap: 8 }}>
      <Field label={t('cashSettingsAmount')} keyboardType="decimal-pad" value={draft.amount} onChangeText={(amount) => onChange({ ...draft, amount })} editable={editable} />
      <Field label={t(reserve ? 'cashEffectiveDate' : 'cashAsOfDate')} placeholder="YYYY-MM-DD" value={draft.date} onChangeText={(date) => onChange({ ...draft, date })} editable={editable} maxLength={10} />
      <Field label={t('cashSettingsSource')} value={draft.source} onChangeText={(source) => onChange({ ...draft, source })} editable={editable} maxLength={240} />
    </View>
  );
}
