import { useRouter } from 'expo-router';
import { useState, type ReactNode } from 'react';
import { ActivityIndicator, Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, View, type TextInputProps, type ViewStyle } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Icon, type IconName } from '@/components/Icon';
import { fonts, layout, radius, shadow } from '@/constants/theme';
import { NetworkError } from '@/lib/api/client';
import { asciiDigits } from '@/lib/format';
import { usePrefs, type StringKey } from '@/lib/i18n';

/* ---------- text ---------- */
export function T({ children, style, fig, numberOfLines, onPress, selectable }: { children: ReactNode; style?: object; fig?: boolean; numberOfLines?: number; onPress?: () => void; selectable?: boolean }) {
  const { colors } = usePrefs();
  return (
    <Text selectable={selectable} numberOfLines={numberOfLines} onPress={onPress} accessibilityRole={onPress ? 'link' : undefined} style={[{ color: colors.ink, fontFamily: fig ? fonts.figSemi : fonts.text, fontSize: 14 }, style]}>
      {children}
    </Text>
  );
}

export function Eyebrow({ children }: { children: ReactNode }) {
  const { colors } = usePrefs();
  return <Text style={{ color: colors.teal, fontFamily: fonts.textBold, fontSize: 11, letterSpacing: 1, textTransform: 'uppercase' }}>{children}</Text>;
}

/* ---------- topbar / screen ---------- */
export function Topbar({ title, back, right }: { title: string; back?: boolean; right?: ReactNode }) {
  const { colors, t } = usePrefs();
  const router = useRouter();
  return (
    <View style={[s.topbar, { backgroundColor: colors.topbar, borderBottomColor: colors.line }]}>
      <View style={{ width: 44 }}>
        {back ? (
          <Pressable accessibilityRole="button" accessibilityLabel={t('back')} onPress={() => (router.canGoBack() ? router.back() : router.replace('/'))} style={s.iconBtn}>
            <Icon name="back" color={colors.ink} />
          </Pressable>
        ) : (
          <View style={[s.brand, { backgroundColor: colors.brandFill }]}>
            <Icon name="signal" color="#fff" size={18} />
          </View>
        )}
      </View>
      <Text numberOfLines={2} style={{ flex: 1, textAlign: 'center', color: colors.ink, fontFamily: fonts.textBold, fontSize: 18 }}>{title}</Text>
      <View style={{ width: 64, alignItems: 'flex-end' }}>{right}</View>
    </View>
  );
}

export function Screen({ title, back, right, children, bar, scroll = true, fab }: { title: string; back?: boolean; right?: ReactNode; children: ReactNode; bar?: ReactNode; scroll?: boolean; fab?: ReactNode }) {
  const { colors } = usePrefs();
  const insets = useSafeAreaInsets();
  return (
    <View style={{ flex: 1, backgroundColor: colors.paper, paddingTop: insets.top }}>
      <Topbar title={title} back={back} right={right} />
      {scroll ? (
        <ScrollView contentContainerStyle={{ padding: layout.gutter, paddingBottom: bar ? 24 : layout.scrollBottom, gap: 14 }} keyboardShouldPersistTaps="handled">
          {children}
        </ScrollView>
      ) : (
        <View style={{ flex: 1 }}>{children}</View>
      )}
      {bar}
      {fab}
    </View>
  );
}

export function StickyBar({ children }: { children: ReactNode }) {
  const { colors } = usePrefs();
  const insets = useSafeAreaInsets();
  return <View style={{ paddingTop: 12, paddingHorizontal: 18, paddingBottom: 14 + insets.bottom, backgroundColor: colors.nav, borderTopWidth: 1, borderTopColor: colors.line, gap: 10 }}>{children}</View>;
}

export function Fab({ onPress, label }: { onPress: () => void; label: string }) {
  const { colors } = usePrefs();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress} style={[s.fab, { backgroundColor: colors.teal }, shadow.fab]}>
      <Icon name="plus" color={colors.onTeal} size={22} stroke={2.4} />
      <Text style={{ color: colors.onTeal, fontFamily: fonts.textBold, fontSize: 15 }}>{label}</Text>
    </Pressable>
  );
}

/* ---------- cards / pills ---------- */
export function Card({ children, style, tone }: { children: ReactNode; style?: ViewStyle; tone?: 'soft' | 'warn' | 'bad' | 'good' | 'tip' }) {
  const { colors } = usePrefs();
  const bg = tone === 'soft' ? colors.tealSoft : tone === 'warn' ? colors.amberSoft : tone === 'bad' ? colors.redSoft : tone === 'good' ? colors.greenSoft : tone === 'tip' ? colors.tipBg : colors.surface;
  const bd = tone === 'bad' ? colors.redBorder : tone === 'tip' ? colors.tipBorder : tone ? 'transparent' : colors.line;
  return <View style={[{ backgroundColor: bg, borderColor: bd, borderWidth: 1, borderRadius: radius.card, padding: 14 }, style]}>{children}</View>;
}

export type Tone = 'good' | 'warn' | 'bad' | 'neutral';
export function Pill({ tone, children }: { tone: Tone; children: ReactNode }) {
  const { colors } = usePrefs();
  const m = { good: [colors.greenSoft, colors.green], warn: [colors.amberSoft, colors.amber], bad: [colors.redSoft, colors.redInk], neutral: [colors.neutralBg, colors.neutralText] }[tone];
  return (
    <View style={{ backgroundColor: m[0], borderRadius: radius.pill, paddingVertical: 4, paddingHorizontal: 7 }}>
      <Text style={{ color: m[1], fontFamily: fonts.textBold, fontSize: 10 }}>{children}</Text>
    </View>
  );
}

export function Row({ icon, title, sub, right, onPress }: { icon: IconName | 'language'; title: string; sub?: string; right?: ReactNode; onPress?: () => void }) {
  const { colors } = usePrefs();
  return (
    <Pressable disabled={!onPress} onPress={onPress} accessibilityRole={onPress ? 'button' : undefined} style={[s.row, { borderTopColor: colors.lineSoft }]}>
      <View style={[s.tile, { backgroundColor: colors.tealSoft }]}>
        {icon === 'language'
          ? <Text style={{ color: colors.teal, fontFamily: fonts.textBold, fontSize: 20 }}>অ</Text>
          : <Icon name={icon} color={colors.teal} size={20} />}
      </View>
      <View style={{ flex: 1, minWidth: 0 }}>
        <Text numberOfLines={2} style={{ color: colors.ink, fontFamily: fonts.textBold, fontSize: 14 }}>{title}</Text>
        {sub ? <Text numberOfLines={2} style={{ color: colors.muted, fontFamily: fonts.textSemi, fontSize: 12 }}>{sub}</Text> : null}
      </View>
      {right}
      {onPress ? <Icon name="chevron" color={colors.muted} size={17} /> : null}
    </Pressable>
  );
}

export function List({ children }: { children: ReactNode }) {
  const { colors } = usePrefs();
  return <View style={[{ backgroundColor: colors.surface, borderRadius: radius.card, borderWidth: 1, borderColor: colors.line, overflow: 'hidden' }, shadow.card]}>{children}</View>;
}

/* ---------- buttons ---------- */
export function Button({ label, onPress, variant = 'primary', disabled, busy, tone, trailingIcon }: { label: string; onPress: () => void; variant?: 'primary' | 'outline'; disabled?: boolean; busy?: boolean; tone?: 'danger'; trailingIcon?: IconName }) {
  const { colors } = usePrefs();
  const off = disabled || busy;
  const primary = variant === 'primary';
  const foreground = primary ? colors.onTeal : tone === 'danger' ? colors.redInk : colors.tealDark;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: !!off, busy: !!busy }}
      disabled={off}
      onPress={onPress}
      style={[
        s.btn,
        primary ? { backgroundColor: off ? colors.disabled : colors.teal } : { borderWidth: 1.5, borderColor: tone === 'danger' ? colors.redBorder : colors.inputBorder, backgroundColor: 'transparent' },
        primary && !off ? shadow.button : null,
      ]}
    >
      {busy ? <ActivityIndicator color={foreground} /> : (
        <>
          <Text style={{ color: foreground, fontFamily: fonts.textBold, fontSize: 16, textAlign: 'center', flexShrink: 1 }}>{label}</Text>
          {trailingIcon ? <Icon name={trailingIcon} color={foreground} size={18} /> : null}
        </>
      )}
    </Pressable>
  );
}

/* ---------- form ---------- */
export function Field({ label, suffix, ...p }: TextInputProps & { label: string; suffix?: string }) {
  const { colors } = usePrefs();
  const [focus, setFocus] = useState(false);
  return (
    <View style={[s.field, { backgroundColor: colors.surface, borderColor: focus ? colors.teal : colors.line }]}>
      <Text style={{ color: colors.muted, fontFamily: fonts.textSemi, fontSize: 12 }}>{label}</Text>
      <View style={{ flexDirection: 'row', alignItems: 'center' }}>
        <TextInput
          {...p}
          accessibilityLabel={label}
          placeholderTextColor={colors.muted}
          onFocus={(e) => { setFocus(true); p.onFocus?.(e); }}
          onBlur={(e) => { setFocus(false); p.onBlur?.(e); }}
          style={{ flex: 1, minHeight: 48, padding: 0, color: colors.ink, fontFamily: fonts.figBold, fontSize: 17 }}
        />
        {suffix ? <Text style={{ color: colors.muted, fontFamily: fonts.textSemi, fontSize: 13 }}>{suffix}</Text> : null}
      </View>
    </View>
  );
}

export function ProgressBar({ step, of }: { step: number; of: number }) {
  const { colors } = usePrefs();
  return (
    <View style={{ height: 3, backgroundColor: colors.trackBg }}>
      <View style={{ height: 3, width: `${(step / of) * 100}%`, backgroundColor: colors.teal }} />
    </View>
  );
}

export function OtpRow({ value, onChange, length = 6 }: { value: string; onChange: (v: string) => void; length?: number }) {
  const { colors } = usePrefs();
  return (
    <View>
      <View style={{ flexDirection: 'row', gap: 7, justifyContent: 'center' }} pointerEvents="none">
        {Array.from({ length }, (_, i) => (
          <View key={i} style={{ width: 39, height: 49, borderRadius: 11, borderWidth: 1.5, borderColor: i === value.length ? colors.teal : colors.inputBorder, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' }}>
            <Text style={{ color: colors.ink, fontFamily: fonts.figBold, fontSize: 20 }}>{value[i] ?? ''}</Text>
          </View>
        ))}
      </View>
      <TextInput
        accessibilityLabel="OTP"
        value={value}
        onChangeText={(v) => onChange(asciiDigits(v).replace(/[^0-9]/g, '').slice(0, length))}
        keyboardType="number-pad"
        maxLength={length}
        autoComplete="one-time-code"
        style={StyleSheet.absoluteFill}
        caretHidden
        selectionColor="transparent"
        cursorColor="transparent"
      />
    </View>
  );
}

/* ---------- segmented / chips / slider ---------- */
export function Segmented<K extends string>({ value, onChange, items }: { value: K; onChange: (k: K) => void; items: readonly { key: K; label: string; sub?: string }[] }) {
  const { colors } = usePrefs();
  return (
    <View style={{ flexDirection: 'row', backgroundColor: colors.tabsBg, borderRadius: 12, padding: 4, gap: 4 }} accessibilityRole="tablist">
      {items.map((it) => {
        const on = it.key === value;
        return (
          <Pressable key={it.key} accessibilityRole="tab" accessibilityState={{ selected: on }} onPress={() => onChange(it.key)} style={{ flex: 1, minWidth: 48, minHeight: 48, borderRadius: 9, alignItems: 'center', justifyContent: 'center', backgroundColor: on ? colors.surface : 'transparent', paddingHorizontal: 4 }}>
            <Text style={{ fontSize: 13, textAlign: 'center', color: on ? colors.tealDark : colors.muted, fontFamily: on ? fonts.textBold : fonts.textSemi }}>{it.label}</Text>
            {it.sub ? <Text style={{ fontSize: 8, color: colors.muted, fontFamily: fonts.figSemi }}>{it.sub}</Text> : null}
          </Pressable>
        );
      })}
    </View>
  );
}

/** Slider over server-provided stops (no free-form value, no math). */
export function StopSlider({ stops, index, onChange }: { stops: readonly string[]; index: number; onChange: (i: number) => void }) {
  const { colors } = usePrefs();
  return (
    <View>
      <View style={{ flexDirection: 'row', alignItems: 'center', minHeight: 48, flexWrap: 'wrap' }}>
        {stops.map((st, i) => (
          <Pressable key={st} accessibilityRole="button" accessibilityLabel={st} accessibilityState={{ selected: i === index }} onPress={() => onChange(i)} style={{ flex: 1, minWidth: 48, height: 48, justifyContent: 'center' }}>
            <View style={{ height: 4, backgroundColor: i <= index ? colors.teal : colors.trackBg, borderRadius: 2 }} />
            {i === index ? <View style={{ position: 'absolute', right: -11, width: 22, height: 22, borderRadius: 11, backgroundColor: colors.teal, borderWidth: 3, borderColor: colors.surface, zIndex: 2, ...shadow.button }} /> : null}
          </Pressable>
        ))}
      </View>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
        {stops.map((st) => (
          <Text key={st} style={{ color: colors.muted, fontFamily: fonts.fig, fontSize: 10 }}>{st}</Text>
        ))}
      </View>
    </View>
  );
}

export function DayChips({ items, value, onChange }: { items: readonly { key: string; label: string }[]; value: string; onChange: (k: string) => void }) {
  const { colors } = usePrefs();
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 7 }}>
      {items.map((it) => {
        const on = it.key === value;
        return (
          <Pressable key={it.key} accessibilityRole="button" accessibilityState={{ selected: on }} onPress={() => onChange(it.key)} style={{ width: '23%', minWidth: 48, minHeight: 48, borderRadius: radius.chip, alignItems: 'center', justifyContent: 'center', backgroundColor: on ? colors.teal : colors.surface, borderWidth: 1, borderColor: on ? colors.teal : colors.line }}>
            <Text style={{ color: on ? colors.onTeal : colors.ink, fontFamily: fonts.figBold, fontSize: 13 }}>{it.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

/* ---------- sms / sheet / summary ---------- */
export function SmsBubble({ label, body }: { label: string; body: string }) {
  const { colors } = usePrefs();
  return (
    <View style={{ backgroundColor: colors.smsOut, padding: 15, borderTopLeftRadius: 16, borderTopRightRadius: 16, borderBottomLeftRadius: 16, borderBottomRightRadius: 4 }}>
      <Text style={{ color: colors.tealDark, fontFamily: fonts.textBold, fontSize: 12, letterSpacing: 1, marginBottom: 6 }}>{label}</Text>
      <Text style={{ color: colors.ink, fontFamily: fonts.text, fontSize: 13, lineHeight: 20 }}>{body}</Text>
    </View>
  );
}

export function Sheet({ open, onClose, title, children, closeLabel }: { open: boolean; onClose: () => void; title: string; children: ReactNode; closeLabel: string }) {
  const { colors } = usePrefs();
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={open} transparent animationType="slide" onRequestClose={onClose}>
      <View style={{ flex: 1, backgroundColor: colors.scrim, justifyContent: 'flex-end' }}>
        <Pressable accessible={false} style={StyleSheet.absoluteFill} onPress={onClose} />
        <ScrollView keyboardShouldPersistTaps="handled" style={{ flexGrow: 0, maxHeight: '90%', backgroundColor: colors.surface, borderTopLeftRadius: radius.sheet, borderTopRightRadius: radius.sheet }}
          contentContainerStyle={{ paddingTop: 10, paddingHorizontal: 20, paddingBottom: 22 + insets.bottom, gap: 12 }}>
          <View style={{ alignSelf: 'center', width: 42, height: 4, borderRadius: 2, backgroundColor: colors.line }} />
          <Text style={{ color: colors.ink, fontFamily: fonts.textBold, fontSize: 20 }}>{title}</Text>
          {children}
          <Button label={closeLabel} onPress={onClose} />
        </ScrollView>
      </View>
    </Modal>
  );
}

export function SummaryRow({ label, value, hi, last }: { label: string; value: string; hi?: boolean; last?: boolean }) {
  const { colors } = usePrefs();
  return (
    <View style={{ flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 10, paddingHorizontal: 14, backgroundColor: hi ? colors.tealSoft : 'transparent', borderBottomWidth: last ? 0 : 1, borderBottomColor: colors.lineSoft }}>
      <Text style={{ color: colors.muted, fontFamily: fonts.text, fontSize: 14 }}>{label}</Text>
      <Text style={{ color: colors.ink, fontFamily: fonts.figBold, fontSize: 14 }}>{value}</Text>
    </View>
  );
}

/* ---------- states ---------- */
export function Loading() {
  const { colors, t } = usePrefs();
  return (
    <View accessibilityRole="progressbar" style={s.center}>
      <View style={{ width: '100%', gap: 10 }} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
        <View style={{ width: '46%', height: 14, borderRadius: 7, backgroundColor: colors.trackBg }} />
        <View style={{ height: 72, borderRadius: 14, backgroundColor: colors.trackBg }} />
        <View style={{ width: '72%', height: 14, borderRadius: 7, backgroundColor: colors.trackBg }} />
      </View>
      <T style={{ color: colors.muted }}>{t('loading')}</T>
    </View>
  );
}

export function Empty({ title, sub, icon = 'list' }: { title: string; sub?: string; icon?: IconName }) {
  const { colors } = usePrefs();
  return (
    <View style={s.center}>
      <View style={[s.tile, { backgroundColor: colors.tealSoft, width: 56, height: 56, borderRadius: 18 }]}>
        <Icon name={icon} color={colors.teal} size={26} />
      </View>
      <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{title}</T>
      {sub ? <T style={{ color: colors.muted, textAlign: 'center' }}>{sub}</T> : null}
    </View>
  );
}

export function ErrorView({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { colors, t } = usePrefs();
  const net = error instanceof NetworkError;
  return (
    <View style={s.center} accessibilityRole="alert">
      <View style={[s.tile, { backgroundColor: colors.redSoft, width: 56, height: 56, borderRadius: 18 }]}>
        <Icon name="alert" color={colors.red} size={26} />
      </View>
      <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{t(net ? 'errorNetwork' : 'errorGeneric')}</T>
      {onRetry ? <View style={{ width: 160 }}><Button variant="outline" label={t('retry')} onPress={onRetry} /></View> : null}
    </View>
  );
}

export function Banner({ tone, children }: { tone: 'warn' | 'bad' | 'soft' | 'good'; children: ReactNode }) {
  return (
    <Card tone={tone} style={{ borderRadius: 13, padding: 12 }}>
      <T style={{ fontSize: 13 }}>{children}</T>
    </Card>
  );
}

/** Wraps a query: loading / error / (empty handled by caller) / content. */
export function QueryBoundary<D>({ q, children }: { q: { isLoading: boolean; error: unknown; data: D | undefined; refetch: () => unknown }; children: (d: D) => ReactNode }) {
  if (q.isLoading) return <Loading />;
  if (q.data === undefined || (q.error && !(q.error instanceof NetworkError))) return <ErrorView error={q.error} onRetry={() => void q.refetch()} />;
  return <>{children(q.data)}</>;
}

export const labelOf = (t: (k: StringKey) => string, k: StringKey) => t(k);

const s = StyleSheet.create({
  topbar: { minHeight: layout.topbar, flexDirection: 'row', alignItems: 'center', paddingHorizontal: 14, borderBottomWidth: 1 },
  brand: { width: 36, height: 36, borderRadius: 12, alignItems: 'center', justifyContent: 'center' },
  iconBtn: { width: 48, height: 48, alignItems: 'center', justifyContent: 'center' },
  fab: { position: 'absolute', right: 18, bottom: layout.fabBottom, height: 48, borderRadius: 24, paddingHorizontal: 18, flexDirection: 'row', alignItems: 'center', gap: 8 },
  row: { minHeight: 70, paddingVertical: 10, paddingHorizontal: 12, flexDirection: 'row', alignItems: 'center', gap: 10, borderTopWidth: 1 },
  tile: { width: 38, height: 38, borderRadius: 12, alignItems: 'center', justifyContent: 'center' },
  btn: { minHeight: 50, borderRadius: radius.button, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, paddingHorizontal: 17 },
  field: { minHeight: 64, borderRadius: radius.field, borderWidth: 1, paddingVertical: 9, paddingHorizontal: 13, justifyContent: 'center' },
  center: { alignItems: 'center', justifyContent: 'center', gap: 10, paddingVertical: 48, paddingHorizontal: 24 },
});
