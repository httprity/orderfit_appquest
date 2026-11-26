import { LinearGradient } from 'expo-linear-gradient';
import { useRouter } from 'expo-router';
import { Pressable, Text, View } from 'react-native';

import { Icon } from '@/components/Icon';
import { Banner, Button, Card, Empty, IconTile, List, QueryBoundary, Pill, Row, Screen, T } from '@/components/ui';
import { fonts, radius, shadow } from '@/constants/theme';
import { useDeals, useOverview } from '@/lib/api/hooks';
import { NetworkError } from '@/lib/api/client';
import { config } from '@/lib/config';
import { useSession } from '@/lib/auth/session';
import { formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
import { dealStatus } from '@/lib/status';

export default function Overview() {
  const { t, lang, setLang, colors } = usePrefs();
  const router = useRouter();
  const { state } = useSession();
  const isMock = config.dataMode === 'mock';
  const q = useOverview(isMock);
  const deals = useDeals(isMock);
  const name = state.status === 'signed-in' ? state.email.split('@')[0] : '';
  const nameParts = name.split(/[._-]+/).filter(Boolean);
  const initials = (nameParts.length > 1 ? nameParts[0][0] + nameParts[1][0] : name.slice(0, 2)).toUpperCase();

  return (
    <Screen
      title="OrderFit"
      right={
        <Pressable accessibilityRole="button" accessibilityLabel={t('settings')} onPress={() => router.push('/more/settings')} style={{ width: 48, height: 48, alignItems: 'flex-end', justifyContent: 'center' }}>
          <View style={{ width: 38, height: 38, borderRadius: 19, backgroundColor: colors.tealSoft, alignItems: 'center', justifyContent: 'center' }}>
            <Text style={{ color: colors.tealDark, fontFamily: fonts.figBold, fontSize: 12 }}>{initials}</Text>
          </View>
        </Pressable>
      }
    >
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
        <View style={{ flex: 1 }}>
          <T style={{ color: colors.muted, fontFamily: fonts.textSemi }}>{t('goodMorning')}</T>
          <T style={{ fontFamily: fonts.textBold, fontSize: 22 }}>{name}</T>
        </View>
        <Pressable accessibilityRole="button" accessibilityLabel={lang === 'bn' ? 'English' : 'বাংলা'} onPress={() => setLang(lang === 'bn' ? 'en' : 'bn')}
          style={{ minWidth: 48, minHeight: 48, alignItems: 'flex-end', justifyContent: 'center' }}>
          <T style={{ color: colors.tealDark, fontFamily: fonts.textBold, fontSize: 12, backgroundColor: colors.tealSoft, paddingHorizontal: 10, paddingVertical: 5, borderRadius: radius.pill }}>{lang === 'bn' ? 'English' : 'বাংলা'}</T>
        </Pressable>
      </View>
      {isMock ? <QueryBoundary q={q}>
        {(o) => (
          <>
            {q.error instanceof NetworkError ? <Banner tone="warn">{t('offlineSaved')}</Banner> : null}
            <LinearGradient colors={[colors.heroFrom, colors.heroTo]} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }} style={[{ borderRadius: radius.cardLg, paddingVertical: 19, paddingHorizontal: 20, overflow: 'hidden' }, shadow.cash]}>
              <Text accessibilityElementsHidden importantForAccessibility="no" style={{ position: 'absolute', right: 8, top: -14, fontSize: 110, color: 'rgba(255,255,255,0.07)', fontFamily: fonts.figXBold }}>৳</Text>
              <View style={{ flexDirection: 'row', justifyContent: 'space-between', flexWrap: 'wrap', alignItems: 'center', columnGap: 8 }}>
                <Text style={{ color: '#fff', fontFamily: fonts.textSemi, fontSize: 13 }}>{t('cashNow')}</Text>
                {config.dataMode === 'mock' ? <Pill tone="neutral">{t('demoData')}</Pill> : null}
              </View>
              <Text accessibilityLabel={formatMoney(o.kpis.total_balance_minor, o.primary_currency)} style={{ color: '#fff', fontFamily: fonts.figXBold, fontSize: 32, marginTop: 4 }}>{formatMoney(o.kpis.total_balance_minor, o.primary_currency)}</Text>
              <Text style={{ color: '#fff', fontFamily: fonts.textSemi, fontSize: 12, marginTop: 6 }}>
                {t('asOf')}: {formatDay(o.as_of, lang, true)} · {o.primary_currency}
              </Text>
              <Text style={{ color: '#fff', fontFamily: fonts.textSemi, fontSize: 14, marginTop: 8 }}>
                {t('reserveHeadroom')}: {formatMoney(o.kpis.protected_headroom_minor, o.primary_currency)}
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
              <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{t('latestVerdicts')}</T>
              <Pressable accessibilityRole="link" onPress={() => router.navigate('/orders')} style={{ minWidth: 48, minHeight: 48, justifyContent: 'center' }}>
                <T style={{ color: colors.tealDark, fontFamily: fonts.textBold, fontSize: 14 }}>{t('seeAll')}</T>
              </Pressable>
            </View>
            {o.recent_settlements.length === 0 ? (
              <Empty title={t('emptyOrders')} sub={t('emptyOrdersSub')} />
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

            {config.dataMode === 'mock' ? (
              <Card tone="tip" style={{ gap: 10, flexDirection: 'row', alignItems: 'center' }}>
                <IconTile name="clock" />
                <View style={{ flex: 1 }}>
                  <T style={{ fontFamily: fonts.textBold }}>{t('orderEvidence')}</T>
                  <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{t('evidenceTiming')}</T>
                  <T style={{ color: colors.muted, fontSize: 12 }}>{t('evidenceNote')}</T>
                </View>
              </Card>
            ) : null}
            <Card tone="tip" style={{ flexDirection: 'row', gap: 12, alignItems: 'center', borderRadius: 15, padding: 13 }}>
              <View style={{ width: 32, height: 32, borderRadius: 16, backgroundColor: colors.tipIcon, alignItems: 'center', justifyContent: 'center' }}>
                <Icon name="info" color={colors.ink} size={18} />
              </View>
              <T style={{ flex: 1, fontSize: 13 }}>{t('whyReserveSub')}</T>
            </Card>
          </>
        )}
      </QueryBoundary> : (
        <>
          <Banner tone="soft">{t('overviewUnavailable')}</Banner>
          <Button label={t('orders')} onPress={() => router.navigate('/orders')} />
        </>
      )}
    </Screen>
  );
}
