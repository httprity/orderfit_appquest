import { useLocalSearchParams, useRouter } from 'expo-router';
import { useRef, useState } from 'react';

import { CalculationDetails, CashResult, OrderRef, ResultChart } from '@/components/CashResult';
import { Disclosure, FittingCta, OrderFitting, useOrderFitting } from '@/components/OrderFitting';
import { Banner, Button, Card, Field, Pill, QueryBoundary, Screen, StickyBar } from '@/components/ui';
import { ApiError, newIdempotencyKey } from '@/lib/api/client';
import { canApprove, canPrepare, canPrepareTerms, useDeal, useDraftTerms, useEvaluation, useMessages, useRole, useSeries } from '@/lib/api/hooks';
import { config } from '@/lib/config';
import { usePrefs } from '@/lib/i18n';

export default function Negotiate() {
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
  // The evaluation's own option is only sendable when it respects the saved business advance policy.
  const abovePolicy = !!option && fitting.cap !== null && Math.round(option.parameters.deposit_pct * 100) > fitting.cap;

  // One contextual primary action: fit the order, then preview the fitted plan in Cash check.
  const bar = <StickyBar><FittingCta f={fitting} /></StickyBar>;

  return (
    <Screen title={t('paymentTerms')} back bar={bar} right={deal.data ? <OrderRef value={deal.data.public_ref} /> : undefined}>
      {config.dataMode === 'mock' ? <Pill tone="neutral">{t('demoData')}</Pill> : null}
      {deal.data?.is_stale || ev.data?.is_stale ? <Banner tone="warn">{t('stale')}</Banner> : null}
      <QueryBoundary q={ev}>
        {() => (
          <>
            {deal.data && ev.data ? <OrderFitting f={fitting} deal={deal.data} evaluation={ev.data} /> : null}
            {/* The evaluation's prepared option and its approval flow, kept below the recommendation. */}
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
