import { useRouter } from 'expo-router';
import { Pressable, View } from 'react-native';

import { OrderRegister } from '@/components/StandaloneOrders';
import { BusinessCashForecast } from '@/components/BusinessCashForecast';
import { CompactAction, ValuePanel } from '@/components/FinancialSummary';
import { Icon } from '@/components/Icon';
import { Banner, Card, Empty, Heading, List, QueryBoundary, Pill, Row, Screen, T } from '@/components/ui';
import { fonts, radius } from '@/constants/theme';
import { canWrite, useDeals, useOverview, useRole } from '@/lib/api/hooks';
import { NetworkError } from '@/lib/api/client';
import { config } from '@/lib/config';
import { formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
import { dealStatus } from '@/lib/status';

export default function Overview() {
  const { t, lang, setLang, colors } = usePrefs();
  const router = useRouter();
  const isMock = config.dataMode === 'mock';
  const q = useOverview(isMock);
  const deals = useDeals(isMock);
  const writer = canWrite(useRole());
  return (
    <Screen title="OrderFit" right={
      <Pressable accessibilityRole="button" onPress={() => setLang(lang === 'bn' ? 'en' : 'bn')}
        style={{ minWidth: 48, minHeight: 48, justifyContent: 'center', alignItems: 'center' }}>
        <T style={{ color: colors.accentInk, fontFamily: fonts.textBold }}>{lang === 'bn' ? 'English' : 'বাংলা'}</T>
      </Pressable>
    }>
      {isMock ? <QueryBoundary q={q}>
        {(o) => (
          <>
            {q.error instanceof NetworkError ? <Banner tone="warn">{t('offlineSaved')}</Banner> : null}
            <ValuePanel label={t('cashNow')} value={formatMoney(o.kpis.total_balance_minor, o.primary_currency)}
              icon="wallet" context={`${t('asOf')} · ${formatDay(o.as_of, lang, true)} · ${o.primary_currency}`}
              badge={<Pill tone="neutral">{t('demoData')}</Pill>}
              footer={<View style={{ paddingVertical: 12, paddingHorizontal: 18, gap: 4 }}>
                <T style={{ color: colors.accentInk }}>{t('reserveHeadroom')}</T>
                <T fig style={{ fontSize: 19 }}>{formatMoney(o.kpis.protected_headroom_minor, o.primary_currency)}</T>
              </View>}
            />

            <OrderShortcut writer={writer} />
            <View style={{ flexDirection: 'row', gap: 8 }}>
              {([
                { icon: 'wallet', label: 'cash', route: '/cash' },
                { icon: 'message', label: 'messages', route: '/more/messages' },
                { icon: 'phone', label: 'yourPlan', route: '/plan' },
              ] as const).map((item) => (
                <Pressable key={item.route} accessibilityRole="button" onPress={() => router.push(item.route)}
                  style={({ pressed }) => ({ flex: 1, minWidth: 0, alignItems: 'center', paddingVertical: 12, paddingHorizontal: 4, gap: 6,
                    backgroundColor: pressed ? colors.accentSoft : colors.surface, borderRadius: radius.field, borderWidth: 1, borderColor: colors.line })}>
                  <Icon name={item.icon} size={22} color={colors.accent} />
                  <T style={{ textAlign: 'center', fontFamily: fonts.textSemi, fontSize: 13 }}>{t(item.label)}</T>
                </Pressable>
              ))}
            </View>

            {o.data_warnings.length ? (
              <Card tone="warn">
                {o.data_warnings.map((w, i) => (
                  <T key={i} style={{ fontSize: 13 }}>{typeof w === 'string' ? w : JSON.stringify(w)}</T>
                ))}
              </Card>
            ) : null}

            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
              <T style={{ fontFamily: fonts.textBold, fontSize: 19 }}>{t('latestVerdicts')}</T>
              <Pressable accessibilityRole="link" onPress={() => router.navigate('/orders')} style={{ minWidth: 48, minHeight: 48, justifyContent: 'center' }}>
                <T style={{ color: colors.accentInk, fontFamily: fonts.textBold, fontSize: 14 }}>{t('seeAll')}</T>
              </Pressable>
            </View>
            {o.recent_settlements.length === 0 ? (
              <Empty title={t('emptyOrders')} sub={writer ? t('emptyOrdersSub') : undefined} />
            ) : (
              <List>
                {o.recent_settlements.map((r) => {
                  const d = deals.data?.items.find((x) => x.id === r.deal_id);
                  const st = d ? dealStatus(d.status) : null;
                  const verdict = r.status === 'safe' ? t('safe') : r.status === 'declined' ? t('unsafe') : r.status === 'review' ? t('review') : t('safeWithChanges');
                  return (
                    <Row key={r.id} icon="receipt" title={`${r.public_ref} · ${r.customer_name}`} sub={`${formatMoney(r.amount_minor, d?.currency ?? o.primary_currency)} · ${st ? t(st.key) : formatDay(r.evaluated_at, lang)}`} right={<Pill tone={r.status === 'safe' ? 'good' : r.status === 'declined' ? 'bad' : 'warn'}>{verdict}</Pill>} onPress={() => router.push({ pathname: '/deals/[id]', params: { id: r.deal_id } })} />
                  );
                })}
              </List>
            )}

          </>
        )}
      </QueryBoundary> : (
        <>
          <BusinessCashForecast />
          {writer ? <OrderShortcut writer /> : null}
          <CompactAction stretch filled label={t('openCashLedger')} icon="wallet" onPress={() => router.navigate('/cash')} />
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
            <Heading title={t('orders')} />
            <CompactAction label={t('seeAll')} onPress={() => router.navigate('/orders')} />
          </View>
          <OrderRegister preview />
        </>
      )}
    </Screen>
  );
}

function OrderShortcut({ writer }: { writer: boolean }) {
  const { colors, t } = usePrefs();
  const router = useRouter();
  return (
    <Pressable accessibilityRole="button" onPress={() => router.push(writer ? '/deals/new' : '/orders')}
      style={({ pressed }) => ({ flexDirection: 'row', alignItems: 'center', gap: 12, minHeight: 62,
        paddingHorizontal: 14, paddingVertical: 10, borderWidth: 1, borderColor: colors.highlight,
        borderRadius: radius.card, backgroundColor: pressed ? colors.accentSoft : colors.surface })}>
      <View style={{ padding: 8, borderRadius: 20, backgroundColor: colors.accent }}>
        <Icon name={writer ? 'plus' : 'order'} size={19} color={colors.onAccent} />
      </View>
      <T style={{ flex: 1, fontFamily: fonts.textBold, fontSize: 17 }}>{t(writer ? 'newCheck' : 'orders')}</T>
      <Icon name="chevron" size={16} color={colors.accentInk} />
    </Pressable>
  );
}
