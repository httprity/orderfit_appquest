import { useRef, useState } from 'react';
import { Pressable, View } from 'react-native';

import { Banner, Button, Card, List, Pill, QueryBoundary, Row, Screen, SummaryRow, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { ApiError, newIdempotencyKey } from '@/lib/api/client';
import { canWrite, useConfirmOrderInputs, useRole, useStandaloneOrderReview } from '@/lib/api/hooks';
import { useCustomerNames } from '@/lib/api/names';
import { formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

export function StandaloneOrderDraft({ id }: { id: string }) {
  const { t, lang, colors } = usePrefs();
  const review = useStandaloneOrderReview(id);
  const confirm = useConfirmOrderInputs(id);
  const names = useCustomerNames();
  const role = useRole();
  const [acknowledged, setAcknowledged] = useState<string | null>(null);
  const commandRef = useRef<{ hash: string; key: string } | null>(null);
  const writable = canWrite(role);

  return (
    <Screen title={t('reviewInputs')} back>
      <QueryBoundary q={review}>
        {(r) => {
          const o = r.order;
          const hash = r.snapshot_hash;
          const warnings = r.findings.filter((f) => !f.blocking);
          const blocked = r.findings.some((f) => f.blocking);
          const isConfirmed = r.confirmed_snapshot !== null;

          return (
            <>
              <View style={{ gap: 6 }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
                  <T style={{ flex: 1, color: colors.muted }}>{[o.public_ref, names[o.customer_id]].filter(Boolean).join(' · ')}</T>
                  <T fig style={{ fontFamily: fonts.figBold, fontSize: 16 }}>{formatMoney(o.order_value_minor, o.currency)}</T>
                </View>
                <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
                  <Pill tone={isConfirmed ? 'good' : 'neutral'}>{t(isConfirmed ? 'orderConfirmed' : 'orderDraft')}</Pill>
                </View>
              </View>

              <Card style={{ padding: 0, overflow: 'hidden' }}>
                <SummaryRow label={t('dateOrder')} value={formatDay(o.order_date, lang, true)} />
                <SummaryRow label={t('deliveryDate')} value={formatDay(o.delivery_date, lang, true)} />
                <SummaryRow label={t('paymentDay')} value={`${o.payment_days} ${t('day')} · ${t('paymentAnchor')}`} last={!o.supplier_cost} />
                {o.supplier_cost ? (
                  <SummaryRow
                    label={t('costAmount')}
                    value={`${formatMoney(o.supplier_cost.amount_minor, o.currency)} · ${formatDay(o.supplier_cost.event_date, lang, true)}`}
                    last
                  />
                ) : null}
              </Card>

              <Card style={{ padding: 0, overflow: 'hidden' }}>
                <SummaryRow
                  label={t('openingCash')}
                  value={r.opening_cash ? `${formatMoney(r.opening_cash.amount_minor, r.opening_cash.currency)} · ${formatDay(r.opening_cash.as_of_date, lang, true)}` : t('missing')}
                />
                <SummaryRow
                  label={t('minReserve')}
                  value={r.reserve_policy ? `${formatMoney(r.reserve_policy.min_reserve_minor, r.reserve_policy.currency)} · ${formatDay(r.reserve_policy.effective_date, lang, true)}` : t('missing')}
                  last
                />
              </Card>

              {r.obligations.length > 0 ? (
                <View style={{ gap: 6 }}>
                  <T style={{ color: colors.tealDark }}>{t('obligations')}</T>
                  <List>
                    {r.obligations.map((ob) => (
                      <Row
                        key={ob.id}
                        icon={ob.direction === 'in' ? 'wallet' : 'receipt'}
                        title={ob.description}
                        sub={`${formatDay(ob.event_date, lang, true)} · ${ob.source}`}
                        right={<T fig>{ob.direction === 'out' ? '−' : '+'}{formatMoney(ob.amount_minor, o.currency)}</T>}
                      />
                    ))}
                  </List>
                </View>
              ) : null}

              {r.assumptions.length > 0 ? (
                <Card style={{ gap: 4 }}>
                  <T style={{ color: colors.tealDark, fontFamily: fonts.textSemi }}>{t('assumptions')}</T>
                  {r.assumptions.map((item, idx) => (
                    <T key={idx} style={{ color: colors.muted, fontSize: 12 }}>{item}</T>
                  ))}
                </Card>
              ) : null}

              {r.is_stale ? <Banner tone="warn">{t('stale')}</Banner> : null}

              {r.findings.map((finding, idx) => (
                <Banner key={`${finding.code}-${idx}`} tone={finding.blocking ? 'bad' : 'warn'}>{finding.message}</Banner>
              ))}

              {r.confirmed_snapshot ? (
                <Banner tone="good">
                  {t('inputsConfirmed')} · {r.confirmed_snapshot.snapshot_hash.slice(0, 12)} · {formatDay(r.confirmed_snapshot.confirmed_at.slice(0, 10), lang, true)}
                </Banner>
              ) : (
                <>
                  {!writable ? <Banner tone="soft">{t('riskOnly')}</Banner> : null}
                  {writable && warnings.length > 0 && hash ? (
                    <Pressable
                      accessibilityRole="checkbox"
                      accessibilityState={{ checked: acknowledged === hash }}
                      onPress={() => setAcknowledged(acknowledged === hash ? null : hash)}
                      style={{ minHeight: 48, justifyContent: 'center' }}
                    >
                      <T style={{ color: colors.tealDark }}>{acknowledged === hash ? '☑' : '☐'} {t('confirmWarnings')}</T>
                    </Pressable>
                  ) : null}
                  {confirm.error ? (
                    <Banner tone="bad">
                      {t(confirm.error instanceof ApiError && confirm.error.status === 409 ? 'conflict' : 'errorGeneric')}
                    </Banner>
                  ) : null}
                  {confirm.error instanceof ApiError && confirm.error.status === 409 ? (
                    <Button variant="outline" label={t('refreshReview')} onPress={() => void review.refetch()} />
                  ) : null}
                  {writable ? (
                    <Button
                      label={t('confirmInputs')}
                      busy={confirm.isPending}
                      disabled={!hash || blocked || (warnings.length > 0 && acknowledged !== hash)}
                      onPress={() => {
                        if (!hash) return;
                        if (commandRef.current?.hash !== hash) {
                          commandRef.current = { hash, key: newIdempotencyKey() };
                        }
                        confirm.mutate({
                          key: commandRef.current.key,
                          body: {
                            expected_version: r.version,
                            expected_input_version: r.input_version,
                            expected_financial_revision: r.financial_revision,
                            snapshot_hash: hash,
                            acknowledged_warning_codes: warnings.map((w) => w.code),
                          },
                        });
                      }}
                    />
                  ) : null}
                </>
              )}
            </>
          );
        }}
      </QueryBoundary>
    </Screen>
  );
}
