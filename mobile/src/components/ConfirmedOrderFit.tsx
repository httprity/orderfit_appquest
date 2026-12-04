import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { View } from 'react-native';

import { minorToTakaInput, orderCostLabel, takaToMinor, type OrderTermsDraft } from '@/components/OrderTermsFields';
import { Banner, Button, Card, Field, SummaryRow, T } from '@/components/ui';
import { ApiError } from '@/lib/api/client';
import { previewOrderFit, type FitRequest, type FitResponse } from '@/lib/api/fit';
import type { MobileOrderReviewView } from '@/lib/api/orderfit';
import { asciiDigits, formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

function exactMinor(value: string): number | null {
  const minor = takaToMinor(asciiDigits(value));
  return minor !== null && Number(minor) <= 9_000_000_000_000_000 ? Number(minor) : null;
}

export function ConfirmedOrderFit({ businessId, review, onEdit, onRefresh }: {
  businessId: string;
  review: MobileOrderReviewView;
  onEdit: (proposal: Pick<OrderTermsDraft, 'mode' | 'advance' | 'advanceDate' | 'remainingDate'>, costDates: Record<string, string>) => void;
  onRefresh: () => void;
}) {
  const { lang, t } = usePrefs();
  const msg = (en: string, bn: string) => lang === 'bn' ? bn : en;
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<FitRequest['mode']>('preview');
  const [advance, setAdvance] = useState('');
  const [advanceDate, setAdvanceDate] = useState('');
  const [remainingDate, setRemainingDate] = useState('');
  const [costDates, setCostDates] = useState<Record<string, string>>({});
  const [financing, setFinancing] = useState(false);
  const [principal, setPrincipal] = useState('');
  const [disbursement, setDisbursement] = useState('');
  const [repayment, setRepayment] = useState('');
  const [fee, setFee] = useState('0');
  const preview = useMutation({
    mutationFn: (request: FitRequest) => previewOrderFit(businessId, review, request),
  });
  const amount = exactMinor(advance);
  const principalMinor = exactMinor(principal);
  const feeMinor = exactMinor(fee);
  const useFinancing = financing && mode === 'preview';
  const dates = Object.fromEntries(Object.entries(costDates).filter(([, day]) => day));
  const invalidAmount = mode === 'preview' && (
    (advance !== '' && amount === null) || (advanceDate !== '' && (amount === null || amount === 0))
  );
  const invalidFinancing = useFinancing && (!principalMinor || feeMinor === null || !disbursement || !repayment);

  function run() {
    if (invalidAmount || invalidFinancing) return;
    const request: FitRequest = {
      mode,
      ...(mode === 'preview' && amount !== null ? { advance: { amount_minor: amount, date: advanceDate || undefined } } : {}),
      ...(mode === 'minimum_advance' && advanceDate ? { advance_date: advanceDate } : {}),
      ...(remainingDate ? { remaining: { date: remainingDate } } : {}),
      cost_dates: dates,
    };
    if (useFinancing && principalMinor && feeMinor !== null) {
      request.hypothetical_financing = {
        principal_minor: principalMinor,
        disbursement_date: disbursement,
        repayment_date: repayment,
        fee_minor: feeMinor,
        fee_timing: 'paid_at_repayment',
        interest_basis: 'none',
      };
    }
    preview.mutate(request);
  }

  const change = (setter: (value: string) => void) => (value: string) => {
    preview.reset();
    setter(asciiDigits(value));
  };
  const proposal = preview.data?.result?.current_plan;
  const adoptable = proposal && preview.data?.result?.verdict === 'final' &&
    proposal.policy_compliant && proposal.financing_kind === 'none' && preview.data.result_role !== 'minimum_outside_policy';
  const stale = preview.error instanceof ApiError && preview.error.status === 409;
  return (
    <Card>
      <Button variant="outline" label={open ? msg('Close Fit', 'ফিট বন্ধ করুন') : msg('Fit revised terms', 'সংশোধিত শর্ত পরীক্ষা করুন')}
        onPress={() => setOpen(!open)} />
      {open ? (
        <>
          <T>{msg('Compare a proposal with the confirmed terms and saved business policy.', 'নিশ্চিত শর্ত ও সংরক্ষিত ব্যবসার নীতির সাথে প্রস্তাব তুলনা করুন।')}</T>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            <Button variant={mode === 'preview' ? 'primary' : 'outline'} label={msg('Preview terms', 'শর্ত দেখুন')}
              onPress={() => { preview.reset(); setMode('preview'); }} />
            <Button variant={mode === 'minimum_advance' ? 'primary' : 'outline'} label={msg('Find minimum advance', 'ন্যূনতম অগ্রিম খুঁজুন')}
              onPress={() => { preview.reset(); setMode('minimum_advance'); }} />
          </View>
          {mode === 'preview' ? <Field label={msg('Proposed advance amount', 'প্রস্তাবিত অগ্রিমের পরিমাণ')} value={advance}
            onChangeText={change(setAdvance)} keyboardType="decimal-pad" suffix="৳" /> : null}
          <Field label={msg('Proposed advance date', 'প্রস্তাবিত অগ্রিমের তারিখ')} value={advanceDate}
            onChangeText={change(setAdvanceDate)} placeholder="YYYY-MM-DD" />
          <Field label={msg('Proposed remaining payment date', 'বাকি পেমেন্টের প্রস্তাবিত তারিখ')} value={remainingDate}
            onChangeText={change(setRemainingDate)} placeholder="YYYY-MM-DD" />
          {review.order.costs?.map((cost) => (
            <Field key={cost.id} label={`${orderCostLabel(cost.kind, lang)} · ${formatMoney(cost.amount_minor)}`}
              value={costDates[cost.id] ?? ''} placeholder={cost.date}
              onChangeText={change((date) => setCostDates((old) => ({ ...old, [cost.id]: date })))} />
          ))}
          {mode === 'preview' ? (
            <>
              <Button variant="outline" label={financing ? msg('Remove hypothetical financing', 'কাল্পনিক ঋণ সরান') : msg('Add hypothetical financing', 'কাল্পনিক ঋণ যোগ করুন')}
                onPress={() => { preview.reset(); setFinancing(!financing); }} />
              {financing ? (
                <>
                  <T>{msg('Preview only. This example compares a fixed fee at repayment with zero interest.', 'শুধু তুলনার জন্য। এই উদাহরণে ঋণ পরিশোধের সময় নির্দিষ্ট ফি ধরা হয়েছে, সুদ শূন্য।')}</T>
                  <Field label={msg('Principal', 'মূল ঋণ')} value={principal} onChangeText={change(setPrincipal)} keyboardType="decimal-pad" suffix="৳" />
                  <Field label={msg('Disbursement date', 'ঋণ পাওয়ার তারিখ')} value={disbursement} onChangeText={change(setDisbursement)} placeholder="YYYY-MM-DD" />
                  <Field label={msg('Repayment date', 'ঋণ পরিশোধের তারিখ')} value={repayment} onChangeText={change(setRepayment)} placeholder="YYYY-MM-DD" />
                  <Field label={msg('Fee', 'ফি')} value={fee} onChangeText={change(setFee)} keyboardType="decimal-pad" suffix="৳" />
                </>
              ) : null}
            </>
          ) : null}
          {invalidAmount ? <Banner tone="warn">{msg('Enter a valid advance amount. A proposed date requires a positive amount.', 'সঠিক অগ্রিম লিখুন। তারিখের জন্য অগ্রিমের পরিমাণ শূন্যের বেশি হতে হবে।')}</Banner> : null}
          {invalidFinancing ? <Banner tone="warn">{msg('Enter the principal, both dates and the fee.', 'মূল ঋণ, দুইটি তারিখ ও ফি লিখুন।')}</Banner> : null}
          <Button label={msg('Calculate Fit', 'হিসাব করুন')} busy={preview.isPending} disabled={invalidAmount || invalidFinancing || stale} onPress={run} />
          {preview.error ? <Banner tone="warn">{preview.error.message}</Banner> : null}
          {stale ? <Button variant="outline" label={t('cashSettingsReload')} onPress={onRefresh} /> : null}
          {preview.data ? <FitFigures data={preview.data} /> : null}
          {adoptable ? (
            <Button label={msg('Review proposal in order edit', 'অর্ডার সম্পাদনায় প্রস্তাব দেখুন')}
              onPress={() => onEdit({
                mode: 'amount',
                advance: minorToTakaInput(proposal.advance_minor),
                advanceDate: proposal.advance_date ?? '',
                remainingDate: proposal.remaining_date ?? '',
              }, preview.variables?.cost_dates ?? {})} />
          ) : null}
        </>
      ) : null}
    </Card>
  );
}

function FitFigures({ data }: { data: FitResponse }) {
  const { lang } = usePrefs();
  const msg = (en: string, bn: string) => lang === 'bn' ? bn : en;
  const money = (minor: string | null | undefined) => formatMoney(minor, data.currency);
  const minimum = data.minimum_advance;
  const scenarioLabels = { base: msg('Normal', 'স্বাভাবিক'), downside: msg('Downside', 'প্রতিকূল'), severe: msg('Severe', 'তীব্র প্রতিকূল') };
  return (
    <>
      <SummaryRow label={msg('Forecast as of', 'পূর্বাভাসের ভিত্তি তারিখ')}
        value={`${formatDay(data.forecast_reference_date, lang, true)} · ${data.currency}`} />
      <SummaryRow label={msg('Saved advance cap', 'সংরক্ষিত অগ্রিম সীমা')} value={data.policy.max_advance_bps == null
        ? msg('No cap', 'সীমা নেই') : `${data.policy.max_advance_bps / 100}%`} />
      <SummaryRow label={msg('Saved reserve buffer', 'সংরক্ষিত অতিরিক্ত নগদ')} value={money(data.policy.reserve_buffer_minor)} />
      {([['saved', data.saved], ['result', data.result]] as const).map(([key, summary]) => {
        if (!summary) return null;
        const plan = summary.current_plan;
        return (
          <View key={key} style={{ gap: 6 }}>
            <T>{key === 'saved' ? msg('Saved terms', 'সংরক্ষিত শর্ত') : msg('Proposed terms', 'প্রস্তাবিত শর্ত')}</T>
            <T>{summary.status === 'safe' ? msg('Safe', 'নিরাপদ')
              : summary.status === 'review' ? msg('Review required', 'পর্যালোচনা প্রয়োজন')
              : msg('Not safe', 'নিরাপদ নয়')}</T>
            {plan ? (
              <>
                <SummaryRow label={msg('Advance', 'অগ্রিম')} value={`${money(plan.advance_minor)} · ${formatDay(plan.advance_date, lang, true)}`} />
                <SummaryRow label={msg('Remaining payment', 'বাকি পেমেন্ট')} value={`${money(plan.remaining_minor)} · ${formatDay(plan.remaining_date, lang, true)}`} />
                <SummaryRow label={msg('Downside low cash', 'প্রতিকূল অবস্থায় সর্বনিম্ন নগদ')} value={`${money(plan.headline.lowest_cash_minor)} · ${formatDay(plan.headline.lowest_cash_date, lang, true)}`} />
              </>
            ) : null}
            {summary.messages.map((notice, i) => <Banner key={`${notice.code}:${i}`} tone="soft">{notice.message}</Banner>)}
          </View>
        );
      })}
      {minimum ? (
        <>
          <SummaryRow label={msg('Minimum within policy', 'নীতির মধ্যে ন্যূনতম অগ্রিম')} value={money(minimum.within_policy_minor)} />
          {minimum.within_policy_minor == null ? (
            <SummaryRow label={msg('Financial minimum', 'আর্থিকভাবে ন্যূনতম অগ্রিম')} value={money(minimum.financial_minor)} />
          ) : null}
          {minimum.reason ? <Banner tone="warn">{minimum.reason}</Banner> : null}
        </>
      ) : null}
      {data.comparisons.map((row) => (
        <View key={row.scenario} style={{ gap: 6 }}>
          <T>{scenarioLabels[row.scenario]} · {msg('Saved → Proposed', 'সংরক্ষিত → প্রস্তাবিত')}</T>
          <SummaryRow label={msg('Lowest cash', 'সর্বনিম্ন নগদ')} value={`${money(row.saved_lowest_cash_minor)} → ${money(row.plan_lowest_cash_minor)}`} />
          <SummaryRow label={msg('Extra cash needed', 'অতিরিক্ত প্রয়োজনীয় নগদ')} value={`${money(row.saved_extra_cash_needed_minor)} → ${money(row.plan_extra_cash_needed_minor)}`} />
          <SummaryRow label={msg('Net profit', 'নিট মুনাফা')} value={`${money(row.saved_net_profit_minor)} → ${money(row.plan_net_profit_minor)}`} />
        </View>
      ))}
      {data.notices.map((notice, i) => <Banner key={`${notice.code}:${i}`} tone="soft">{notice.message}</Banner>)}
    </>
  );
}
