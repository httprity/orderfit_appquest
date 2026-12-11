import { useState } from 'react';

import { Banner, Button, Field, Segmented, Sheet } from '@/components/ui';
import { PendingCashCommandNotice } from '@/components/PendingCashCommandNotice';
import {
  PendingCashCommandError,
  useSaveCashEntry,
  type CashEntryCommand,
  type CashObligation,
  type CashPosting,
} from '@/lib/api/cash-entries';
import { ApiError } from '@/lib/api/client';
import { asciiDigits, bangladeshToday, formatDay, formatMoney, isActualCashDate, isRealCalendarDate } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

export type CashEntryTarget =
  | { kind: 'expected' }
  | { kind: 'correct'; entry: CashObligation }
  | { kind: 'posted' }
  | { kind: 'reverse'; entry: CashPosting };

function minorUnits(value: string): string | null {
  const parts = /^(\d+)(?:\.(\d{1,2}))?$/.exec(value.trim());
  if (!parts) return null;
  const minor = (parts[1] + (parts[2] ?? '').padEnd(2, '0')).replace(/^0+/, '');
  return minor.length > 0 && minor.length <= 18 ? minor : null;
}

function decimalAmount(minor: string): string {
  const digits = minor.padStart(3, '0');
  return `${digits.slice(0, -2)}.${digits.slice(-2)}`;
}

export function CashEntrySheet({ target, onClose }: { target: CashEntryTarget; onClose: () => void }) {
  const { t, lang } = usePrefs();
  const save = useSaveCashEntry();
  const original = target.kind === 'correct' ? target.entry : null;
  const [direction, setDirection] = useState<'in' | 'out'>(original?.direction ?? 'in');
  const [amount, setAmount] = useState(original ? decimalAmount(original.amount_minor) : '');
  const [date, setDate] = useState(original?.due_date ?? '');
  const [description, setDescription] = useState(original?.description ?? '');
  const [source, setSource] = useState(original?.source ?? '');
  const [reason, setReason] = useState('');
  const isExpected = target.kind === 'expected' || target.kind === 'correct';
  const isReversal = target.kind === 'reverse';
  const title = {
    expected: 'recordExpected',
    correct: 'correctObligation',
    posted: 'recordPostedCash',
    reverse: 'reversePosting',
  } as const;
  const amountMinor = minorUnits(amount);
  const today = bangladeshToday();
  const dateValid = isExpected
    ? isRealCalendarDate(date)
    : isActualCashDate(date, today) && (!isReversal || date >= target.entry.effective_date);
  const dateError =
    date.length === 10
      ? !isRealCalendarDate(date)
        ? t('invalidCalendarDate')
        : !isExpected && date > today
          ? t('futureCashDateError')
          : isReversal && date < target.entry.effective_date
            ? t('correctionBeforeOriginal')
            : null
      : null;
  const valid = dateValid && !!source.trim() && (isReversal || !!amountMinor) &&
    (!isExpected || !!description.trim()) &&
    (!(original || isReversal) || !!reason.trim());
  const locked = save.isPending || save.isSuccess;

  function submit() {
    if (!valid || locked) return;
    const expected = {
      direction,
      amount_minor: amountMinor ?? '',
      due_date: date,
      description: description.trim(),
      source: source.trim(),
    };
    let command: CashEntryCommand;
    switch (target.kind) {
      case 'expected':
        command = { kind: target.kind, body: expected };
        break;
      case 'correct':
        command = {
          kind: target.kind, id: target.entry.id, body: { ...expected, reason: reason.trim() },
        };
        break;
      case 'posted':
        command = {
          kind: target.kind,
          body: { direction, amount_minor: amountMinor ?? '', effective_date: date, reference: source.trim() },
        };
        break;
      case 'reverse':
        command = {
          kind: target.kind,
          id: target.entry.id,
          body: { effective_date: date, reason: reason.trim(), reference: source.trim() },
        };
        break;
    }
    // The command and its key are persisted before sending (see cash-command-store), so a
    // retry after a lost response, closed sheet or reload reuses the original key.
    save.mutate(command);
  }

  return (
    <Sheet open onClose={() => { if (!save.isPending) onClose(); }}
      title={t(title[target.kind])} closeLabel={t('cancel')} icon="wallet">
      {isReversal ? (
        <Banner tone="soft">
          {formatMoney(target.entry.amount_minor)} · {formatDay(target.entry.effective_date, lang, true)}
        </Banner>
      ) : (
        <>
          <Segmented value={direction} onChange={(value) => { if (!locked) setDirection(value); }}
            items={[{ key: 'in', label: t('inflow') }, { key: 'out', label: t('outflow') }]} />
          <Field label={t('paymentAmount')} suffix="৳" keyboardType="decimal-pad"
            value={amount} editable={!locked} onChangeText={(v) => setAmount(asciiDigits(v))} />
        </>
      )}
      <Field label={t(isExpected ? 'dueDateLabel' : 'effectiveDate')} placeholder="YYYY-MM-DD"
        value={date} editable={!locked} onChangeText={(v) => setDate(asciiDigits(v))} />
      {dateError ? <Banner tone="warn">{dateError}</Banner> : null}
      {isExpected ? (
        <Field label={t('cashDescription')} value={description} editable={!locked}
          onChangeText={setDescription} maxLength={240} />
      ) : null}
      <Field label={t('cashSource')} value={source} editable={!locked}
        onChangeText={setSource} maxLength={120} />
      {original || isReversal ? (
        <Field label={t('correctionReason')} value={reason} editable={!locked}
          onChangeText={setReason} maxLength={240} />
      ) : null}
      {save.error instanceof PendingCashCommandError ? (
        <PendingCashCommandNotice />
      ) : save.isError ? (
        <Banner tone="bad">{t(
          save.error instanceof ApiError && save.error.code === 'FUTURE_CASH_DATE'
            ? 'futureCashDateError'
            : save.error instanceof ApiError && save.error.code === 'INVALID_REVERSAL_DATE'
              ? 'correctionBeforeOriginal'
              : save.error instanceof ApiError && save.error.status === 409
                ? 'cashCorrectionConflict'
                : 'errorGeneric',
        )}</Banner>
      ) : null}
      {save.isSuccess ? <Banner tone="good">{t('saved')}</Banner> : null}
      <Button label={t(title[target.kind])} busy={save.isPending}
        disabled={!valid || locked} onPress={submit} />
    </Sheet>
  );
}
