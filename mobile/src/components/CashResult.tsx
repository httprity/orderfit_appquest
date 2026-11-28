import { useState, type ReactNode } from 'react';
import { View } from 'react-native';

import { CashChart, type ChartMarker } from '@/components/CashChart';
import { Banner, Card, InlineAction, Pill, Sheet, T } from '@/components/ui';
import { fonts, shadow } from '@/constants/theme';
import type { SeriesPoint } from '@/lib/api/generated-api';
import { formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

export function CashResult({ minimum, firstBreach, unsafe, currency, children }: {
  minimum: string | undefined; firstBreach: string | null | undefined; unsafe: boolean; currency?: string; children: ReactNode;
}) {
  const { colors, t, lang } = usePrefs();
  return (
    <Card style={{ borderRadius: 18, borderColor: unsafe ? colors.redBorder : colors.greenBorder, paddingHorizontal: 14, paddingTop: 15, paddingBottom: 8, ...shadow.chart }}>
      <View style={{ flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between', gap: 8, minHeight: 68 }}>
        <View style={{ flex: 1 }}>
          <T style={{ color: colors.muted, fontFamily: fonts.textSemi, fontSize: 12 }}>{t('minCash')}</T>
          <T fig style={{ fontFamily: fonts.figXBold, fontSize: 31, letterSpacing: -1, color: unsafe ? colors.redInk : colors.accentInk }}>{formatMoney(minimum, currency)}</T>
        </View>
        {minimum ? <Pill tone={unsafe ? 'bad' : 'good'}>{t(unsafe ? 'unsafe' : 'safe')}</Pill> : null}
      </View>
      {children}
      {firstBreach ? <T style={{ color: colors.redInk, fontSize: 12, marginBottom: 6 }}>{t('firstShortfall')} · {formatDay(firstBreach, lang)}</T> : null}
    </Card>
  );
}

export function ResultChart({ points, firstBreach, minimum, unsafe, currency, markers, showBaseline, domain }: {
  points: readonly SeriesPoint[]; firstBreach?: string | null; minimum?: string; unsafe: boolean;
  currency?: string; markers: readonly ChartMarker[]; showBaseline?: boolean; domain?: { lo: number; hi: number };
}) {
  const { t } = usePrefs();
  return (
    <CashChart points={points} breachDate={firstBreach ?? null} unsafe={unsafe} minLabel={formatMoney(minimum, currency)}
      reserveLabel={`${t('reserveLabel')} ${formatMoney(points[0]?.reserve_minor, currency)}`}
      markers={markers} showBaseline={showBaseline} domain={domain} />
  );
}

export function CalculationDetails() {
  const { t, colors } = usePrefs();
  const [open, setOpen] = useState(false);
  return (
    <>
      <InlineAction label={t('howCalc')} icon="receipt" onPress={() => setOpen(true)} />
      <Sheet icon="receipt" open={open} onClose={() => setOpen(false)} title={t('calcKicker')} closeLabel={t('gotIt')}>
        {([['rule1T', 'rule1B'], ['rule2T', 'rule2B']] as const).map(([title, body], index) => (
          <View key={title} style={{ flexDirection: 'row', alignItems: 'flex-start', gap: 10, borderTopWidth: 1, borderColor: colors.line, paddingTop: 12 }}>
            <View style={{ width: 28, height: 28, borderRadius: 14, backgroundColor: colors.accentSoft, alignItems: 'center', justifyContent: 'center' }}>
              <T fig style={{ color: colors.accentInk }}>{index + 1}</T>
            </View>
            <View style={{ flex: 1 }}>
              <T style={{ fontFamily: fonts.textBold }}>{t(title)}</T>
              <T style={{ color: colors.muted }}>{t(body)}</T>
            </View>
          </View>
        ))}
        <Banner tone="warn">{t('projNote')}</Banner>
      </Sheet>
    </>
  );
}

export function OrderRef({ value }: { value: string }) {
  const { colors } = usePrefs();
  return (
    <View style={{ borderRadius: 17, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.line, paddingHorizontal: 10, minHeight: 34, justifyContent: 'center', maxWidth: 64 }}>
      <T fig numberOfLines={1} style={{ fontSize: 11, fontFamily: fonts.figBold, color: colors.accentInk }}>{value}</T>
    </View>
  );
}
