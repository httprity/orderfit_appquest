import { cashForecastKey, cashPostingsKey } from '@/lib/api/cash-query-keys';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { View } from 'react-native';

import { Banner, Button, Card, Empty, Field, QueryBoundary, Sheet, T } from '@/components/ui';
import { get, mutate, newIdempotencyKey } from '@/lib/api/client';
import { canManageCash, takaToMinor, useBusinessId, useRole } from '@/lib/api/hooks';
import type { components } from '@/lib/api/mobile-generated-api';
import type { MobileObligationSummaryView } from '@/lib/api/orderfit';
import { asciiDigits, bangladeshToday, formatDay, formatMoney, isActualCashDate, isRealCalendarDate } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

type Cheque = components['schemas']['ChequeView'];
type Transition = components['schemas']['TransitionCheque'];
type RecordCheque = components['schemas']['RecordCheque'];
type Replacement = components['schemas']['RecordSettlement'];
type ReconcileCheque = components['schemas']['ReconcileCheque'];
type FormTarget =
  | { obligation: MobileObligationSummaryView }
  | { cheque: Cheque; status: Transition['status'] | 'replacement' | 'reconcile' };

const actions: Record<Cheque['status'], readonly Transition['status'][]> = {
  received: ['deposited', 'dishonoured'],
  deposited: ['cleared', 'dishonoured'],
  cleared: ['dishonoured'],
  dishonoured: [],
};

const wording = {
  en: {
    title: 'Cheques', empty: 'No cheques recorded', record: 'Record cheque', save: 'Save cheque record',
    received: 'Received', deposited: 'Deposited', cleared: 'Cleared', dishonoured: 'Dishonoured',
    deposit: 'Record deposit', clear: 'Record clearance', return: 'Record dishonour',
    replacement: 'Record replacement payment', paymentAmount: 'Payment amount (BDT)',
    excess: 'Needs reconciliation', reference: 'Cheque reference', evidence: 'Bank reference',
    reconcile: 'Reconcile post-cancellation credit',
    reconcileAction: 'Reconcile credit',
    reconcileFlag: 'Cleared after cancellation · Needs reconciliation',
    reconciledDone: 'Post-cancellation credit reconciled',
    reconcileNote: 'Reconciliation note (optional)',
    amount: 'Cheque amount (BDT)', date: 'Effective date (YYYY-MM-DD)',
    fee: 'Bank fee (BDT, optional)', feeDate: 'Fee debit date (YYYY-MM-DD)', feeRef: 'Fee evidence reference',
  },
  bn: {
    title: 'চেক', empty: 'কোনো চেক রেকর্ড করা হয়নি', record: 'চেক রেকর্ড করুন', save: 'চেকের রেকর্ড সংরক্ষণ করুন',
    received: 'প্রাপ্ত', deposited: 'জমা হয়েছে', cleared: 'ক্লিয়ার হয়েছে', dishonoured: 'প্রত্যাখ্যাত',
    deposit: 'জমা রেকর্ড করুন', clear: 'ক্লিয়ারেন্স রেকর্ড করুন', return: 'প্রত্যাখ্যান রেকর্ড করুন',
    replacement: 'বিকল্প পেমেন্ট রেকর্ড করুন', paymentAmount: 'পেমেন্টের পরিমাণ (টাকা)',
    excess: 'হিসাব মেলানো প্রয়োজন', reference: 'চেকের রেফারেন্স', evidence: 'ব্যাংক রেফারেন্স',
    reconcile: 'বাতিল-পরবর্তী ক্রেডিট সমন্বয় করুন',
    reconcileAction: 'ক্রেডিট সমন্বয় করুন',
    reconcileFlag: 'বাতিলের পর ক্লিয়ার হয়েছে · হিসাব মেলানো প্রয়োজন',
    reconciledDone: 'বাতিল-পরবর্তী ক্রেডিট সমন্বিত হয়েছে',
    reconcileNote: 'সমন্বয় নোট (ঐচ্ছিক)',
    amount: 'চেকের পরিমাণ (টাকা)', date: 'কার্যকর তারিখ (YYYY-MM-DD)',
    fee: 'ব্যাংক ফি (টাকা, ঐচ্ছিক)', feeDate: 'ফি কাটার তারিখ (YYYY-MM-DD)', feeRef: 'ফি-এর প্রমাণের রেফারেন্স',
  },
};

export function ChequeSection({ obligations }: { obligations: MobileObligationSummaryView[] }) {
  const { lang, colors } = usePrefs();
  const labels = wording[lang];
  const business = useBusinessId();
  const canManage = canManageCash(useRole());
  const [target, setTarget] = useState<FormTarget | null>(null);
  const base = `/businesses/${business}`;
  const cheques = useQuery({
    queryKey: ['mobile-cheques', business],
    queryFn: ({ signal }) => get<Cheque[]>(`${base}/cheques`, signal),
  });

  return (
    <View style={{ gap: 8 }}>
      <T style={{ fontSize: 17 }}>{labels.title}</T>
      {canManage && obligations.filter((item) => item.direction === 'in' && item.remaining_minor !== '0').map((item) => (
        <Button key={item.id} variant="outline" label={`${labels.record} · ${item.description}`} onPress={() => setTarget({ obligation: item })} />
      ))}
      <QueryBoundary q={cheques}>
        {(items) => items.length ? items.map((cheque) => (
          <Card key={cheque.id} style={{ padding: 12, gap: 6 }}>
            <T>{cheque.reference} · {formatMoney(cheque.amount_minor, 'BDT')} · {labels[cheque.status]}</T>
            {cheque.reconciliation_required ? (
              <Banner tone="warn">{labels.reconcileFlag}</Banner>
            ) : cheque.reconciled_at ? (
              <Banner tone="good">
                {labels.reconciledDone}
                {cheque.reconciliation_note ? ` · ${cheque.reconciliation_note}` : ''}
              </Banner>
            ) : null}
            {cheque.history.map((entry) => (
              <View key={entry.id}>
                <T style={{ color: colors.muted }}>{formatDay(entry.effective_date, lang, true)} · {labels[entry.status]}</T>
                {entry.reconciliation_minor !== '0' ? (
                  <T>{labels.excess} · {formatMoney(entry.reconciliation_minor, 'BDT')}</T>
                ) : null}
              </View>
            ))}
            {canManage && cheque.reconciliation_required ? (
              <Button
                variant="primary"
                label={labels.reconcileAction}
                onPress={() => setTarget({ cheque, status: 'reconcile' })}
              />
            ) : null}
            {canManage && actions[cheque.status].map((status) => (
              <Button
                key={status}
                variant="outline"
                label={status === 'deposited' ? labels.deposit : status === 'cleared' ? labels.clear : labels.return}
                onPress={() => setTarget({ cheque, status })}
              />
            ))}
            {canManage ? (
              <Button variant="outline" label={labels.replacement} onPress={() => setTarget({ cheque, status: 'replacement' })} />
            ) : null}
          </Card>
        )) : <Empty title={labels.empty} icon="cash" />}
      </QueryBoundary>
      {target ? <ChequeSheet target={target} onClose={() => setTarget(null)} /> : null}
    </View>
  );
}

function ChequeSheet({ target, onClose }: { target: FormTarget; onClose: () => void }) {
  const { lang, t } = usePrefs();
  const labels = wording[lang];
  const business = useBusinessId();
  const queryClient = useQueryClient();
  const [amount, setAmount] = useState('');
  const [date, setDate] = useState('');
  const [reference, setReference] = useState('');
  const [fee, setFee] = useState('');
  const [feeDate, setFeeDate] = useState('');
  const [feeRef, setFeeRef] = useState('');
  const recording = 'obligation' in target;
  const replacing = !recording && target.status === 'replacement';
  const reconciling = !recording && target.status === 'reconcile';
  const returning = !recording && target.status === 'dishonoured';
  const reverse = returning && target.cheque.status === 'cleared';
  const path = recording ? `obligations/${target.obligation.id}/cheques`
    : `cheques/${target.cheque.id}/${replacing ? 'replacement-payments' : reconciling ? 'reconcile' : 'transitions'}`;
  const save = useMutation({
    mutationFn: async (body: RecordCheque | Transition | Replacement | ReconcileCheque) => {
      const attempt = ['cheque-attempt', business, path, body];
      const key = queryClient.getQueryData<string>(attempt) ?? newIdempotencyKey();
      queryClient.setQueryData(attempt, key);
      const result = await mutate<Cheque | components['schemas']['ReplacementPaymentView']>(`/businesses/${business}/${path}`, 'POST', body, { idempotencyKey: key });
      queryClient.removeQueries({ queryKey: attempt, exact: true });
      return result;
    },
    onSettled: async () => {
      const keys = [
        cashForecastKey(business), cashPostingsKey(business),
        ...['mobile-cheques', 'mobile-obligations', 'order-review', 'order', 'orders',
          'mobile-evaluation'].map((key) => [key, business]),
      ];
      await Promise.all(keys.map((queryKey) => queryClient.invalidateQueries({ queryKey })));
    },
    onSuccess: onClose,
  });
  const enteredAmount = amount.trim() ? takaToMinor(amount) : '';
  const enteredFee = fee.trim() ? takaToMinor(fee) : '';
  const today = bangladeshToday();
  const prevDate = !recording && !replacing && !reconciling
    ? target.cheque.history[target.cheque.history.length - 1]?.effective_date
    : undefined;
  const dateValid = reconciling || (isActualCashDate(date, today) && (!prevDate || date >= prevDate));
  const feeDateValid = !fee.trim() || (isActualCashDate(feeDate, today) && (!isRealCalendarDate(date) || feeDate >= date));
  const dateError = !reconciling && date.length === 10
    ? !isRealCalendarDate(date)
      ? t('invalidCalendarDate')
      : date > today
        ? t('futureCashDateError')
        : prevDate && date < prevDate
          ? t('correctionBeforeOriginal')
          : null
    : null;
  const feeDateError = fee.trim() && feeDate.length === 10
    ? !isRealCalendarDate(feeDate)
      ? t('invalidCalendarDate')
      : feeDate > today
        ? t('futureCashDateError')
        : isRealCalendarDate(date) && feeDate < date
          ? t('feeBeforeReturn')
          : null
    : null;
  const canSubmit = reconciling || (dateValid
    && (!(recording || replacing) || /^[1-9][0-9]{0,15}$/.test(amount.trim()))
    && (!(recording || reverse) || reference.trim())
    && (!fee.trim() || (/^[1-9][0-9]{0,15}$/.test(fee.trim()) && feeDateValid && feeRef.trim())));

  return (
    <Sheet open closeLabel={t('cancel')} title={recording ? labels.record : labels[target.status]} onClose={onClose}>
      {reconciling ? (
        <>
          <Banner tone="warn">{labels.reconcileFlag}</Banner>
          <Field label={labels.reconcileNote} value={reference} onChangeText={setReference} maxLength={240} />
        </>
      ) : (
        <>
          {recording || replacing ? <Field label={replacing ? labels.paymentAmount : labels.amount} value={amount} onChangeText={(text) => setAmount(asciiDigits(text))} keyboardType="numeric" /> : null}
          <Field label={labels.date} value={date} onChangeText={(text) => setDate(asciiDigits(text))} />
          {dateError ? <Banner tone="warn">{dateError}</Banner> : null}
          <Field label={recording ? labels.reference : labels.evidence} value={reference} onChangeText={setReference} maxLength={120} />
          {returning ? <Field label={labels.fee} value={fee} onChangeText={(text) => setFee(asciiDigits(text))} keyboardType="numeric" /> : null}
          {returning && fee.trim() ? (
            <>
              <Field label={labels.feeDate} value={feeDate} onChangeText={(text) => setFeeDate(asciiDigits(text))} />
              {feeDateError ? <Banner tone="warn">{feeDateError}</Banner> : null}
              <Field label={labels.feeRef} value={feeRef} onChangeText={setFeeRef} maxLength={120} />
            </>
          ) : null}
        </>
      )}
      {save.error ? <Banner tone="bad">{save.error.message}</Banner> : null}
      <Button label={labels.save} disabled={!canSubmit || save.isPending} onPress={() => {
        if (recording) {
          save.mutate({ amount_minor: enteredAmount, effective_date: date, reference: reference.trim() });
        } else if (target.status === 'reconcile') {
          save.mutate({ note: reference.trim() || null });
        } else if (target.status === 'replacement') {
          save.mutate({ amount_minor: enteredAmount, effective_date: date, reference: reference.trim() || null });
        } else {
          save.mutate({
            status: target.status, effective_date: date, reference: reference.trim() || null,
            fee: enteredFee ? { amount_minor: enteredFee, effective_date: feeDate, reference: feeRef.trim() } : null,
          });
        }
      }} />
    </Sheet>
  );
}
