import { LinearGradient } from 'expo-linear-gradient';
import { useState, type ReactNode } from 'react';
import { Pressable, StyleSheet, useWindowDimensions, View } from 'react-native';

import { Icon, type IconName } from '@/components/Icon';
import { Banner, QueryBoundary, T } from '@/components/ui';
import { fonts, radius } from '@/constants/theme';
import { useCashSettings } from '@/lib/api/cash-settings';
import { NetworkError } from '@/lib/api/client';
import { formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

export function ValuePanel({ label, value, context, badge, icon, footer }: {
  label: string; value: string; context?: string; badge?: ReactNode; icon: IconName; footer?: ReactNode;
}) {
  const { colors } = usePrefs();
  const horizontal = useWindowDimensions().width >= 700 && !!footer;
  return (
    <View style={{ flexDirection: horizontal ? 'row' : 'column', borderRadius: radius.cardLg, overflow: 'hidden', backgroundColor: colors.statement }}>
      <LinearGradient colors={[colors.statement, colors.heroFrom]} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }}
        style={{ flexGrow: 1, flexShrink: 1, minWidth: 0, padding: 20, gap: 8, overflow: 'hidden' }}>
        <View pointerEvents="none" style={styles.arc} />
        <View style={styles.split}>
          <View style={{ flex: 1, flexDirection: 'row', alignItems: 'center', gap: 8 }}>
            <Icon name={icon} color={colors.statementAccent} size={19} />
            <T style={{ color: colors.statementText, fontFamily: fonts.textSemi, flexShrink: 1 }}>{label}</T>
          </View>
          {badge}
        </View>
        <T fig selectable style={{ color: colors.statementText, fontSize: 34, fontFamily: fonts.figBold, fontVariant: ['tabular-nums'] }}>{value}</T>
        {context ? <T style={{ color: colors.statementMuted }}>{context}</T> : null}
      </LinearGradient>
      {footer && <View style={{ justifyContent: 'center', backgroundColor: colors.accentSoft, width: horizontal ? '40%' : '100%' }}>{footer}</View>}
    </View>
  );
}

export function CashBaseline() {
  const wide = useWindowDimensions().width >= 700;
  const { t, lang, colors } = usePrefs();
  const query = useCashSettings();
  return (
    <QueryBoundary q={query}>
      {({ opening_cash: cash, reserve_policy: reserve }) => (
        <>
          {query.error instanceof NetworkError ? <Banner tone="warn">{t('offlineSaved')}</Banner> : null}
          <ValuePanel label={t('openingCash')} icon="wallet"
            value={cash ? formatMoney(cash.amount_minor) : t('missing')}
            context={cash ? `${t('asOf')} Â· ${formatDay(cash.as_of_date, lang, true)} · BDT` : undefined}
            footer={<View style={[styles.split, { paddingHorizontal: 18, paddingVertical: 12, flexWrap: 'wrap', ...(wide && { flexDirection: 'column', alignItems: 'flex-start' }) }]}>
              <View style={{ flexGrow: 1 }}>
                <T style={{ color: colors.accentInk, fontFamily: fonts.textSemi }}>{t('minReserve')}</T>
                {reserve ? <T style={{ color: colors.muted, fontSize: 13 }}>{formatDay(reserve.effective_date, lang, true)}</T> : null}
              </View>
              <T fig style={{ color: colors.ink, fontSize: 20 }}>{reserve ? formatMoney(reserve.min_reserve_minor) : t('missing')}</T>
            </View>}
          />
        </>
      )}
    </QueryBoundary>
  );
}

export function FactGrid({ items }: { items: { label: string; value: string; note?: string }[] }) {
  const { colors } = usePrefs();
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 1, borderRadius: radius.card, borderColor: colors.line, borderWidth: 1, backgroundColor: colors.lineSoft, overflow: 'hidden' }}>
      {items.map(({ label, value, note }) => (
        <View key={label} style={{ flexBasis: '44%', flexGrow: 1, minWidth: 0, backgroundColor: colors.surface, paddingHorizontal: 14, paddingVertical: 11, gap: 3 }}>
          <T style={{ fontSize: 13, color: colors.muted }}>{label}</T>
          <T fig style={{ fontSize: 16 }}>{value}</T>
          {note ? <T style={{ fontSize: 13, color: colors.muted }}>{note}</T> : null}
        </View>
      ))}
    </View>
  );
}

export function LedgerRow({ title, subtitle, amount, status, onPress, initial }: {
  title: string; subtitle?: string; amount: string; initial?: string; status?: ReactNode; onPress?: () => void;
}) {
  const { colors } = usePrefs();
  const content = (
    <>
      {initial?.trim() ? <View accessible={false} aria-hidden style={{ width: 36, height: 36, borderRadius: 18, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.accentSoft }}>
        <T style={{ color: colors.accentInk, fontFamily: fonts.textBold }}>{Array.from(initial.trim())[0].toLocaleUpperCase()}</T>
      </View> : null}
      <View style={styles.ledgerMain}>
        <T style={{ fontSize: 16, fontFamily: fonts.textBold }}>{title}</T>
        {subtitle ? <T style={{ color: colors.muted, fontSize: 13 }}>{subtitle}</T> : null}
      </View>
      <View style={{ maxWidth: '100%', alignItems: 'flex-end', gap: 4 }}>
        <T fig style={{ fontSize: 17, color: colors.ink }}>{amount}</T>
        {status}
      </View>
    </>
  );
  const style = [styles.ledger, { borderBottomColor: colors.lineSoft }];
  return onPress
    ? <Pressable accessibilityRole="button" onPress={onPress} style={({ pressed }) => [style, pressed && { backgroundColor: colors.accentSoft }]}>{content}</Pressable>
    : <View style={style}>{content}</View>;
}

export function CompactAction({ label, icon, onPress, primary = false, filled = false, stretch = false }: {
  label: string; icon?: IconName; onPress: () => void; primary?: boolean; filled?: boolean; stretch?: boolean;
}) {
  const { colors } = usePrefs();
  const ink = primary ? colors.onAccent : colors.accentInk;
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress} style={({ pressed }) => ({
      flexGrow: stretch ? 1 : 0, minHeight: 48, minWidth: 48, maxWidth: '100%', paddingHorizontal: 10, paddingVertical: 6, gap: 6, flexDirection: 'row',
      alignItems: 'center', justifyContent: 'center', borderRadius: radius.field,
      backgroundColor: primary ? colors.accent : filled || pressed ? colors.accentSoft : 'transparent', opacity: pressed ? 0.8 : 1,
    })}>
      {icon ? <Icon name={icon} size={16} color={ink} /> : null}
      <T style={{ flexShrink: 1, fontFamily: fonts.textSemi, textAlign: 'center', color: ink }}>{label}</T>
    </Pressable>
  );
}

export function ObligationDetails({ children, primary }: { children: ReactNode; primary?: ReactNode }) {
  const { colors, t } = usePrefs();
  const [expanded, setExpanded] = useState(false);
  return (
    <View style={{ borderTopWidth: 1, borderColor: colors.lineSoft }}>
      <View style={[styles.split, { flexWrap: 'wrap', gap: 4 }]}>
        <Pressable accessibilityRole="button" accessibilityState={{ expanded }} aria-expanded={expanded}
          onPress={() => setExpanded(!expanded)} style={({ pressed }) => [styles.toggle, pressed && { backgroundColor: colors.neutralBg }]}>
          <T style={{ fontFamily: fonts.textSemi }}>{t('obligationDetails')}</T>
          <View style={{ transform: [{ rotate: expanded ? '-90deg' : '90deg' }] }}>
            <Icon name="chevron" color={colors.muted} size={15} />
          </View>
        </Pressable>
        {primary}
      </View>
      {expanded ? <View style={{ paddingVertical: 8, gap: 8 }}>{children}</View> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  arc: { position: 'absolute', right: -84, top: -135, width: 240, height: 240, borderRadius: 120, borderWidth: 30, borderColor: 'rgba(255,190,110,0.12)' },
  split: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  toggle: { minHeight: 48, minWidth: 48, paddingHorizontal: 6, flexDirection: 'row', alignItems: 'center', gap: 4, borderRadius: 8 },
  ledger: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 10, minHeight: 68, paddingVertical: 12, paddingHorizontal: 16, borderBottomWidth: 1 },
  ledgerMain: { flexGrow: 1, flexShrink: 1, flexBasis: 132, minWidth: 0, gap: 3 },
});
