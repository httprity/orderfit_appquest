import { LinearGradient } from 'expo-linear-gradient';
import { useRouter } from 'expo-router';
import { Pressable, Text, View } from 'react-native';

import { Icon } from '@/components/Icon';
import { Card, Empty, Fab, List, QueryBoundary, Pill, Row, Screen, T } from '@/components/ui';
import { fonts, radius, shadow } from '@/constants/theme';
import { useDeals, useOverview } from '@/lib/api/hooks';
import { useSession } from '@/lib/auth/session';
import { formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
import { dealStatus } from '@/lib/status';

export default function Overview() {
  const { t, lang, colors } = usePrefs();
  const router = useRouter();
  const { state } = useSession();
  const q = useOverview();
  const deals = useDeals();
  const name = state.status === 'signed-in' ? state.email.split('@')[0] : '';
  const nameParts = name.split(/[._-]+/).filter(Boolean);
  const initials = (nameParts.length > 1 ? nameParts[0][0] + nameParts[1][0] : name.slice(0, 2)).toUpperCase();

  return (
    <Screen
      title="OrderFit"
      right={
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={t('settings')}
          hitSlop={6}
          onPress={() => router.push('/more/settings')}
          style={{ width: 36, height: 36, borderRadius: 18, backgroundColor: colors.tealSoft, alignItems: 'center', justifyContent: 'center' }}
        >
          <Text style={{ color: colors.tealDark, fontFamily: fonts.figBold, fontSize: 12 }}>{initials}</Text>
        </Pressable>
      }
      fab={<Fab label={t('newCheck')} onPress={() => router.push('/deals/new')} />}
    >
      <View>
        <T style={{ color: colors.muted, fontFamily: fonts.textSemi }}>{t('goodMorning')}</T>
        <T style={{ fontFamily: fonts.textBold, fontSize: 22 }}>{name}</T>
      </View>
      <QueryBoundary q={q}>
        {(o) => (
          <>
            <LinearGradient colors={[colors.heroFrom, colors.heroTo]} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }} style={[{ borderRadius: radius.cardLg, paddingVertical: 19, paddingHorizontal: 20, overflow: 'hidden' }, shadow.cash]}>
              <Text style={{ position: 'absolute', right: 8, top: -14, fontSize: 110, color: 'rgba(255,255,255,0.07)', fontFamily: fonts.figXBold }}>৳</Text>
              <Text style={{ color: 'rgba(255,255,255,0.85)', fontFamily: fonts.textSemi, fontSize: 13 }}>{t('cashNow')}</Text>
              <Text accessibilityLabel={formatMoney(o.kpis.total_balance_minor)} style={{ color: '#fff', fontFamily: fonts.figXBold, fontSize: 32, marginTop: 4 }}>{formatMoney(o.kpis.total_balance_minor)}</Text>
              <Text style={{ color: 'rgba(255,255,255,0.8)', fontFamily: fonts.textSemi, fontSize: 12, marginTop: 6 }}>
                {t('asOf')}: {formatDay(o.as_of, lang)} · {t('minReserve')}: {formatMoney(o.reserve_floor_minor)}
              </Text>
            </LinearGradient>

            {o.data_warnings.length ? (
              <Card tone="warn">
                {o.data_warnings.map((w, i) => (
                  <T key={i} style={{ fontSize: 13 }}>{typeof w === 'string' ? w : JSON.stringify(w)}</T>
                ))}
              </Card>
            ) : null}

            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
              <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{t('recentOrders')}</T>
              <T onPress={() => router.navigate('/orders')} style={{ color: colors.teal, fontFamily: fonts.textBold, fontSize: 13 }}>{t('seeAll')}</T>
            </View>
            {o.recent_settlements.length === 0 ? (
              <Empty title={t('emptyOrders')} sub={t('emptyOrdersSub')} />
            ) : (
              <List>
                {o.recent_settlements.map((r) => {
                  const d = deals.data?.items.find((x) => x.id === r.deal_id);
                  const st = d ? dealStatus(d.status) : null;
                  return (
                    <Row key={r.id} icon="receipt" title={`${r.public_ref} · ${r.customer_name}`} sub={formatMoney(r.amount_minor)} right={st ? <Pill tone={st.tone}>{t(st.key)}</Pill> : <Pill tone="neutral">{r.status_label}</Pill>} onPress={() => router.push({ pathname: '/deals/[id]', params: { id: r.deal_id } })} />
                  );
                })}
              </List>
            )}

            <Card tone="tip" style={{ flexDirection: 'row', gap: 12, alignItems: 'center', borderRadius: 15, padding: 13 }}>
              <View style={{ width: 32, height: 32, borderRadius: 16, backgroundColor: colors.tipIcon, alignItems: 'center', justifyContent: 'center' }}>
                <Icon name="info" color={colors.ink} size={18} />
              </View>
              <T style={{ flex: 1, fontSize: 13 }}>{o.delay_sensitivity[0]?.recommendation ?? t('whyReserveSub')}</T>
            </Card>
          </>
        )}
      </QueryBoundary>
    </Screen>
  );
}
