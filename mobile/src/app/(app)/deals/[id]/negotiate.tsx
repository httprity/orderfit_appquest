import { useLocalSearchParams, useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { View } from 'react-native';

import { CashChart } from '@/components/CashChart';
import { Banner, Button, Card, Empty, Field, Pill, QueryBoundary, Screen, StickyBar, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { ApiError, newIdempotencyKey } from '@/lib/api/client';
import { canApprove, canPrepare, canPrepareTerms, demoAdvanceTerms, useDeal, useDraftTerms, useEvaluation, useMessages, useRole, useSeries } from '@/lib/api/hooks';
import { formatDay, formatMoney, formatPercent } from '@/lib/format';
import { config } from '@/lib/config';
import { usePrefs } from '@/lib/i18n';

export default function Negotiate() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { t, lang, colors } = usePrefs();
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

  const bar = (
    <StickyBar>
      <Button
        label={t('sendTerms')}
        disabled={!base?.hard_feasible || !canSend || !exactMessage}
        onPress={() => option && router.push({ pathname: '/deals/[id]/approve', params: { id, optionKey: option.option_key } })}
      />
    </StickyBar>
  );

  return (
    <Screen title={t('paymentTerms')} back bar={bar}>
      {config.dataMode === 'mock' ? <Pill tone="neutral">{t('demoData')}</Pill> : null}
      {deal.data?.is_stale || ev.data?.is_stale ? <Banner tone="warn">{t('stale')}</Banner> : null}
      <QueryBoundary q={ev}>
        {() => (
          <>
            {option && base ? (
              <>
                <Card tone={base.hard_feasible ? 'good' : 'bad'} style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
                  <View style={{ flex: 1 }}>
                    <T style={{ color: colors.muted, fontSize: 12 }}>{t('minCash')}</T>
                    <T fig style={{ fontFamily: fonts.figXBold, fontSize: 24 }}>{formatMoney(base.lowest_balance_minor, currency)}</T>
                  </View>
                  <Pill tone={base.hard_feasible ? 'good' : 'bad'}>{base.hard_feasible ? t('safe') : t('unsafe')}</Pill>
                </Card>
                <QueryBoundary q={series}>
                  {(s) => (
                    <Card style={{ paddingBottom: 8, borderRadius: 18 }}>
                      <CashChart
                        points={s.points}
                        breachDate={base.first_breach_date}
                        unsafe={!base.hard_feasible}
                        minLabel={formatMoney(base.lowest_balance_minor, currency)}
                        reserveLabel={`${t('reserveLabel')} ${formatMoney(s.points[0]?.reserve_minor, currency)}`}
                        markers={[]}
                      />
                    </Card>
                  )}
                </QueryBoundary>
                {base.first_breach_date ? <T style={{ color: colors.muted }}>{t('firstShortfall')}: {formatDay(base.first_breach_date, lang, true)}</T> : null}
              </>
            ) : null}
            {option ? (
              <Card style={{ gap: 8 }}>
                <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                  <T style={{ fontFamily: fonts.textBold, fontSize: 16, flex: 1 }}>{t('paymentTerms')}</T>
                  <T fig style={{ color: colors.tealDark, fontFamily: fonts.figBold }}>{label(option.option_key, option.parameters.deposit_pct, option.parameters.extension.days, !!option.parameters.offer_id)}</T>
                </View>
                {advance ? (
                  <T>{t('plannedAdvance')}: {formatMoney(advance.amountMinor, currency)}</T>
                ) : null}
                {option.parameters.extension.days > 0 ? <T>{t('supplierTerms')}: {option.parameters.extension.days} {t('day')}</T> : null}
                {option.parameters.offer_id ? <T>{t('financingOption')}: {formatMoney(option.borrowed_minor, currency)} · {t('costAmount')}: {formatMoney(option.financing_cost_minor, currency)}</T> : null}
                <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                  {stops.map((entry) => (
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
