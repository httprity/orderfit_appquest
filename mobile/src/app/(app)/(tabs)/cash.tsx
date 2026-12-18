import { cashForecastKey } from '@/lib/api/cash-query-keys';
import { useRouter } from 'expo-router';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { useWindowDimensions, View } from 'react-native';

import { BusinessCashForecast } from '@/components/BusinessCashForecast';
import { CompactAction, ObligationDetails, ValuePanel } from '@/components/FinancialSummary';
import { CashEntrySheet, type CashEntryTarget } from '@/components/CashEntrySheet';
import { CashChart, type ChartMarker } from '@/components/CashChart';
import { ChequeSection } from '@/components/ChequeSection';
import { RegisterResults, RegisterSearch, useRegisterSearch } from '@/components/RegisterSearch';
import { Banner, Button, Card, Empty, Field, Heading, IconTile, Pill, QueryBoundary, Screen, Segmented, Sheet, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { PendingCashCommandError, useCashObligationHistory, useSaveCashEntry } from '@/lib/api/cash-entries';
import { PendingCashCommandNotice } from '@/components/PendingCashCommandNotice';
import { isFeatureAvailable } from '@/lib/api/availability';
import {
  canManageCash,
  useCashEvents,
  useCashFlow,
  useCorrectSettlement,
  useCashPostingSearch,
  useMobileObligations,
  useOverview,
  useRecordCashEvent,
  useRole,
  useBusinessId,
  useCancellationFlows,
} from '@/lib/api/hooks';
import { type CashEventView } from '@/lib/api/screen-types';
import type { MobileCancellationFlowView, MobileObligationSummaryView, MobileSettlementView } from '@/lib/api/orderfit';
import { ApiError, get, mutate, newIdempotencyKey } from '@/lib/api/client';
import type { components } from '@/lib/api/mobile-generated-api';
import { config } from '@/lib/config';
import { asciiDigits, bangladeshToday, formatDay, formatMoney, isActualCashDate, isRealCalendarDate } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

export default function Cash() {
  const { t } = usePrefs();
  const router = useRouter();
  if (!isFeatureAvailable('cashFlow', config.dataMode)) {
    if (isFeatureAvailable('settlements', config.dataMode)) {
      return <LiveCash />;
    }
    return (
      <Screen title={t('cash')}>
        <Banner tone="soft">{t('cashUnavailable')}</Banner>
        <Button variant="outline" label={t('openCashSettings')} onPress={() => router.push('/more/settings')} />
      </Screen>
    );
  }
  return <MockCash />;
}

function LiveCash() {
  const { t, lang, colors } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const obligations = useMobileObligations();
  const cancellationFlows = useCancellationFlows();
  const history = useCashObligationHistory();
  const historyItems = history.data?.pages.flatMap((page) => page.items) ?? [];
  const postingSearch = useRegisterSearch();
  const postings = useCashPostingSearch(postingSearch.query);
  const obligationItems = obligations.data?.pages.flatMap((page) => page.items) ?? [];
  const [settleTarget, setSettleTarget] = useState<MobileObligationSummaryView | null>(null);
  const [cancelFlowTarget, setCancelFlowTarget] = useState<MobileCancellationFlowView | null>(null);
  const [dateTarget, setDateTarget] = useState<MobileObligationSummaryView | null>(null);
  const [correctTarget, setCorrectTarget] = useState<{
    obligation: MobileObligationSummaryView;
    settlement: MobileSettlementView;
  } | null>(null);
  const [unallocOpen, setUnallocOpen] = useState(false);
  const [entryTarget, setEntryTarget] = useState<CashEntryTarget | null>(null);
  const cashManager = canManageCash(role);
  const twoColumns = useWindowDimensions().width >= 700;
  const historyById = new Map(historyItems.map((entry) => [entry.id, entry]));
  const superseded = historyItems.filter((entry) => entry.superseded_by_id);
  const today = bangladeshToday();

  return (
    <Screen title={t('cash')} right={<CompactAction label={t('cashSettingsLabel')} onPress={() => router.push('/more/settings')} />}>
      <BusinessCashForecast />
      {cashManager ? <PendingCashCommandNotice /> : null}
      {cashManager ? (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          <View style={{ flexGrow: 1, flexBasis: 126 }}>
            <CompactAction stretch primary icon="plus" label={t('recordPostedCash')} onPress={() => setEntryTarget({ kind: 'posted' })} />
          </View>
          <View style={{ flexGrow: 1, flexBasis: 136 }}>
            <CompactAction stretch filled icon="receipt" label={t('recordExpected')} onPress={() => setEntryTarget({ kind: 'expected' })} />
          </View>
        </View>
      ) : null}
      <Heading title={t('obligationsTitle')} />
      <QueryBoundary q={{
        ...obligations,
        data: obligationItems,
        error: obligations.isFetchNextPageError ? null : obligations.error,
      }}>
        {(items) =>
          items.length === 0 ? (
            <Empty title={t('noObligations')} icon="cash" />
          ) : (
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-start', columnGap: '2%', rowGap: 10 }}>
              {items.map((ob) => {
                const incoming = ob.direction === 'in';
                const statusLabel =
                  ob.status === 'settled'
                    ? t('settledStatus')
                    : ob.status === 'partial'
                      ? t('partialStatus')
                      : ob.status === 'cancelled'
                        ? (lang === 'bn' ? 'বাতিল' : 'Cancelled')
                        : ob.status === 'avoided'
                          ? (lang === 'bn' ? 'এড়ানো খরচ' : 'Avoided')
                          : t('openStatus');
                const standalone = historyById.get(ob.id);
                const originals = ob.settlements.filter((s) => !s.corrects_settlement_id);
                return (
                  <Card key={ob.id} style={{ width: twoColumns ? '49%' : '100%', padding: 14, paddingBottom: 4, gap: 6 }}>
                    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                      <T style={{ flex: 1, fontFamily: fonts.textBold, fontSize: 16 }}>{ob.description}</T>
                      <Pill symbol={false} tone={ob.status === 'settled' ? 'good' : ob.status === 'partial' ? 'warn' : 'neutral'}>{statusLabel}</Pill>
                    </View>
                    <View style={{ gap: 2 }}>
                      <T style={{ color: colors.muted, fontSize: 13 }}>{t('remainingBalance')}</T>
                      <T fig style={{ fontSize: 25, fontFamily: fonts.figBold, color: incoming ? colors.green : colors.ink }}>
                        {formatMoney(ob.remaining_minor, 'BDT')}
                      </T>
                    </View>
                    <T style={{ color: colors.muted }}>
                      {t(incoming ? 'inflow' : 'outflow')} · {t('dueDateLabel')} {formatDay(ob.due_date, lang, true)}
                    </T>
                    {ob.cancellation_status === 'committed' ? (
                      <T style={{ color: colors.amber, fontSize: 12 }}>
                        {lang === 'bn' ? 'বাতিলের পরও পরিশোধযোগ্য বিল' : 'Payable after order cancellation'}
                      </T>
                    ) : null}
                    {ob.forecast_status === 'unscheduled' ? <T>{lang === 'bn' ? 'মেয়াদ পেরিয়েছে · পূর্বাভাসে নেই' : 'Overdue · excluded from forecast'}</T> : null}
                    {ob.forecast_date && ob.forecast_status !== 'original' ? (
                      <T>{ob.forecast_status === 'immediate' ? (lang === 'bn' ? 'এখনই পরিশোধযোগ্য' : 'Due immediately') : (lang === 'bn' ? 'সংশোধিত প্রত্যাশিত তারিখ' : 'Revised expected date')} · {formatDay(ob.forecast_date, lang, true)}</T>
                    ) : null}
                    <ObligationDetails primary={cashManager && ob.remaining_minor !== '0'
                      ? <CompactAction label={t('recordSettlement')} onPress={() => setSettleTarget(ob)} />
                      : undefined}>
                      <T style={{ color: colors.muted, fontSize: 12 }}>
                        {t('originalAmount')} {formatMoney(ob.original_amount_minor, 'BDT')} · {t('settledLabel')}{' '}
                        {formatMoney(ob.settled_minor, 'BDT')}
                        {ob.cancelled_minor && ob.cancelled_minor !== '0'
                          ? ` · ${lang === 'bn' ? 'বাতিল' : 'Cancelled'} ${formatMoney(ob.cancelled_minor, 'BDT')}`
                          : ''}
                      </T>
                      {standalone ? (
                        <>
                          <T style={{ color: colors.muted, fontSize: 12 }}>
                            {t('expectedCash')} · {standalone.source}
                            {standalone.correction_reason ? ` · ${standalone.correction_reason}` : ''}
                          </T>
                          {cashManager && !standalone.superseded_by_id && ob.settlements.length === 0 ? (
                            <CompactAction filled label={t('correctObligation')}
                              onPress={() => setEntryTarget({ kind: 'correct', entry: standalone })} />
                          ) : null}
                        </>
                      ) : null}
                      {originals.length > 0 ? (
                        <View style={{ gap: 4, paddingTop: 4, borderTopWidth: 1, borderTopColor: colors.line }}>
                          {originals.map((s) => (
                            <View
                              key={s.id}
                              style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}
                            >
                              <T style={{ fontSize: 12, color: colors.muted }}>
                                {formatDay(s.effective_date, lang, true)} · {formatMoney(s.delta_minor, 'BDT')}
                                {s.effective_date > today ? ` · ${t('futureActualReview')}` : ''}
                              </T>
                              {cashManager && s.cash_posting_kind && s.cash_posting_kind !== 'cheque_clearance' ? (
                                <Button
                                  variant="outline"
                                  label={t('correctSettlement')}
                                  onPress={() => setCorrectTarget({ obligation: ob, settlement: s })}
                                />
                              ) : null}
                            </View>
                          ))}
                        </View>
                      ) : null}
                      {cashManager && ob.remaining_minor !== '0' ? (
                        <CompactAction filled label={lang === 'bn' ? 'প্রত্যাশিত তারিখ সংশোধন' : 'Revise expected date'} onPress={() => setDateTarget(ob)} />
                      ) : null}
                    </ObligationDetails>
                  </Card>
                );
              })}
            </View>
          )
        }
      </QueryBoundary>
      {obligations.hasNextPage ? (
        <Button
          variant="outline"
          label={t(obligations.isFetchNextPageError ? 'retry' : 'loadMoreObligations')}
          busy={obligations.isFetchingNextPage}
          disabled={obligations.isFetching}
          onPress={() => void obligations.fetchNextPage()}
        />
      ) : null}
      {obligations.isFetchNextPageError ? (
        <Banner tone="bad">{t('errorGeneric')}</Banner>
      ) : null}

      {history.isError ? <Banner tone="bad">{t('cashHistoryUnavailable')}</Banner> : null}
      {history.isFetchNextPageError ? <Banner tone="bad">{t('errorGeneric')}</Banner> : null}
      {superseded?.length ? (
        <View style={{ gap: 6 }}>
          <T style={{ fontFamily: fonts.textBold, fontSize: 14 }}>{t('cashCorrectionHistory')}</T>
          {superseded.map((entry) => (
            <Card key={entry.id} style={{ padding: 10, gap: 4 }}>
              <T style={{ fontFamily: fonts.textBold }}>{entry.description}</T>
              <T style={{ color: colors.muted, fontSize: 12 }}>
                {formatDay(entry.due_date, lang, true)} · {t(entry.direction === 'in' ? 'inflow' : 'outflow')}
                {' · '}{formatMoney(entry.amount_minor)} · {entry.source}
              </T>
              <T style={{ color: colors.muted, fontSize: 12 }}>
                {t('replacedCashEntry')} · {entry.superseded_by_reason}
              </T>
            </Card>
          ))}
        </View>
      ) : null}
      {history.hasNextPage ? (
        <Button
          variant="outline"
          label={t(history.isFetchNextPageError ? 'retry' : 'loadMoreCashHistory')}
          busy={history.isFetchingNextPage}
          disabled={history.isFetching}
          onPress={() => void history.fetchNextPage()}
        />
      ) : null}
      <ChequeSection obligations={obligationItems} />
      {cancellationFlows.isError ? (
        <>
          <Banner tone="bad">{lang === 'bn'
            ? 'বাতিল নগদ প্রবাহ লোড হয়নি। এগুলো খালি নয়; আবার চেষ্টা করুন।'
            : 'Cancellation cash flows could not be loaded. They may not be empty; retry before acting.'}</Banner>
          <Button variant="outline" label={t('retry')} onPress={() => void cancellationFlows.refetch()} />
        </>
      ) : null}
      {cancellationFlows.data && cancellationFlows.data.length > 0 ? (
        <View style={{ gap: 8 }}>
          <T style={{ fontFamily: fonts.textBold, fontSize: 17 }}>
            {lang === 'bn' ? 'অর্ডার বাতিল প্রবাহ' : 'Cancellation cash flows'}
          </T>
          {cancellationFlows.data.map((fl) => {
            const incoming = fl.direction === 'in';
            return (
              <Card key={fl.id} style={{ padding: 12, gap: 6 }}>
                <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                  <T style={{ fontFamily: fonts.textBold, fontSize: 14, flex: 1 }}>
                    {fl.kind.replace(/_/g, ' ')}
                  </T>
                  <T fig style={{ fontFamily: fonts.figXBold, fontSize: 15, color: incoming ? colors.green : colors.redInk }}>
                    {t('remainingBalance')} {formatMoney(fl.remaining_minor, 'BDT')}
                  </T>
                </View>
                <T style={{ color: colors.muted, fontSize: 12 }}>
                  {t(incoming ? 'inflow' : 'outflow')} · {t('dueDateLabel')} {formatDay(fl.effective_date, lang, true)} ·{' '}
                  {t('originalAmount')} {formatMoney(fl.amount_minor, 'BDT')} · {t('settledLabel')} {formatMoney(fl.settled_minor, 'BDT')}
                </T>
                {canManageCash(role) && fl.remaining_minor !== '0' ? (
                  <Button
                    variant="outline"
                    label={lang === 'bn' ? 'প্রকৃত নগদ নথিভুক্ত করুন' : 'Record actual movement'}
                    onPress={() => setCancelFlowTarget(fl)}
                  />
                ) : null}
              </Card>
            );
          })}
        </View>
      ) : null}
      {cancelFlowTarget ? (
        <CancellationFlowSheet flow={cancelFlowTarget} onClose={() => setCancelFlowTarget(null)} />
      ) : null}
      {dateTarget ? <ObligationDateSheet obligation={dateTarget} onClose={() => setDateTarget(null)} /> : null}

      {canManageCash(role) ? (
        <Button variant="outline" label={t('recordUnallocated')} onPress={() => setUnallocOpen(true)} />
      ) : (
        <Banner tone="soft">{t('riskOnly')}</Banner>
      )}

      <T style={{ fontFamily: fonts.textBold, fontSize: 17 }}>{t('cashPostingsTitle')}</T>
      <RegisterSearch label="searchCashPostings" search={postingSearch} />
      <RegisterResults query={postings} search={postingSearch} more="loadMoreCashPostings"
        empty={<Empty title={t('noPostings')} icon="cash" />}>
        {(items) => (
            <View style={{ gap: 8 }}>
              {items.map((p) => {
                const incoming = p.direction === 'in';
                const canReverse = !p.corrects_posting_id && !p.reversed
                  && (p.kind === 'unallocated' || p.kind === 'cash_entry');
                const postingLabel = p.kind === 'cash_entry'
                  ? t(p.corrects_posting_id ? 'cashReversal' : 'postedCash')
                  : p.kind === 'unallocated' ? t('unallocatedCash') : p.kind;
                return (
                  <Card key={p.id} style={{ padding: 11, gap: 3 }}>
                    <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: 8 }}>
                      <T style={{ fontFamily: fonts.textBold, fontSize: 13 }}>
                        {postingLabel}
                        {p.reference ? ` · ${p.reference}` : ''}
                      </T>
                      <T fig style={{ fontFamily: fonts.figXBold, color: incoming ? colors.green : colors.redInk, fontSize: 14 }}>
                        {formatMoney(p.amount_minor, 'BDT')}
                      </T>
                    </View>
                    <T style={{ color: colors.muted, fontSize: 12 }}>
                      {formatDay(p.effective_date, lang, true)} · {t(incoming ? 'inflow' : 'outflow')}
                      {p.correction_reason ? ` · ${p.correction_reason}` : ''}
                      {p.reversed ? ` · ${t('reversedCashEntry')}` : ''}
                      {p.effective_date > today ? ` · ${t('futureActualReview')}` : ''}
                    </T>
                    {cashManager && canReverse ? (
                      <Button variant="outline" label={t('reversePosting')}
                        onPress={() => setEntryTarget({ kind: 'reverse', entry: p })} />
                    ) : null}
                    {p.reconciliation_minor && p.reconciliation_minor !== '0' ? (
                      <T>{lang === 'bn' ? 'হিসাব মেলানো প্রয়োজন' : 'Needs reconciliation'} · {formatMoney(p.reconciliation_minor, 'BDT')}</T>
                    ) : null}
                  </Card>
                );
              })}
            </View>
        )}
      </RegisterResults>

      {settleTarget ? <SettleSheet obligation={settleTarget} onClose={() => setSettleTarget(null)} /> : null}
      {correctTarget ? (
        <CorrectSettlementSheet
          obligation={correctTarget.obligation}
          settlement={correctTarget.settlement}
          onClose={() => setCorrectTarget(null)}
        />
      ) : null}
      {unallocOpen ? <UnallocatedSheet onClose={() => setUnallocOpen(false)} /> : null}
      {entryTarget ? <CashEntrySheet target={entryTarget} onClose={() => setEntryTarget(null)} /> : null}
    </Screen>
  );
}

function toMinorUnits(taka: string, allowZero = false): string | null {
  const clean = taka.replace(/,/g, '').trim();
  if (!/^\d+$/.test(clean)) return null;
  const stripped = clean.replace(/^0+(?=\d)/, '');
  if (stripped === '0') return allowZero ? '0' : null;
  return `${stripped}00`;
}

function ObligationDateSheet({ obligation, onClose }: { obligation: MobileObligationSummaryView; onClose: () => void }) {
  const { t, lang } = usePrefs();
  const b = useBusinessId();
  const queryClient = useQueryClient();
  const path = `/businesses/${b}/obligations/${obligation.id}/date-revisions`;
  const [day, setDay] = useState('');
  const [reason, setReason] = useState('');
  const command = useRef<{ payload: string; key: string } | null>(null);
  const history = useQuery({
    queryKey: ['obligation-date-revisions', b, obligation.id],
    queryFn: () => get<components['schemas']['ObligationDateRevisionView'][]>(path),
  });
  const save = useMutation({
    mutationFn: () => {
      const latest = history.data?.[history.data.length - 1];
      const body = { expected_date: asciiDigits(day).trim(), reason: reason.trim(), expected_revision: latest?.revision ?? obligation.date_revision ?? 0 };
      const payload = JSON.stringify(body);
      if (command.current?.payload !== payload) command.current = { payload, key: newIdempotencyKey() };
      return mutate(path, 'POST', body, { idempotencyKey: command.current.key });
    },
    onSuccess: async () => {
      const keys = [
        cashForecastKey(b),
        ...['obligation-date-revisions', 'mobile-obligations', 'order-review', 'order',
          'orders', 'cash-settings', 'mobile-evaluation'].map((key) => [key, b]),
      ];
      await Promise.all(keys.map((queryKey) => queryClient.invalidateQueries({ queryKey })));
      onClose();
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) void history.refetch();
    },
  });
  const title = lang === 'bn' ? 'প্রত্যাশিত তারিখ সংশোধন' : 'Revise expected date';
  return (
    <Sheet open onClose={onClose} title={title} closeLabel={t('cancel')} icon="wallet">
      <T>{t('dueDateLabel')} {formatDay(obligation.due_date, lang, true)} · {formatMoney(obligation.remaining_minor, 'BDT')}</T>
      <Field label={title} value={day} onChangeText={setDay} placeholder="YYYY-MM-DD" />
      <Field label={lang === 'bn' ? 'কারণ বা প্রমাণ' : 'Reason or evidence'} value={reason} onChangeText={setReason} />
      {history.data?.map((entry) => <T key={entry.revision}>{formatDay(entry.expected_date, lang, true)} · {entry.reason}</T>)}
      {save.error || history.isError ? <Banner tone="bad">{t('errorGeneric')}</Banner> : null}
      <Button label={title} busy={save.isPending} disabled={!history.isSuccess || !isRealCalendarDate(asciiDigits(day).trim()) || !reason.trim()} onPress={() => save.mutate()} />
    </Sheet>
  );
}

function SettleSheet({ obligation, onClose }: { obligation: MobileObligationSummaryView; onClose: () => void }) {
  const { t } = usePrefs();
  const rec = useSaveCashEntry();
  const [amount, setAmount] = useState('');
  const [date, setDate] = useState('');
  const [ref, setRef] = useState('');
  const locked = rec.isPending || rec.isSuccess;
  const today = bangladeshToday();
  const amountMinor = toMinorUnits(amount);
  const valid = amountMinor !== null && isActualCashDate(date, today);
  const dateError = date.length === 10
    ? !isRealCalendarDate(date) ? t('invalidCalendarDate') : date > today ? t('futureCashDateError') : null
    : null;
  const errorMsg =
    rec.error instanceof ApiError && rec.error.code === 'OVER_ALLOCATION'
      ? t('overAllocationError')
      : rec.error instanceof ApiError && rec.error.code === 'FUTURE_CASH_DATE'
        ? t('futureCashDateError')
        : rec.error instanceof ApiError && rec.error.status === 409
          ? t('conflict')
          : t('errorGeneric');

  return (
    <Sheet open onClose={() => { if (!rec.isPending) onClose(); }} title={t('recordSettlement')} closeLabel={t('cancel')} icon="wallet">
      <Banner tone="soft">
        {obligation.description} · {t('remainingBalance')} {formatMoney(obligation.remaining_minor, 'BDT')}
      </Banner>
      <Field label={t('paymentAmount')} value={amount} onChangeText={(v) => setAmount(asciiDigits(v))} keyboardType="number-pad" suffix="৳" />
      <Field label={t('effectiveDate')} placeholder="YYYY-MM-DD" value={date} onChangeText={(v) => setDate(asciiDigits(v))} autoCapitalize="none" />
      {dateError ? <Banner tone="warn">{dateError}</Banner> : null}
      <Field label={t('trxId')} value={ref} onChangeText={setRef} autoCapitalize="characters" />
      {rec.error instanceof PendingCashCommandError ? (
        <PendingCashCommandNotice />
      ) : rec.isError ? <Banner tone="bad">{errorMsg}</Banner> : null}
      {rec.isSuccess ? <Banner tone="good">{t('saved')}</Banner> : null}
      <Button
        label={t('recordSettlement')}
        busy={rec.isPending}
        disabled={!valid || locked}
        onPress={() => {
          if (!amountMinor || locked) return;
          // Persisted command identity: a retry after a lost response reuses the original key.
          rec.mutate({
            kind: 'settle',
            id: obligation.id,
            body: {
              amount_minor: amountMinor,
              effective_date: date,
              ...(ref.trim() ? { reference: ref.trim() } : {}),
            },
          });
        }}
      />
    </Sheet>
  );
}

function UnallocatedSheet({ onClose }: { onClose: () => void }) {
  const { t } = usePrefs();
  const rec = useSaveCashEntry();
  const [dir, setDir] = useState<'in' | 'out'>('in');
  const [amount, setAmount] = useState('');
  const [date, setDate] = useState('');
  const [ref, setRef] = useState('');
  const today = bangladeshToday();
  const amountMinor = toMinorUnits(amount);
  const valid = amountMinor !== null && isActualCashDate(date, today);
  const locked = rec.isPending || rec.isSuccess;
  const dateError = date.length === 10
    ? !isRealCalendarDate(date) ? t('invalidCalendarDate') : date > today ? t('futureCashDateError') : null
    : null;

  return (
    <Sheet open onClose={() => { if (!rec.isPending) onClose(); }} title={t('recordUnallocated')} closeLabel={t('cancel')} icon="wallet">
      <Segmented value={dir} onChange={(v) => { if (!locked) setDir(v); }} items={[{ key: 'in', label: t('inflow') }, { key: 'out', label: t('outflow') }]} />
      <Field label={t('paymentAmount')} value={amount} editable={!locked} onChangeText={(v) => setAmount(asciiDigits(v))} keyboardType="number-pad" suffix="৳" />
      <Field label={t('effectiveDate')} placeholder="YYYY-MM-DD" value={date} editable={!locked} onChangeText={(v) => setDate(asciiDigits(v))} autoCapitalize="none" />
      {dateError ? <Banner tone="warn">{dateError}</Banner> : null}
      <Field label={t('trxId')} value={ref} editable={!locked} onChangeText={setRef} autoCapitalize="characters" />
      {rec.error instanceof PendingCashCommandError ? (
        <PendingCashCommandNotice />
      ) : rec.isError ? (
        <Banner tone="bad">{t(rec.error instanceof ApiError && rec.error.code === 'FUTURE_CASH_DATE' ? 'futureCashDateError' : 'errorGeneric')}</Banner>
      ) : null}
      {rec.isSuccess ? <Banner tone="good">{t('saved')}</Banner> : null}
      <Button
        label={t('recordUnallocated')}
        busy={rec.isPending}
        disabled={!valid || locked}
        onPress={() => {
          if (!amountMinor || locked) return;
          // Persisted command identity: a retry after a lost response reuses the original key.
          rec.mutate({
            kind: 'unallocated',
            body: {
              direction: dir,
              amount_minor: amountMinor,
              effective_date: date,
              ...(ref.trim() ? { reference: ref.trim() } : {}),
            },
          });
        }}
      />
    </Sheet>
  );
}

function CorrectSettlementSheet({
  obligation,
  settlement,
  onClose,
}: {
  obligation: MobileObligationSummaryView;
  settlement: MobileSettlementView;
  onClose: () => void;
}) {
  const { t } = usePrefs();
  const corr = useCorrectSettlement();
  const [amount, setAmount] = useState('');
  const [date, setDate] = useState(settlement.effective_date);
  const [reason, setReason] = useState('');
  const previous = useRef<{ body: string; key: string } | null>(null);
  const today = bangladeshToday();
  const amountMinor = toMinorUnits(amount, true);
  const valid = amountMinor !== null && isActualCashDate(date, today) && date >= settlement.effective_date && reason.trim().length > 0;
  const dateError = date.length === 10
    ? !isRealCalendarDate(date)
      ? t('invalidCalendarDate')
      : date > today
        ? t('futureCashDateError')
        : date < settlement.effective_date
          ? t('correctionBeforeOriginal')
          : null
    : null;

  return (
    <Sheet open onClose={onClose} title={t('correctSettlement')} closeLabel={t('cancel')} icon="wallet">
      <Banner tone="soft">
        {obligation.description} · {formatMoney(settlement.delta_minor, 'BDT')}
      </Banner>
      <Field label={t('correctedAmount')} value={amount} onChangeText={(v) => setAmount(asciiDigits(v))} keyboardType="number-pad" suffix="৳" />
      <Field label={t('effectiveDate')} placeholder="YYYY-MM-DD" value={date} onChangeText={(v) => setDate(asciiDigits(v))} autoCapitalize="none" />
      {dateError ? <Banner tone="warn">{dateError}</Banner> : null}
      <Field label={t('correctionReason')} value={reason} onChangeText={setReason} />
      {corr.isError ? (
        <Banner tone="bad">
          {corr.error instanceof ApiError && corr.error.code === 'OVER_ALLOCATION'
            ? t('overAllocationError')
            : corr.error instanceof ApiError && corr.error.code === 'FUTURE_CASH_DATE'
              ? t('futureCashDateError')
              : corr.error instanceof ApiError && corr.error.code === 'INVALID_CORRECTION_DATE'
                ? t('correctionBeforeOriginal')
                : t('errorGeneric')}
        </Banner>
      ) : null}
      {corr.isSuccess ? <Banner tone="good">{t('saved')}</Banner> : null}
      <Button
        label={t('correctSettlement')}
        busy={corr.isPending}
        disabled={!valid || corr.isSuccess}
        onPress={() => {
          if (amountMinor === null) return;
          const payload = {
            corrected_amount_minor: amountMinor,
            effective_date: date,
            reason: reason.trim(),
          };
          const body = JSON.stringify({ settlementId: settlement.id, ...payload });
          if (previous.current?.body !== body) previous.current = { body, key: newIdempotencyKey() };
          corr.mutate({ settlementId: settlement.id, body: payload, key: previous.current.key });
        }}
      />
    </Sheet>
  );
}

function MockCash() {
  const { t, lang, colors } = usePrefs();
  const flow = useCashFlow();
  const events = useCashEvents();
  const ov = useOverview();
  const role = useRole();
  const [open, setOpen] = useState(false);

  const markers: ChartMarker[] = (events.data?.items ?? []).filter((e) => !e.voided_at).map((e) => ({ date: e.event.event_date, tone: e.event.direction === 'in' ? 'in' : 'out' }));

  return (
    <Screen title={t('cash')}>
      <QueryBoundary q={ov}>
        {(o) => (
          <ValuePanel icon="wallet" label={t('cashNow')} value={formatMoney(o.kpis.total_balance_minor, o.primary_currency)}
            context={`${t('lastUpdated')} · ${formatDay(o.as_of, lang, true)}`}
            badge={<Pill tone="neutral">{t('demoData')}</Pill>}
            footer={<View style={{ paddingVertical: 12, paddingHorizontal: 18, gap: 3 }}>
              <T style={{ color: colors.accentInk }}>{t('netCashFlow')}</T>
              <T fig style={{ fontSize: 20 }}>{formatMoney(o.cashflow.total_net_minor, o.primary_currency)}</T>
              <T style={{ color: colors.muted, fontSize: 13 }}>{t('events30')} · {o.primary_currency}</T>
            </View>}
          />
        )}
      </QueryBoundary>

      {canManageCash(role) ? <Button label={t('recordPayment')} onPress={() => setOpen(true)} /> : null}

      <QueryBoundary q={flow}>
        {(s) => (
          <Card style={{ padding: 14, paddingBottom: 8, borderRadius: 18 }}>
            <View style={{ flexDirection: 'row', gap: 8, alignItems: 'center', marginBottom: 8 }}>
              <IconTile name="wallet" size={32} />
              <T style={{ fontFamily: fonts.textBold, fontSize: 15 }}>{t('events30')}</T>
            </View>
            <CashChart points={s.points} breachDate={null} unsafe={false} minLabel="—" reserveLabel={`${t('reserveLabel')} ${formatMoney(s.points[0]?.reserve_minor, s.currency)}`} markers={markers} showBaseline={false} />
            <Banner tone="warn">{t('rule2B')}</Banner>
          </Card>
        )}
      </QueryBoundary>

      <T style={{ fontFamily: fonts.textBold, fontSize: 17 }}>{t('cashEvents')}</T>
      <QueryBoundary q={events}>
        {({ items }) => {
          const visible = items.filter((event) => !event.voided_at).sort((a, b) => a.event.event_date.localeCompare(b.event.event_date));
          return visible.length === 0 ? <Empty title={t('emptyGeneric')} icon="cash" /> : (
            <View>
              {visible.map((event, i) => (
                <CashEvent key={event.id} event={event.event} currency={ov.data?.primary_currency} last={i === visible.length - 1} />
              ))}
            </View>
          );
        }}
      </QueryBoundary>

      {open && canManageCash(role) ? <RecordSheet open onClose={() => setOpen(false)} /> : null}
    </Screen>
  );
}

function CashEvent({ event, currency, last }: { event: CashEventView['event']; currency?: string; last: boolean }) {
  const { t, lang, colors } = usePrefs();
  const [day, month] = formatDay(event.event_date, lang).split(' ');
  const incoming = event.direction === 'in';
  const direction = t(incoming ? 'inflow' : 'outflow');
  return (
    <View style={{ flexDirection: 'row', gap: 10 }}>
      <View style={{ width: 48, alignItems: 'center' }}>
        <View accessibilityLabel={formatDay(event.event_date, lang, true)} style={{ width: 48, minHeight: 47, paddingVertical: 4, borderRadius: 11, backgroundColor: colors.accentSoft, alignItems: 'center', justifyContent: 'center' }}>
          <T fig style={{ color: colors.accentInk, fontFamily: fonts.figXBold, fontSize: 17 }}>{day}</T>
          <T style={{ color: colors.accentInk, fontFamily: fonts.textBold, fontSize: 10 }}>{month}</T>
        </View>
        {!last ? <View style={{ flex: 1, width: 2, backgroundColor: colors.line }} /> : null}
      </View>
      <Card style={{ flex: 1, marginBottom: last ? 0 : 8, minWidth: 0, padding: 11, gap: 3 }}>
        <T style={{ fontFamily: fonts.textBold, fontSize: 14 }}>{event.description ?? event.invoice_ref ?? direction}</T>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', columnGap: 8 }}>
          <T style={{ color: colors.muted, fontSize: 12 }}>{direction}</T>
          <T fig style={{ fontFamily: fonts.figXBold, color: incoming ? colors.green : colors.redInk, fontSize: 14 }}>{formatMoney(event.amount_minor, currency)}</T>
        </View>
      </Card>
    </View>
  );
}

function RecordSheet({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = usePrefs();
  const rec = useRecordCashEvent();
  const [amount, setAmount] = useState('');
  const [date, setDate] = useState('');
  const [dir, setDir] = useState<'in' | 'out'>('in');
  const [ref, setRef] = useState('');
  const previous = useRef<{ body: string; key: string } | null>(null);
  const parsed = new Date(date + 'T00:00:00Z');
  const valid = /^\d+$/.test(amount.replace(/,/g, '')) && /[1-9]/.test(amount) && /^\d{4}-\d{2}-\d{2}$/.test(date) && !isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === date;
  return (
    <Sheet open={open} onClose={onClose} title={t('recordPayment')} closeLabel={t(rec.isSuccess ? 'done' : 'cancel')} icon="wallet">
      <Banner tone="soft">{t('ownerOnlySub')}</Banner>
      <Segmented value={dir} onChange={setDir} items={[{ key: 'in', label: t('inflow') }, { key: 'out', label: t('outflow') }]} />
      <Field label={t('paymentAmount')} value={amount} onChangeText={(value) => setAmount(asciiDigits(value))} keyboardType="number-pad" suffix="৳" />
      <Field label={t('paymentDate')} placeholder="YYYY-MM-DD" value={date} onChangeText={(value) => setDate(asciiDigits(value))} autoCapitalize="none" />
      <Field label={t('trxId')} value={ref} onChangeText={setRef} autoCapitalize="characters" />
      {rec.isError ? <Banner tone="bad">{t(rec.error instanceof ApiError && rec.error.status === 409 ? 'conflict' : 'errorGeneric')}</Banner> : null}
      {rec.isSuccess ? <Banner tone="good">{t('saved')}</Banner> : null}
      <Button label={t('recordPayment')} busy={rec.isPending} disabled={!valid || rec.isSuccess} onPress={() => {
        const payload = { dateIso: date, amountTaka: amount, direction: dir, description: ref.trim() };
        const body = JSON.stringify(payload);
        if (previous.current?.body !== body) previous.current = { body, key: newIdempotencyKey() };
        rec.mutate({ ...payload, key: previous.current.key });
      }} />
    </Sheet>
  );
}

function CancellationFlowSheet({
  flow,
  onClose,
}: {
  flow: MobileCancellationFlowView;
  onClose: () => void;
}) {
  const { t, lang } = usePrefs();
  const postFlow = useSaveCashEntry();
  const [amountMinor, setAmountMinor] = useState(flow.remaining_minor);
  const [date, setDate] = useState(() => bangladeshToday());
  const [reference, setReference] = useState('');
  const valid =
    /^\d+$/.test(amountMinor.trim()) &&
    amountMinor.trim() !== '0' &&
    isActualCashDate(date.trim()) &&
    isRealCalendarDate(date.trim());

  return (
    <Sheet
      open
      onClose={() => { if (!postFlow.isPending) onClose(); }}
      title={lang === 'bn' ? 'বাতিল নগদ প্রবাহ নথিভুক্ত করুন' : 'Record cancellation cash movement'}
      closeLabel={t('cancel')}
      icon="wallet"
    >
      <T style={{ fontSize: 13 }}>
        {flow.kind.replace(/_/g, ' ')} · {t('remainingBalance')} {formatMoney(flow.remaining_minor, 'BDT')}
      </T>
      <Field
        label={lang === 'bn' ? 'পরিমাণ (পয়সা / minor)' : 'Amount (minor units)'}
        value={amountMinor}
        onChangeText={(value) => setAmountMinor(asciiDigits(value))}
        keyboardType="number-pad"
      />
      <Field
        label={t('paymentDate')}
        placeholder="YYYY-MM-DD"
        value={date}
        onChangeText={(value) => setDate(asciiDigits(value))}
        autoCapitalize="none"
      />
      <Field
        label={t('trxId')}
        value={reference}
        onChangeText={setReference}
        autoCapitalize="characters"
      />
      {postFlow.error instanceof PendingCashCommandError ? (
        <PendingCashCommandNotice />
      ) : postFlow.error ? (
        <Banner tone="bad">
          {t(postFlow.error instanceof ApiError && postFlow.error.status === 409 ? 'conflict' : 'errorGeneric')}
        </Banner>
      ) : null}
      <Button
        label={t('recordPayment')}
        busy={postFlow.isPending}
        disabled={!valid || postFlow.isPending}
        onPress={() => {
          if (postFlow.isPending) return;
          // Persisted command identity: a retry after a lost response reuses the original key.
          postFlow.mutate(
            {
              kind: 'flow_posting',
              id: flow.id,
              body: {
                amount_minor: amountMinor.trim(),
                effective_date: date.trim(),
                reference: reference.trim() || null,
              },
            },
            { onSuccess: onClose },
          );
        }}
      />
    </Sheet>
  );
}
