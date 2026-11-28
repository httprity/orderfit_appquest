import { useIsFocused, useRouter } from 'expo-router';
import { Image } from 'expo-image';
import { useId, useState, type ReactNode, type Ref } from 'react';
import { ActivityIndicator, Modal, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, useWindowDimensions, View, type TextInputInstance, type TextInputProps, type ViewStyle } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Icon, type IconName } from '@/components/Icon';
import { OrderFitLogo } from '@/components/OrderFitLogo';
import { fonts, layout, radius, shadow } from '@/constants/theme';
import { NetworkError } from '@/lib/api/client';
import { useReducedMotion } from '@/lib/use-reduced-motion';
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
  return <Text style={{ color: colors.accent, fontFamily: fonts.textBold, fontSize: 11, letterSpacing: 1, textTransform: 'uppercase' }}>{children}</Text>;
}

export function Heading({ title, subtitle, centered = false }: { title: string; subtitle?: string; centered?: boolean }) {
  const { colors } = usePrefs();
  const textAlign = centered ? 'center' : 'left';
  return (
    <View style={{ gap: 4 }}>
      <Text accessibilityRole="header" style={{ color: colors.ink, fontFamily: fonts.textBold, fontSize: 22, lineHeight: 29, textAlign }}>{title}</Text>
      {subtitle ? <Text style={{ color: colors.muted, fontFamily: fonts.text, fontSize: 14, lineHeight: 20, textAlign }}>{subtitle}</Text> : null}
    </View>
  );
}

export function IconTile({ name, size = 38 }: { name: IconName | 'language'; size?: number }) {
  const { colors } = usePrefs();
  return (
    <View style={{ width: size, height: size, borderRadius: Math.round(size / 3), alignItems: 'center', justifyContent: 'center', backgroundColor: colors.accentSoft }}>
      {name === 'language'
        ? <Text style={{ color: colors.accentInk, fontFamily: fonts.textBold, fontSize: 20 }}>অ</Text>
        : <Icon name={name} color={colors.accentInk} size={20} />}
    </View>
  );
}

export function InlineAction({ label, icon, onPress }: { label: string; icon: IconName; onPress: () => void }) {
  const { colors } = usePrefs();
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={({ pressed }) => ({
      minHeight: 48, flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 4,
      borderRadius: 10, backgroundColor: pressed ? colors.accentSoft : 'transparent',
    })}>
      <Icon name={icon} color={colors.accentInk} size={17} />
      <T style={{ flex: 1, color: colors.accentInk, fontFamily: fonts.textBold }}>{label}</T>
      <Icon name="chevron" color={colors.accentInk} size={16} />
    </Pressable>
  );
}

export function CheckboxCard({ checked, onPress, title, subtitle }: { checked: boolean; onPress: () => void; title: string; subtitle?: string }) {
  const { colors } = usePrefs();
  return (
    <Pressable accessibilityRole="checkbox" aria-checked={checked} accessibilityState={{ checked }} onPress={onPress} style={{
      minHeight: 48, borderWidth: 1, borderColor: colors.line, borderRadius: radius.field, backgroundColor: colors.surface,
      flexDirection: 'row', alignItems: 'center', padding: 12, gap: 10,
    }}>
      <View style={{ width: 22, height: 22, borderRadius: 6, borderWidth: 1.5, borderColor: colors.accent, alignItems: 'center', justifyContent: 'center', backgroundColor: checked ? colors.accent : 'transparent' }}>
        {checked ? <Icon name="check" color={colors.onAccent} size={15} /> : null}
      </View>
      <View style={{ flex: 1 }}>
        <T style={{ fontFamily: fonts.textBold }}>{title}</T>
        {subtitle ? <T style={{ color: colors.muted, fontSize: 12 }}>{subtitle}</T> : null}
      </View>
    </Pressable>
  );
}

/* ---------- topbar / screen ---------- */
export function Topbar({ title, back, right }: { title: string; back?: boolean | (() => void); right?: ReactNode }) {
  const { colors, t } = usePrefs();
  const router = useRouter();
  return (
    <View style={[s.topbar, { backgroundColor: colors.topbar, borderBottomColor: colors.line }]}>
      {!back && title === 'OrderFit' ? (
        <View style={{ flex: 1 }}><OrderFitLogo /></View>
      ) : (
        <>
          <View style={{ width: 44 }}>
            {back ? (
              <Pressable accessibilityRole="button" accessibilityLabel={t('back')} onPress={typeof back === 'function' ? back : () => (router.canGoBack() ? router.back() : router.replace('/'))} style={s.iconBtn}>
                <Icon name="back" color={colors.ink} />
              </Pressable>
            ) : (
              <Image accessible={false} accessibilityLabel="" source={require('../../assets/brand/orderfit-app-icon-orange.svg')} style={s.brand} />
            )}
          </View>
          <Text accessibilityRole="header" numberOfLines={2} style={{ flex: 1, paddingLeft: 6, color: colors.ink, fontFamily: fonts.textBold, fontSize: 20 }}>{title}</Text>
        </>
      )}
      {right ? <View style={{ maxWidth: '35%', alignItems: 'flex-end' }}>{right}</View> : null}
    </View>
  );
}

export function Screen({ title, back, right, children, bar, belowHeader, scroll = true, fab }: { title: string; back?: boolean | (() => void); right?: ReactNode; children: ReactNode; bar?: ReactNode; belowHeader?: ReactNode; scroll?: boolean; fab?: ReactNode }) {
  const { colors } = usePrefs();
  const insets = useSafeAreaInsets();
  const active = useIsFocused();
  return (
    <View aria-hidden={!active} style={{ display: Platform.OS === 'web' && !active ? 'none' : 'flex', flex: 1, alignSelf: 'center', width: '100%', maxWidth: layout.readingWidth, backgroundColor: colors.paper, paddingTop: insets.top }}>
      <Topbar title={title} back={back} right={right} />
      {belowHeader}
      {scroll ? (
        <ScrollView tabIndex={Platform.OS === 'web' ? 0 : undefined} automaticallyAdjustKeyboardInsets contentContainerStyle={{ padding: layout.gutter, paddingBottom: 24 + (fab ? 60 : bar ? 0 : insets.bottom), gap: 14 }} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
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
  return <View style={{ paddingTop: 12, paddingHorizontal: 18, paddingBottom: 14 + insets.bottom, backgroundColor: colors.topbar, borderTopWidth: 1, borderTopColor: colors.line, gap: 10 }}>{children}</View>;
}

export function Fab({ onPress, label }: { onPress: () => void; label: string }) {
  const { colors } = usePrefs();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress} style={[s.fab, { backgroundColor: colors.accent }, shadow.fab]}>
      <Icon name="plus" color={colors.onAccent} size={22} stroke={2.4} />
      <Text style={{ color: colors.onAccent, fontFamily: fonts.textBold, fontSize: 15 }}>{label}</Text>
    </Pressable>
  );
}

/* ---------- cards / pills ---------- */
export function Card({ children, style, tone }: { children: ReactNode; style?: ViewStyle; tone?: 'soft' | 'warn' | 'bad' | 'good' | 'tip' }) {
  const { colors } = usePrefs();
  const bg = tone === 'soft' ? colors.accentSoft : tone === 'warn' ? colors.amberSoft : tone === 'bad' ? colors.redSoft : tone === 'good' ? colors.greenSoft : tone === 'tip' ? colors.tipBg : colors.surface;
  const bd = tone === 'bad' ? colors.redBorder : tone === 'tip' ? colors.tipBorder : tone ? 'transparent' : colors.line;
  return <View style={[{ backgroundColor: bg, borderColor: bd, borderWidth: 1, borderRadius: radius.card, padding: 14 }, style]}>{children}</View>;
}

export type Tone = 'good' | 'warn' | 'bad' | 'neutral';
export function Pill({ tone, children, symbol = true }: { tone: Tone; children: ReactNode; symbol?: boolean }) {
  const { colors } = usePrefs();
  const m = { good: [colors.greenSoft, colors.green], warn: [colors.amberSoft, colors.amber], bad: [colors.redSoft, colors.redInk], neutral: [colors.neutralBg, colors.neutralText] }[tone];
  return (
    <View style={{ alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 4, maxWidth: '100%', backgroundColor: m[0], borderRadius: radius.pill, paddingVertical: 4, paddingHorizontal: 7 }}>
      {symbol && tone !== 'neutral' ? <Icon name={tone === 'good' ? 'check' : tone === 'warn' ? 'clock' : 'alert'} size={12} color={m[1]} /> : null}
      <Text style={{ color: m[1], fontFamily: fonts.textBold, fontSize: 11, flexShrink: 1 }}>{children}</Text>
    </View>
  );
}

export function Row({ icon, title, sub, right, onPress }: { icon: IconName | 'language'; title: string; sub?: string; right?: ReactNode; onPress?: () => void }) {
  const { colors } = usePrefs();
  const stacked = useWindowDimensions().width < 480;
  const content = (
    <>
      <IconTile name={icon} />
      <View style={{ flex: 1, minWidth: 0 }}>
        <Text style={{ color: colors.ink, fontFamily: fonts.textBold, fontSize: 16 }}>{title}</Text>
        {sub ? <Text style={{ color: colors.muted, fontFamily: fonts.text, fontSize: 14 }}>{sub}</Text> : null}
        {right && stacked ? <View style={{ marginTop: 5, alignItems: 'flex-start' }}>{right}</View> : null}
      </View>
      {right && !stacked ? <View style={{ maxWidth: '38%', alignItems: 'flex-end' }}>{right}</View> : null}
      {onPress ? <Icon name="chevron" color={colors.muted} size={17} /> : null}
    </>
  );
  const rowStyle = [s.row, { borderBottomColor: colors.lineSoft }];
  if (!onPress) return <View style={rowStyle}>{content}</View>;
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={({ pressed }) => [rowStyle, pressed && { backgroundColor: colors.accentSoft }]}>
      {content}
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
  const foreground = off && primary ? colors.muted : primary ? colors.onAccent : tone === 'danger' ? colors.redInk : colors.accentInk;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: !!off, busy: !!busy }}
      accessibilityLabel={label}
      disabled={off}
      onPress={onPress}
      style={({ pressed }) => [
        s.btn,
        primary ? { backgroundColor: off ? colors.disabled : colors.accent } : { borderWidth: 1.5, borderColor: tone === 'danger' ? colors.redBorder : colors.inputBorder, backgroundColor: colors.surface },
        primary && !off ? shadow.button : null,
        pressed && { opacity: 0.84 },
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
export function Field({ label, suffix, ref, secureTextEntry, error, ...p }: TextInputProps & { label: string; suffix?: string; error?: string; ref?: Ref<TextInputInstance> }) {
  const { colors, t } = usePrefs();
  const errorId = useId();
  const [focus, setFocus] = useState(false);
  const [revealed, setRevealed] = useState(false);
  return (
    <View style={{ gap: 5 }}>
      <Text style={{ color: colors.ink, fontFamily: fonts.textSemi, fontSize: 14 }}>{label}</Text>
      <View style={[s.field, { backgroundColor: colors.surface, borderColor: focus ? colors.accent : error ? colors.redInk : colors.inputBorder }]}>
        <TextInput
          {...p}
          ref={ref}
          secureTextEntry={secureTextEntry && !revealed}
          accessibilityLabel={label}
          accessibilityHint={error ?? p.accessibilityHint}
          {...(Platform.OS === 'web' && error ? { 'aria-invalid': true, 'aria-describedby': errorId } : {})}
          placeholderTextColor={colors.muted}
          underlineColorAndroid="transparent"
          onFocus={(e) => { setFocus(true); p.onFocus?.(e); }}
          onBlur={(e) => { setFocus(false); p.onBlur?.(e); }}
          style={[
            s.fieldInput,
            { color: colors.ink, fontFamily: p.keyboardType === 'number-pad' || p.keyboardType === 'phone-pad' ? fonts.figBold : fonts.text },
            p.style,
          ]}
        />
        {suffix ? <Text style={{ color: colors.muted, fontFamily: fonts.textSemi, fontSize: 13, paddingRight: 14 }}>{suffix}</Text> : null}
        {secureTextEntry && (
          <Pressable accessibilityRole="button" accessibilityLabel={t(revealed ? 'hidePassword' : 'showPassword')}
            onPress={() => setRevealed(!revealed)} style={s.iconBtn}>
            <Icon name={revealed ? 'eyeOff' : 'eye'} color={colors.muted} size={20} />
          </Pressable>
        )}
        {focus && <View pointerEvents="none" style={[StyleSheet.absoluteFill, { borderRadius: radius.field - 1, borderWidth: 1, borderColor: colors.accent }]} />}
      </View>
      {error && <Text nativeID={errorId} style={{ fontFamily: fonts.textSemi, fontSize: 14, color: colors.redInk }}>{error}</Text>}
    </View>
  );
}

export function ProgressBar({ step, of }: { step: number; of: number }) {
  const { colors } = usePrefs();
  return (
    <View style={{ height: 3, backgroundColor: colors.trackBg }}>
      <View style={{ height: 3, width: `${(step / of) * 100}%`, backgroundColor: colors.accent }} />
    </View>
  );
}

export function OtpRow({ value, onChange, length = 6 }: { value: string; onChange: (v: string) => void; length?: number }) {
  const { colors } = usePrefs();
  return (
    <View>
      <View style={{ flexDirection: 'row', gap: 7, justifyContent: 'center' }} pointerEvents="none">
        {Array.from({ length }, (_, i) => (
          <View key={i} style={{ width: 39, height: 49, borderRadius: 11, borderWidth: 1.5, borderColor: i === value.length ? colors.accent : colors.inputBorder, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' }}>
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
export function Segmented<K extends string>({ value, onChange, items, variant = 'inset' }: { value: K; onChange: (k: K) => void; items: readonly { key: K; label: string; sub?: string }[]; variant?: 'inset' | 'tiles' | 'filters' }) {
  const { colors } = usePrefs();
  return (
    <View style={{ flexDirection: 'row', backgroundColor: variant === 'inset' ? colors.tabsBg : 'transparent', borderRadius: 12, padding: variant === 'inset' ? 4 : 0, gap: variant === 'inset' ? 4 : 8 }} accessibilityRole="tablist">
      {items.map((it) => {
        const on = it.key === value;
        return (
          <Pressable key={it.key} accessibilityRole="tab" aria-selected={on} accessibilityState={{ selected: on }} onPress={() => onChange(it.key)} style={{ flex: 1, minWidth: 48, minHeight: 48, borderRadius: 9, alignItems: 'center', justifyContent: 'center', backgroundColor: variant === 'inset' ? on ? colors.surface : 'transparent' : on ? variant === 'filters' ? colors.accent : colors.accentSoft : colors.paper, paddingHorizontal: 5, borderWidth: variant === 'inset' ? 0 : on ? 2 : 1, borderColor: on ? colors.accent : colors.line, ...(variant === 'inset' && on ? shadow.segment : {}) }}>
            <Text style={{ fontSize: 13, textAlign: 'center', color: on ? variant === 'filters' ? colors.onAccent : colors.accentInk : colors.muted, fontFamily: on ? fonts.textBold : fonts.textSemi }}>{it.label}</Text>
            {it.sub ? <Text style={{ fontSize: 10, textAlign: 'center', color: colors.muted, fontFamily: fonts.figSemi }}>{it.sub}</Text> : null}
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
      <View style={{ flexDirection: 'row', marginHorizontal: 2 }}>
        {stops.map((st, i) => (
          <Pressable key={st} accessibilityRole="button" accessibilityLabel={st} accessibilityState={{ selected: i === index }} onPress={() => onChange(i)} style={{ flex: 1, minWidth: 48, minHeight: 52, alignItems: 'center', justifyContent: 'flex-end' }}>
            <View pointerEvents="none" style={{ position: 'absolute', top: 19, left: i === 0 ? '50%' : 0, right: i === stops.length - 1 ? '50%' : 0, height: 5, flexDirection: 'row' }}>
              {i > 0 ? <View style={{ flex: 1, backgroundColor: i <= index ? colors.accent : colors.trackBg }} /> : null}
              {i < stops.length - 1 ? <View style={{ flex: 1, backgroundColor: i < index ? colors.accent : colors.trackBg }} /> : null}
            </View>
            <View pointerEvents="none" style={[{ position: 'absolute', top: i === index ? 10 : 17, width: i === index ? 23 : 9, height: i === index ? 23 : 9, borderRadius: 12, backgroundColor: i <= index ? colors.accent : colors.trackBg, borderColor: colors.surface, borderWidth: i === index ? 3 : 0 }, i === index && shadow.button]} />
            <Text style={{ color: i === index ? colors.accentInk : colors.muted, fontFamily: fonts.figBold, fontSize: 11, paddingBottom: 2 }}>{st}</Text>
          </Pressable>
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
          <Pressable key={it.key} accessibilityRole="button" accessibilityState={{ selected: on }} onPress={() => onChange(it.key)} style={{ width: '23%', minWidth: 48, minHeight: 48, borderRadius: radius.chip, alignItems: 'center', justifyContent: 'center', backgroundColor: on ? colors.accent : colors.surface, borderWidth: 1, borderColor: on ? colors.accent : colors.line }}>
            <Text style={{ color: on ? colors.onAccent : colors.ink, fontFamily: fonts.figBold, fontSize: 13 }}>{it.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

/* ---------- sms / sheet / summary ---------- */
export function SmsBubble({ label, body, incoming = false }: { label: string; body: string; incoming?: boolean }) {
  const { colors } = usePrefs();
  return (
    <View style={[{ backgroundColor: incoming ? colors.neutralBg : colors.smsOut, padding: 13, borderTopLeftRadius: 16, borderTopRightRadius: 16, borderBottomLeftRadius: incoming ? 4 : 16, borderBottomRightRadius: incoming ? 16 : 4 }, shadow.message]}>
      <Text style={{ color: colors.accentInk, fontFamily: fonts.textBold, fontSize: 11, marginBottom: 5 }}>{label}</Text>
      <Text style={{ color: colors.ink, fontFamily: fonts.text, fontSize: 14, lineHeight: 20 }}>{body}</Text>
    </View>
  );
}

export function Sheet({ open, onClose, title, children, closeLabel, icon }: { open: boolean; onClose: () => void; title: string; children: ReactNode; closeLabel: string; icon?: IconName }) {
  const { colors } = usePrefs();
  const insets = useSafeAreaInsets();
  const reduceMotion = useReducedMotion();
  return (
    <Modal visible={open} transparent animationType={reduceMotion ? 'none' : 'slide'} accessibilityLabel={title} onRequestClose={onClose}>
      <View style={{ flex: 1, backgroundColor: colors.scrim, justifyContent: 'flex-end' }}>
        <Pressable accessible={false} focusable={false} tabIndex={-1} style={StyleSheet.absoluteFill} onPress={onClose} />
        <ScrollView automaticallyAdjustKeyboardInsets keyboardShouldPersistTaps="handled" style={{ flexGrow: 0, width: '100%', maxWidth: layout.readingWidth, alignSelf: 'center', maxHeight: '90%', backgroundColor: colors.paper, borderTopLeftRadius: radius.sheet, borderTopRightRadius: radius.sheet }}
          contentContainerStyle={{ paddingTop: 10, paddingHorizontal: 20, paddingBottom: 22 + insets.bottom, gap: 12 }}>
          <View style={{ alignSelf: 'center', width: 42, height: 4, borderRadius: 2, backgroundColor: colors.line }} />
          <View style={{ flexDirection: 'row', gap: 12, alignItems: 'center', marginVertical: 4 }}>
            {icon ? <IconTile name={icon} size={42} /> : null}
            <Text accessibilityRole="header" style={{ flex: 1, color: colors.ink, fontFamily: fonts.textBold, fontSize: 20 }}>{title}</Text>
          </View>
          {children}
          <Button variant="outline" label={closeLabel} onPress={onClose} />
        </ScrollView>
      </View>
    </Modal>
  );
}

export function SummaryRow({ label, value, hi, last }: { label: string; value: string; hi?: boolean; last?: boolean }) {
  const { colors } = usePrefs();
  return (
    <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 12, paddingVertical: 10, paddingHorizontal: 14, backgroundColor: hi ? colors.accentSoft : 'transparent', borderBottomWidth: last ? 0 : 1, borderBottomColor: colors.lineSoft }}>
      <Text style={{ flex: 1, color: colors.muted, fontFamily: fonts.text, fontSize: 14 }}>{label}</Text>
      <Text style={{ maxWidth: '55%', textAlign: 'right', color: colors.ink, fontFamily: fonts.figBold, fontSize: 14 }}>{value}</Text>
    </View>
  );
}

/* ---------- states ---------- */
export function Loading() {
  const { colors, t } = usePrefs();
  return (
    <View accessibilityRole="progressbar" accessibilityLabel={t('loading')} style={s.center}>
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
      <View style={[s.tile, { backgroundColor: colors.accentSoft, width: 56, height: 56, borderRadius: 18 }]}>
        <Icon name={icon} color={colors.accent} size={26} />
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
  const { colors } = usePrefs();
  const icon = tone === 'good' ? 'check' : tone === 'soft' ? 'info' : 'alert';
  const foreground = tone === 'good' ? colors.green : tone === 'bad' ? colors.redInk : tone === 'warn' ? colors.amber : colors.accentInk;
  return (
    <Card tone={tone} style={{ borderRadius: 13, padding: 12, flexDirection: 'row', alignItems: 'flex-start', gap: 8 }}>
      <Icon name={icon} size={17} color={foreground} />
      <Text accessibilityRole={tone === 'bad' ? 'alert' : undefined}
        aria-live={tone === 'good' ? 'polite' : tone === 'bad' ? 'assertive' : undefined}
        style={{ flex: 1, color: colors.ink, fontFamily: fonts.text, fontSize: 13 }}>{children}</Text>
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
  brand: { width: 36, height: 36 },
  iconBtn: { width: 48, height: 48, alignItems: 'center', justifyContent: 'center' },
  fab: { position: 'absolute', right: 18, bottom: layout.fabBottom, height: 48, borderRadius: 24, paddingHorizontal: 18, flexDirection: 'row', alignItems: 'center', gap: 8 },
  row: { minHeight: 76, paddingVertical: 12, paddingHorizontal: 14, flexDirection: 'row', alignItems: 'center', gap: 10, borderBottomWidth: 1 },
  tile: { width: 38, height: 38, borderRadius: 12, alignItems: 'center', justifyContent: 'center' },
  btn: { minHeight: 50, borderRadius: radius.button, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, paddingHorizontal: 17 },
  field: { flexDirection: 'row', alignItems: 'center', borderRadius: radius.field, borderWidth: 1 },
  fieldInput: {
    flex: 1, minWidth: 0, minHeight: 48, paddingHorizontal: 14, paddingVertical: 9, fontSize: 16,
    ...Platform.select({ web: { outlineStyle: 'solid' as const, outlineWidth: 0 } }),
  },
  center: { alignItems: 'center', justifyContent: 'center', gap: 10, paddingVertical: 48, paddingHorizontal: 24 },
});
