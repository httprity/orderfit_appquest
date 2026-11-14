import { useLocalSearchParams, useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { View } from 'react-native';

import { CalculationDetails, CashResult, OrderRef, ResultChart } from '@/components/CashResult';
import { Banner, Button, Card, Empty, Field, Pill, QueryBoundary, Screen, Segmented, StickyBar, StopSlider, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { ApiError, newIdempotencyKey } from '@/lib/api/client';
import { canApprove, canPrepare, canPrepareTerms, demoAdvanceTerms, useDeal, useDraftTerms, useEvaluation, useMessages, useRole, useSeries } from '@/lib/api/hooks';
import { formatMoney, formatPercent } from '@/lib/format';
import { config } from '@/lib/config';
import { usePrefs } from '@/lib/i18n';

export default function Negotiate() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { t, colors } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const deal = useDeal(id);
  const ev = useEvaluation(deal.data?.live_evaluation_id ?? null, id);
  const messages = useMessages(id);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [recipient, setRecipient] = useState('');
  const draftKey = useRef<{ body: string; key: string } | null>(null);

  const stops = (ev.data?.option_catalogue ?? ev.data?.ranked_candidates ?? []).filter((o) => o.parameters.kind === 'accept');
  const option = stops.find((o) => o.option_key === (selectedKey ?? ev.data?.recommended_option_key)) ?? stops[0];
  const base = option?.scenarios.find((s) => s.scenario === 'base');
  const series = useSeries(option ? ev.data?.id : null, option?.option_key ?? 'as_is');
  const current = canPrepareTerms(deal.data) && !ev.data?.is_stale;
  const canSend = canApprove(role) && current;
  const draft = useDraftTerms(deal.data, ev.data?.id, option?.option_key);
  const matchingMessage = messages.data?.items.some((m) => m.identity.option.option_key === option?.option_key && !m.is_stale && !m.blockers.length);
  const exactMessage = matchingMessage && (config.dataMode === 'live' || deal.data?.status === 'awaiting_approval');
  const currency = deal.data?.currency;
  const advance = demoAdvanceTerms(ev.data?.id, option?.option_key);
  const label = (key: string, pct: number, extension: number, financed: boolean) => {
    const terms = demoAdvanceTerms(ev.data?.id, key);
    if (terms) return t(terms.day === 1 ? 'advanceDayOne' : 'advanceDayEight');
    if (financed) return t('financingOption');
    if (extension) return t('supplierTerms');
    return formatPercent(pct);
  };

  const hasTimingComparison = stops.some((entry) => demoAdvanceTerms(ev.data?.id, entry.option_key)?.day === 8);
  const depositStops = stops.filter((entry) => !entry.parameters.offer_id && entry.parameters.extension.days === 0 && demoAdvanceTerms(ev.data?.id, entry.option_key)?.day !== 8);
  const otherStops = stops.filter((entry) => entry.parameters.offer_id || entry.parameters.extension.days > 0);
  const showSlider = hasTimingComparison && depositStops.length > 1 && depositStops.length <= 6 && new Set(depositStops.map((entry) => entry.parameters.deposit_pct)).size === depositStops.length;
  const depositIndex = depositStops.findIndex((entry) => entry.option_key === option?.option_key || (advance && entry.parameters.deposit_pct === option?.parameters.deposit_pct));

  const bar = (
    <StickyBar>
      <Button
        label={t('sendTerms')}
        trailingIcon="send"
        disabled={!base?.hard_feasible || !canSend || !exactMessage}
        onPress={() => option && router.push({ pathname: '/deals/[id]/approve', params: { id, optionKey: option.option_key } })}
      />
    </StickyBar>
  );

  return (
    <Screen title={t('paymentTerms')} back bar={bar} right={deal.data ? <OrderRef value={deal.data.public_ref} /> : undefined}>
      {config.dataMode === 'mock' ? <Pill tone="neutral">{t('demoData')}</Pill> : null}
      {deal.data?.is_stale || ev.data?.is_stale ? <Banner tone="warn">{t('stale')}</Banner> : null}
      <QueryBoundary q={ev}>
        {() => (
          <>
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
            {option ? (
              <Card style={{ gap: 8 }}>
                <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                  <T style={{ fontFamily: fonts.textBold, fontSize: 16, flex: 1 }}>{t(advance || depositStops.includes(option) ? 'advanceQ' : 'paymentTerms')}</T>
                  <T fig style={{ flexShrink: 1, textAlign: 'right', color: colors.tealDark, fontFamily: fonts.figXBold, fontSize: 19 }}>{advance ? formatMoney(advance.amountMinor, currency) : depositStops.includes(option) ? formatPercent(option.parameters.deposit_pct) : label(option.option_key, option.parameters.deposit_pct, option.parameters.extension.days, !!option.parameters.offer_id)}</T>
                </View>
                {advance ? <T style={{ color: colors.muted }}>{formatPercent(option.parameters.deposit_pct)} · {t('orderValue')}</T> : null}
                {showSlider ? <StopSlider stops={depositStops.map((entry) => formatPercent(entry.parameters.deposit_pct))} index={depositIndex} onChange={(index) => setSelectedKey(depositStops[index].option_key)} /> : null}
                {hasTimingComparison ? <View style={{ borderTopWidth: 1, borderColor: colors.line, paddingTop: 12, gap: 7 }}>
                  <T style={{ color: colors.muted }}>{t('whichDay')}</T>
                  <Segmented variant="tiles" value={option.option_key} onChange={setSelectedKey} items={stops.flatMap((entry) => {
                    const timing = demoAdvanceTerms(ev.data?.id, entry.option_key);
                    return timing ? [{ key: entry.option_key, label: t(timing.day === 1 ? 'advanceDayOne' : 'advanceDayEight') }] : [];
                  })} />
                </View> : null}
                {option.parameters.extension.days > 0 ? <T>{t('supplierTerms')}: {option.parameters.extension.days} {t('day')}</T> : null}
                {option.parameters.offer_id ? <T>{t('financingOption')}: {formatMoney(option.borrowed_minor, currency)} · {t('costAmount')}: {formatMoney(option.financing_cost_minor, currency)}</T> : null}
                <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                  {(showSlider ? otherStops : stops).map((entry) => (
                    <Button key={entry.option_key} variant={entry.option_key === option.option_key ? 'primary' : 'outline'}
                      label={label(entry.option_key, entry.parameters.deposit_pct, entry.parameters.extension.days, !!entry.parameters.offer_id)}
                      onPress={() => setSelectedKey(entry.option_key)} />
                  ))}
                </View>
              </Card>
            ) : <Empty title={t('emptyGeneric')} />}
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
          </>
        )}
      </QueryBoundary>
    </Screen>
  );
}
