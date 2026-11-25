import { View } from 'react-native';

import { Banner, Card, Pill, QueryBoundary, Screen, SummaryRow, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { useOrder } from '@/lib/api/hooks';
import { useCustomerNames } from '@/lib/api/names';
import { formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

export function StandaloneOrderDraft({ id }: { id: string }) {
  const { t, lang, colors } = usePrefs();
  const order = useOrder(id);
  const names = useCustomerNames();

  return (
    <Screen title={t('draftSaved')} back>
      <QueryBoundary q={order}>
        {(o) => (
          <>
            <View style={{ gap: 6 }}>
              <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
                <T style={{ flex: 1, color: colors.muted }}>{[o.public_ref, names[o.customer_id]].filter(Boolean).join(' · ')}</T>
                <T fig style={{ fontFamily: fonts.figBold, fontSize: 16 }}>{formatMoney(o.order_value_minor, o.currency)}</T>
              </View>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
                <Pill tone="neutral">{t('orderDraft')}</Pill>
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
            <Banner tone="soft">{t('reserveResolvedSeparately')}</Banner>
          </>
        )}
      </QueryBoundary>
    </Screen>
  );
}
