import { useLocalSearchParams, useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { View } from 'react-native';

import { CalculationDetails, CashResult, OrderRef, ResultChart } from '@/components/CashResult';
import { Disclosure, FittingCta, OrderFitting, useOrderFitting } from '@/components/OrderFitting';
import { MockApparelWhatIf } from '@/components/MockApparelWhatIf';
import { WhatIfPreview } from '@/components/WhatIfPreview';
import { Banner, Button, Card, Field, Pill, QueryBoundary, Screen, StickyBar, SummaryRow, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { ApiError, newIdempotencyKey } from '@/lib/api/client';
import { isFeatureAvailable } from '@/lib/api/availability';
import {
  canApprove,
  canPrepare,
  canPrepareTerms,
  useDeal,
  useDraftTerms,
  useEvaluation,
  useMessages,
  useMobileEvaluation,
  usePrepareMobileBundle,
  useRole,
  useSeries,
  useStandaloneOrderReview,
} from '@/lib/api/hooks';
import { config } from '@/lib/config';
import { usePrefs } from '@/lib/i18n';

export default function Negotiate() {
  if (config.dataMode !== 'mock') return <LiveNegotiate />;
  return <MockNegotiate />;
}

function LiveNegotiate() {
  const { id, optionKey } = useLocalSearchParams<{ id: string; optionKey?: string }>();
  const { t, colors } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const review = useStandaloneOrderReview(id);
  const evalId = review.data?.confirmed_snapshot ? review.data.latest_evaluation_id : null;
  const ev = useMobileEvaluation(evalId);
  const prepare = usePrepareMobileBundle(id);
  const [recipient, setRecipient] = useState('');
  const keyRef = useRef<{ scope: string; key: string } | null>(null);

  const options = ev.data ? [ev.data.as_is, ...ev.data.counter_terms] : [];
  const feasibleOptions = options.filter((o) => o.kind === 'accept' && o.hard_feasible);
  const selected =
    feasibleOptions.find((o) => o.option_key === optionKey) ??
    feasibleOptions.find((o) => o.option_key === ev.data?.recommended_option_key) ??
    feasibleOptions[0];

  const stale = !!review.data?.is_stale || !!ev.data?.is_stale;
  const writable = canPrepare(role);
  const approvable = canApprove(role);
  const validEmail = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(recipient.trim());

  const returnedBundle = prepare.data;
  const prepared =
    returnedBundle &&
    !returnedBundle.is_stale &&
    returnedBundle.order_id === id &&
    returnedBundle.business_id === review.data?.order.business_id &&
    returnedBundle.evaluation_id === ev.data?.id &&
    returnedBundle.option_key === selected?.option_key &&
    returnedBundle.recipient === recipient.trim() &&
    returnedBundle.order_version === review.data?.version &&
    returnedBundle.input_version === review.data?.input_version &&
    returnedBundle.financial_revision === review.data?.financial_revision
      ? returnedBundle
      : undefined;

  const bar = prepared ? (
    <StickyBar>
      <Button
        label={t('sendTerms')}
        trailingIcon="send"
        disabled={stale || !approvable}
        onPress={() =>
          router.push({
            pathname: '/deals/[id]/approve',
            params: { id, bundleId: prepared.id },
          })
        }
      />
    </StickyBar>
  ) : undefined;

  return (
    <Screen
      title={t('paymentTerms')}
      back
      bar={bar}
      right={review.data ? <OrderRef value={review.data.order.public_ref} /> : undefined}
    >
      {stale ? <Banner tone="warn">{t('stale')}</Banner> : null}
      {!isFeatureAvailable('orderFitting', config.dataMode) ? <Banner tone="soft">{t('fitUnavailable')}</Banner> : null}
      <QueryBoundary q={review}>
        {(r) =>
          !r.confirmed_snapshot ? (
            <Banner tone="warn">{t('whatIfConfirmFirst')}</Banner>
          ) : (
            <>
              <WhatIfPreview
                orderId={id}
                orderRef={r.order.public_ref}
                snapshotId={r.confirmed_snapshot.snapshot_id}
                inputVersion={r.input_version}
                financialRevision={r.financial_revision}
                currency={r.order.currency}
                writable={writable}
                stale={stale}
                onRefresh={() => {
                  void review.refetch();
                  void ev.refetch();
                }}
              />
              {!r.latest_evaluation_id ? (
                <Banner tone="warn">{t('noPreparedMessage')}</Banner>
              ) : (
                <QueryBoundary q={ev}>
              {() => (
                <>
                  {selected ? (
                    <Card style={{ padding: 0, overflow: 'hidden' }}>
                      <SummaryRow label={t('tabNew')} value={selected.option_key} />
                      <SummaryRow label={t('depositTerm')} value={`${selected.deposit_pct}%`} />
                      <SummaryRow
                        label={t('extensionTerm')}
                        value={selected.extension_days > 0 ? `+${selected.extension_days}d` : '0d'}
                        last
                      />
                    </Card>
                  ) : (
                    <Banner tone="warn">{t('noPreparedMessage')}</Banner>
                  )}

                  {writable && selected && !stale ? (
                    <Card style={{ gap: 10 }}>
                      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                        <Pill tone="neutral">{t('sandboxBadge')}</Pill>
                        <Pill tone="neutral">EMAIL</Pill>
                      </View>
                      <Field
                        label={t('recipientEmail')}
                        autoCapitalize="none"
                        keyboardType="email-address"
                        value={recipient}
                        onChangeText={setRecipient}
                      />
                      {prepare.error ? (
                        <Banner tone="bad">
                          {t(prepare.error instanceof ApiError && prepare.error.status === 409 ? 'conflict' : 'errorGeneric')}
                        </Banner>
                      ) : null}
                      <Button
                        label={t('prepareMessage')}
                        busy={prepare.isPending}
                        disabled={!validEmail}
                        onPress={() => {
                          if (!ev.data) return;
                          const trimmed = recipient.trim();
                          const scope = JSON.stringify([
                            r.order.business_id,
                            id,
                            ev.data.id,
                            selected.option_key,
                            trimmed,
                            r.version,
                            r.input_version,
                            r.financial_revision,
                          ]);
                          const previousBundleExpired = prepared &&
                            new Date(prepared.expires_at).getTime() <= Date.now();
                          if (keyRef.current?.scope !== scope || previousBundleExpired) {
                            keyRef.current = { scope, key: newIdempotencyKey() };
                          }
                          prepare.mutate(
                            {
                              key: keyRef.current.key,
                              body: {
                                evaluation_id: ev.data.id,
                                option_key: selected.option_key,
                                recipient: trimmed,
                                expected_version: r.version,
                                expected_input_version: r.input_version,
                                expected_financial_revision: r.financial_revision,
                              },
                            },
                          );
                        }}
                      />
                    </Card>
                  ) : null}

                  {prepared ? (
                    <Card style={{ gap: 8 }}>
                      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
                        <T style={{ fontFamily: fonts.textSemi, color: colors.accentInk }}>{prepared.channel.toUpperCase()}</T>
                        <Pill tone="neutral">{t('sandboxBadge')}</Pill>
                      </View>
                      <SummaryRow label={t('recipientEmail')} value={prepared.recipient} />
                      <SummaryRow label="Subject" value={prepared.subject} last />
                      <T style={{ color: colors.ink, fontSize: 14, lineHeight: 20 }}>{prepared.body}</T>
                    </Card>
                  ) : null}

                  {!approvable ? <Banner tone="soft">{t('riskOnly')}</Banner> : null}
                </>
              )}
            </QueryBoundary>
              )}
            </>
          )
        }
      </QueryBoundary>
    </Screen>
  );
}

function MockNegotiate() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { t } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const deal = useDeal(id);
  const ev = useEvaluation(deal.data?.live_evaluation_id ?? null, id);
  const messages = useMessages(id);
  const [recipient, setRecipient] = useState('');
  const draftKey = useRef<{ body: string; key: string } | null>(null);

  const stops = (ev.data?.option_catalogue ?? ev.data?.ranked_candidates ?? []).filter((o) => o.parameters.kind === 'accept');
  const option = stops.find((o) => o.option_key === ev.data?.recommended_option_key) ?? stops[0];
  const base = option?.scenarios.find((s) => s.scenario === 'base');
  const series = useSeries(option ? ev.data?.id : null, option?.option_key ?? 'as_is');
  const current = canPrepareTerms(deal.data) && !ev.data?.is_stale;
  const canSend = canApprove(role) && current;
  const draft = useDraftTerms(deal.data, ev.data?.id, option?.option_key);
  const matchingMessage = messages.data?.items.some((m) => m.identity.option.option_key === option?.option_key && !m.is_stale && !m.blockers.length);
  const exactMessage = matchingMessage && (config.dataMode === 'live' || deal.data?.status === 'awaiting_approval');
  const currency = deal.data?.currency;
  const fitting = useOrderFitting(id, deal.data, ev.data);
  const abovePolicy = !!option && fitting.cap !== null && Math.round(option.parameters.deposit_pct * 100) > fitting.cap;

  const bar = <StickyBar><FittingCta f={fitting} /></StickyBar>;

  return (
    <Screen title={t('paymentTerms')} back bar={bar} right={deal.data ? <OrderRef value={deal.data.public_ref} /> : undefined}>
      <Pill tone="neutral">{t('demoData')}</Pill>
      {deal.data?.is_stale || ev.data?.is_stale ? <Banner tone="warn">{t('stale')}</Banner> : null}
      <QueryBoundary q={ev}>
        {() => (
          <>
            {deal.data && ev.data && <MockApparelWhatIf
              key={[id, ev.data.id, deal.data.version, deal.data.financial_revision].join(':')}
              deal={deal.data} evaluation={ev.data}
            />}
            {deal.data && ev.data ? <OrderFitting f={fitting} deal={deal.data} evaluation={ev.data} /> : null}
            <Disclosure title={t('approvalTerms')}>
              {abovePolicy ? <Banner tone="warn">{t('abovePolicyApproval')}</Banner> : null}
              {option && base ? (
                <>
                  <CashResult minimum={base.lowest_balance_minor} firstBreach={base.first_breach_date} unsafe={!base.hard_feasible} currency={currency}>
                    <QueryBoundary q={series}>
                      {(s) => <ResultChart points={s.points} firstBreach={base.first_breach_date} unsafe={!base.hard_feasible} minimum={base.lowest_balance_minor} currency={currency} markers={[]} />}
                    </QueryBoundary>
                  </CashResult>
                  <CalculationDetails />
                </>
              ) : null}
              {!canApprove(role) ? <Banner tone="soft">{t('riskOnly')}</Banner> : null}
              {current && base?.hard_feasible && !exactMessage && messages.isSuccess ? <Banner tone="soft">{t('noPreparedMessage')}</Banner> : null}
              {config.dataMode === 'live' && current && base?.hard_feasible && canPrepare(role) && deal.data?.inputs.customer_id && messages.isSuccess && !exactMessage ? (
                <Card style={{ gap: 10 }}>
                  <Pill tone="neutral">{t('sandboxBadge')}</Pill>
                  <Field label={t('recipientEmail')} autoCapitalize="none" keyboardType="email-address" value={recipient} onChangeText={setRecipient} />
                  {draft.error ? <Banner tone="bad">{t(draft.error instanceof ApiError && draft.error.status === 409 ? 'conflict' : 'errorGeneric')}</Banner> : null}
                  <Button label={t('prepareMessage')} busy={draft.isPending} disabled={!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(recipient.trim())} onPress={() => {
                    const body = JSON.stringify([option?.option_key, recipient.trim(), deal.data?.version]);
                    if (draftKey.current?.body !== body) draftKey.current = { body, key: newIdempotencyKey() };
                    draft.mutate({ recipient: recipient.trim(), key: draftKey.current.key });
                  }} />
                </Card>
              ) : null}
              <Button
                label={t('sendTerms')}
                trailingIcon="send"
                disabled={!base?.hard_feasible || !canSend || !exactMessage || abovePolicy}
                onPress={() => option && router.push({ pathname: '/deals/[id]/approve', params: { id, optionKey: option.option_key } })}
              />
            </Disclosure>
          </>
        )}
      </QueryBoundary>
    </Screen>
  );
}
