/**
 * Presentation kit for the order decision flow (screens A–G).
 * Mirrors ux-prototype/orderfit-ux-prototype.html and ux-prototype/DESIGN-SPEC.md:
 * light and dark (following the app theme), warm neutrals, one primary action per screen, coloured surfaces only for
 * financial state. Brand colours map to the app's existing accent tokens.
 * No financial arithmetic lives here: components only render values they are given.
 */
import { useState, type ReactNode } from 'react';
import {
  ActivityIndicator, Modal, Pressable, ScrollView, StyleSheet, Text, useWindowDimensions, View,
  type NativeScrollEvent, type NativeSyntheticEvent, type StyleProp, type TextStyle, type ViewStyle,
} from 'react-native';
import { useRouter } from 'expo-router';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, { Circle, Path, Rect } from 'react-native-svg';

import { dark, fonts, light, layout } from '@/constants/theme';
import { localDigits } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
import { useTx } from '@/lib/decision-text';
import { useReducedMotion } from '@/lib/use-reduced-motion';

/* ---------- tokens (DESIGN-SPEC §2) ---------- */
const lightD = {
  bg: '#FAF8F5',
  surface: '#FFFFFF',
  surface2: '#F3F0EB',
  text: '#1F1D1A',
  text2: '#57524B',
  text3: '#6F6961',
  border: '#E8E3DB',
  borderStrong: '#D5CEC3',
  disabledBg: '#E9E4DC',
  disabledText: '#8A837A',
  track: '#E6E0D7',
  stateBody: '#3D3A35',
  skeleton: '#EFEBE5',
  // Brand: the app's existing orange tokens (white text on accent ≥ 4.5:1).
  brand: light.highlight,
  brandStrong: light.accent,
  brandPressed: '#9A3A09',
  brandInk: light.accentInk,
  brandTint: light.accentSoft,
  brandTintBorder: '#F6D3BA',
  brandTintPressed: '#FFE6D4',
  safe: { bg: '#EAF5EE', border: '#CDE5D5', ink: '#1D6A3D', dot: '#2F8F5B' },
  adjust: { bg: '#FFF3E5', border: '#F5DBBB', ink: '#8F4409', dot: '#E07B12' },
  risk: { bg: '#FDEDEC', border: '#F3CFCC', ink: '#A1292A', dot: '#D2433F' },
  onBrand: '#FFFFFF',
  knob: '#FFFFFF',
  scrim: 'rgba(31,29,26,0.4)',
  focusRing: 'rgba(242,106,27,0.18)',
  linkUnderline: 'rgba(145,53,6,0.35)',
  knobShadow: 'rgba(31,29,26,0.25)',
  chartGrid: '#F1EEE9',
  chartBaseline: '#8F887E',
};

export type DPalette = typeof lightD;

/** Dark twin built from the app's dark theme tokens, so both modes stay whole. */
const darkD: DPalette = {
  bg: dark.paper,
  surface: dark.surface,
  surface2: '#2B2926',
  text: dark.ink,
  text2: dark.muted,
  text3: '#A39A90',
  border: '#3A3632',
  borderStrong: '#5A534D',
  disabledBg: '#3A3632',
  disabledText: '#8F877E',
  track: dark.trackBg,
  stateBody: dark.neutralText,
  skeleton: '#2E2B28',
  brand: dark.highlight,
  brandStrong: dark.accent,
  brandPressed: '#E8823F',
  brandInk: dark.accentInk,
  brandTint: dark.accentSoft,
  brandTintBorder: '#6A4230',
  brandTintPressed: '#55362A',
  safe: { bg: dark.greenSoft, border: dark.greenBorder, ink: dark.green, dot: '#4FB884' },
  adjust: { bg: '#3D2714', border: '#6B4524', ink: '#F5B46E', dot: '#F08A2C' },
  risk: { bg: dark.redSoft, border: dark.redBorder, ink: dark.redInk, dot: '#EF6B60' },
  onBrand: dark.onAccent,
  knob: dark.ink,
  scrim: 'rgba(0,0,0,0.6)',
  focusRing: 'rgba(255,146,79,0.3)',
  linkUnderline: 'rgba(255,185,137,0.45)',
  knobShadow: 'rgba(0,0,0,0.5)',
  chartGrid: '#2F2C29',
  chartBaseline: '#9A9188',
};

/** The decision palette for the app's current light or dark mode. */
export function useD(): DPalette {
  return usePrefs().scheme === 'dark' ? darkD : lightD;
}


export type StateTone = 'safe' | 'adjust' | 'risk';

/** Font roles: Hind Siliguri for text (has the taka sign), Inter for figures (tabular). */
const F = {
  regular: fonts.text,
  medium: fonts.textMedium,
  semi: fonts.textSemi,
  bold: fonts.textBold,
  fig: fonts.figSemi,
  figBold: fonts.figBold,
  figX: fonts.figXBold,
} as const;

export function useNarrow() {
  return useWindowDimensions().width <= 340;
}
export function usePad() {
  return useNarrow() ? 16 : 20;
}

/* ---------- text ---------- */
type TextProps = { children: ReactNode; style?: StyleProp<TextStyle>; numberOfLines?: number; header?: boolean; live?: boolean };
/**
 * Text and number children in the reader's digits (Bangla digits in Bangla mode). A word joiner after a minus
 * sign keeps it on the same line as its amount. Elements pass through.
 */
export function useLocalDigits() {
  const { lang } = usePrefs();
  return (text: string) => localDigits(text.replace(/\u2212(?!\u2060)/g, '\u2212\u2060'), lang);
}
function localChildren(children: ReactNode, digits: (text: string) => string): ReactNode {
  const one = (node: ReactNode) => typeof node === 'string' || typeof node === 'number' ? digits(String(node)) : node;
  return Array.isArray(children) ? children.map(one) : one(children);
}
function make(base: (d: DPalette) => TextStyle) {
  return function Styled({ children, style, numberOfLines, header, live }: TextProps) {
    const D = useD();
    const digits = useLocalDigits();
    return <Text accessibilityRole={header ? 'header' : undefined} accessibilityLiveRegion={live ? 'polite' : undefined}
      numberOfLines={numberOfLines} style={[base(D), style]}>{localChildren(children, digits)}</Text>;
  };
}
export const Body = make((D) => ({ color: D.text, fontFamily: F.regular, fontSize: 16, lineHeight: 24 }));
export const Label = make((D) => ({ color: D.text2, fontFamily: F.regular, fontSize: 14, lineHeight: 20 }));
export const Meta = make((D) => ({ color: D.text3, fontFamily: F.regular, fontSize: 14, lineHeight: 20 }));
export const Subhead = make((D) => ({ color: D.text, fontFamily: F.semi, fontSize: 16, lineHeight: 22 }));
export const PageTitle = make((D) => ({ color: D.text, fontFamily: F.bold, fontSize: 24, lineHeight: 30, letterSpacing: -0.24 }));
export const SectionTitle = make((D) => ({ color: D.text, fontFamily: F.semi, fontSize: 20, lineHeight: 26 }));
export const Figure = make((D) => ({ color: D.text, fontFamily: F.figBold, fontVariant: ['tabular-nums'] }));

/* ---------- icons (prototype ICON set, 24 px grid) ---------- */
export type DIconName =
  | 'back' | 'chev' | 'check' | 'cross' | 'dots' | 'spark' | 'arrowUR' | 'sliders' | 'branch' | 'chart'
  | 'calendar' | 'book' | 'calc' | 'download' | 'help' | 'info' | 'lock' | 'minus' | 'plus' | 'send';

export function DIcon({ name, size = 20, color: tint, stroke }: { name: DIconName; size?: number; color?: string; stroke?: number }) {
  const D = useD();
  const color = tint ?? D.text;
  const line = { fill: 'none', stroke: color, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
  const w = (fallback: number) => stroke ?? fallback;
  const body = (() => {
    switch (name) {
      case 'back': return <Path d="M15 5l-7 7 7 7" {...line} strokeWidth={w(2.2)} />;
      case 'chev': return <Path d="M9 6l6 6-6 6" {...line} strokeWidth={w(2)} />;
      case 'check': return <Path d="M5 12.5l4.5 4.5L19 7.5" {...line} strokeWidth={w(3)} />;
      case 'cross': return <Path d="M7 7l10 10M17 7L7 17" {...line} strokeWidth={w(3)} />;
      case 'dots': return <><Circle cx={6} cy={12} r={2} fill={color} /><Circle cx={12} cy={12} r={2} fill={color} /><Circle cx={18} cy={12} r={2} fill={color} /></>;
      case 'spark': return <Path d="M12 2.5l2.1 6.4 6.4 2.1-6.4 2.1L12 19.5l-2.1-6.4L3.5 11l6.4-2.1z" fill={color} />;
      case 'arrowUR': return <Path d="M7 17L17 7M9 7h8v8" {...line} strokeWidth={w(2)} />;
      case 'sliders': return <>
        <Path d="M4 7h9M19 7h1M4 17h3M13 17h7" {...line} strokeWidth={w(1.8)} />
        <Circle cx={16} cy={7} r={2.5} {...line} strokeWidth={w(1.8)} /><Circle cx={10} cy={17} r={2.5} {...line} strokeWidth={w(1.8)} />
      </>;
      case 'branch': return <Path d="M7 21V3M7 13c0-3.3 2.7-6 6-6h5M15 4l3 3-3 3" {...line} strokeWidth={w(1.8)} />;
      case 'chart': return <Path d="M4 20h16M7.5 16v-4M12 16V8M16.5 16V5" {...line} strokeWidth={w(1.8)} />;
      case 'calendar': return <>
        <Rect x={4} y={5.5} width={16} height={14.5} rx={2.5} {...line} strokeWidth={w(1.8)} />
        <Path d="M4 10h16M8.5 3.5v4M15.5 3.5v4" {...line} strokeWidth={w(1.8)} />
      </>;
      case 'book': return <Path d="M12 6.5C10.3 5.2 7.8 4.6 4.5 4.8v13.4c3.3-.2 5.8.4 7.5 1.7 1.7-1.3 4.2-1.9 7.5-1.7V4.8c-3.3-.2-5.8.4-7.5 1.7zM12 6.5v13.4" {...line} strokeWidth={w(1.8)} />;
      case 'calc': return <>
        <Rect x={5} y={3} width={14} height={18} rx={2.5} {...line} strokeWidth={w(1.8)} />
        <Path d="M8.5 7.5h7M8.5 12h.01M12 12h.01M15.5 12h.01M8.5 16h.01M12 16h.01M15.5 16h.01" {...line} strokeWidth={w(2)} />
      </>;
      case 'download': return <Path d="M12 4v11M7.5 10.5L12 15l4.5-4.5M5 19.5h14" {...line} strokeWidth={w(1.8)} />;
      case 'help': return <>
        <Path d="M5 18.5V7a2.5 2.5 0 012.5-2.5h9A2.5 2.5 0 0119 7v6.5a2.5 2.5 0 01-2.5 2.5H9l-4 2.5z" {...line} strokeWidth={w(1.8)} />
        <Path d="M9 9.5h6M9 12.5h4" {...line} strokeWidth={w(1.8)} />
      </>;
      case 'info': return <><Circle cx={12} cy={12} r={9} {...line} strokeWidth={w(1.8)} /><Path d="M12 11v5.5M12 7.6v.1" {...line} strokeWidth={w(2)} /></>;
      case 'lock': return <>
        <Rect x={5} y={10.5} width={14} height={10} rx={2.5} {...line} strokeWidth={w(1.8)} />
        <Path d="M8.5 10.5V8a3.5 3.5 0 017 0v2.5" {...line} strokeWidth={w(1.8)} />
      </>;
      case 'minus': return <Path d="M6 12h12" {...line} strokeWidth={w(2.2)} />;
      case 'plus': return <Path d="M6 12h12M12 6v12" {...line} strokeWidth={w(2.2)} />;
      case 'send': return <Path d="M5 12h13M13 6l6 6-6 6" {...line} strokeWidth={w(2.2)} />;
    }
  })();
  return <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants" style={{ width: size, height: size }}>
    <Svg width={size} height={size} viewBox="0 0 24 24">{body}</Svg>
  </View>;
}

/* ---------- screen scaffold (§5) ---------- */
export function DScreen({ title, subtitle, back = true, footer, children, scroll = true, onScroll, hideScrollbar }: {
  title?: string; subtitle?: string; back?: boolean | (() => void); footer?: ReactNode; children: ReactNode;
  scroll?: boolean; onScroll?: (y: number) => void; hideScrollbar?: boolean;
}) {
  const D = useD();
  const tx = useTx();
  const insets = useSafeAreaInsets();
  const pad = usePad();
  const router = useRouter();
  const [scrolled, setScrolled] = useState(false);
  const goBack = typeof back === 'function' ? back : () => (router.canGoBack() ? router.back() : router.replace('/'));
  const handle = (event: NativeSyntheticEvent<NativeScrollEvent>) => {
    const y = event.nativeEvent.contentOffset.y;
    setScrolled(y > 2);
    onScroll?.(y);
  };
  return (
    <View style={{ flex: 1, alignSelf: 'center', width: '100%', maxWidth: layout.readingWidth, backgroundColor: D.bg, paddingTop: insets.top }}>
      {title != null ? (
        <View style={{ minHeight: 56, flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: pad - 12, backgroundColor: D.bg,
          borderBottomWidth: 1, borderBottomColor: scrolled ? D.border : 'transparent' }}>
          {back ? (
            <Pressable accessibilityRole="button" accessibilityLabel={tx('Back')} onPress={goBack}
              style={({ pressed }) => ({ width: 44, height: 44, borderRadius: 12, alignItems: 'center', justifyContent: 'center', backgroundColor: pressed ? D.surface2 : 'transparent' })}>
              <DIcon name="back" size={24} color={D.text} />
            </Pressable>
          ) : <View style={{ width: 12 }} />}
          <View style={{ flex: 1, minWidth: 0 }}>
            <Text accessibilityRole="header" numberOfLines={1} style={{ color: D.text, fontFamily: F.semi, fontSize: 17, lineHeight: 22 }}>{title}</Text>
            {subtitle ? <Text numberOfLines={1} style={{ color: D.text2, fontFamily: F.regular, fontSize: 14, lineHeight: 18 }}>{subtitle}</Text> : null}
          </View>
        </View>
      ) : null}
      {scroll ? (
        <ScrollView onScroll={handle} scrollEventThrottle={32} automaticallyAdjustKeyboardInsets keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={!hideScrollbar} style={{ flex: 1 }}
          contentContainerStyle={{ paddingTop: 8, paddingHorizontal: pad, paddingBottom: 32 + (footer ? 0 : insets.bottom) }}>
          {children}
        </ScrollView>
      ) : <View style={{ flex: 1 }}>{children}</View>}
      {footer ? (
        <View style={{ paddingTop: 12, paddingHorizontal: pad, paddingBottom: 12 + insets.bottom, gap: 8, backgroundColor: D.bg, borderTopWidth: 1, borderTopColor: D.border }}>
          {footer}
        </View>
      ) : null}
    </View>
  );
}

/** Vertical rhythm: 28 px between major sections (§4.1). */
export function Section({ children, gap = 12, top = 28, style }: { children: ReactNode; gap?: number; top?: number; style?: StyleProp<ViewStyle> }) {
  return <View style={[{ marginTop: top, gap }, style]}>{children}</View>;
}

/* ---------- buttons (§6.1) ---------- */
function press(pressed: boolean, reduce: boolean) {
  return pressed && !reduce ? { transform: [{ scale: 0.985 }] } : null;
}

export function PrimaryButton({ label, onPress, disabled, busy }: { label: string; onPress: () => void; disabled?: boolean; busy?: boolean }) {
  const D = useD();
  const reduce = useReducedMotion();
  const off = disabled || busy;
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ disabled: !!off, busy: !!busy }} disabled={off} onPress={onPress}
      style={({ pressed }) => [s.btn, { minHeight: 52, backgroundColor: off ? D.disabledBg : pressed ? D.brandPressed : D.brandStrong }, press(pressed, reduce)]}>
      {busy ? <ActivityIndicator color={D.disabledText} /> : <Text style={[s.btnText, { color: off ? D.disabledText : D.onBrand }]}>{label}</Text>}
    </Pressable>
  );
}

export function SecondaryButton({ label, onPress, disabled }: { label: string; onPress: () => void; disabled?: boolean }) {
  const D = useD();
  const reduce = useReducedMotion();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ disabled: !!disabled }} disabled={disabled} onPress={onPress}
      style={({ pressed }) => [s.btn, { minHeight: 48, borderWidth: 1, borderColor: D.borderStrong, backgroundColor: pressed ? D.surface2 : D.surface, opacity: disabled ? 0.6 : 1 }, press(pressed, reduce)]}>
      <Text style={[s.btnText, { color: D.text }]}>{label}</Text>
    </Pressable>
  );
}

export function GhostButton({ label, onPress }: { label: string; onPress: () => void }) {
  const D = useD();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress}
      style={({ pressed }) => [s.btn, { minHeight: 48, backgroundColor: pressed ? D.surface2 : 'transparent' }]}>
      <Text style={[s.btnText, { color: D.text }]}>{label}</Text>
    </Pressable>
  );
}

export function TextLink({ label, onPress, accessibilityLabel }: { label: string; onPress: () => void; accessibilityLabel?: string }) {
  const D = useD();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={accessibilityLabel ?? label} onPress={onPress} hitSlop={4}
      style={({ pressed }) => ({ minHeight: 44, justifyContent: 'center', paddingHorizontal: 2, opacity: pressed ? 0.7 : 1 })}>
      <Text style={{ color: D.brandInk, fontFamily: F.semi, fontSize: 15, textDecorationLine: 'underline', textDecorationColor: D.linkUnderline }}>{label}</Text>
    </Pressable>
  );
}

export function ChipButton({ label, onPress, disabled }: { label: string; onPress: () => void; disabled?: boolean }) {
  const D = useD();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} disabled={disabled} onPress={onPress}
      style={({ pressed }) => ({ alignSelf: 'flex-start', minHeight: 44, paddingHorizontal: 16, borderRadius: 999, borderWidth: 1, borderColor: D.borderStrong,
        backgroundColor: pressed ? D.surface2 : D.surface, justifyContent: 'center', opacity: disabled ? 0.6 : 1 })}>
      <Text style={{ color: D.text, fontFamily: F.semi, fontSize: 15 }}>{label}</Text>
    </Pressable>
  );
}

/* ---------- assessment surface (§6.3) ---------- */
export function AssessmentSurface({ tone, heading, copy, label, figure }: { tone: StateTone; heading: string; copy?: string; label: string; figure: string }) {
  const D = useD();
  const c = D[tone];
  const { width } = useWindowDimensions();
  const size = Math.max(32, Math.min(40, width * 0.094));
  return (
    <View style={{ padding: 20, borderRadius: 20, borderWidth: 1, borderColor: c.border, backgroundColor: c.bg }}>
      <Text accessibilityRole="header" style={{ color: c.ink, fontFamily: F.bold, fontSize: 22, lineHeight: 28 }}>{heading}</Text>
      {copy ? <Text style={{ marginTop: 4, color: D.stateBody, fontFamily: F.regular, fontSize: 16, lineHeight: 24 }}>{copy}</Text> : null}
      <View style={{ marginTop: 18 }}>
        <Text style={{ color: D.stateBody, fontFamily: F.medium, fontSize: 14, lineHeight: 20 }}>{label}</Text>
        <Figure style={{ fontSize: size, lineHeight: size * 1.15, letterSpacing: -0.02 * size, color: D.text }}>{figure}</Figure>
      </View>
    </View>
  );
}

/* ---------- order identity (B) ---------- */
export function OrderIdentity({ customer, reference, value, delivery }: { customer: string; reference?: string | null; value: string; delivery?: string }) {
  const D = useD();
  const tx = useTx();
  return (
    <View style={{ paddingTop: 4 }}>
      <PageTitle header>{customer}</PageTitle>
      {reference ? <Text style={{ marginTop: 2, color: D.text2, fontFamily: F.regular, fontSize: 14, lineHeight: 20 }}>{reference}</Text> : null}
      <View style={{ marginTop: 4, flexDirection: 'row', flexWrap: 'wrap', alignItems: 'baseline', columnGap: 8, rowGap: 4 }}>
        <Figure style={{ fontSize: 20, lineHeight: 26 }}>{value}</Figure>
        {delivery ? <>
          <Text style={{ color: D.text2, fontFamily: F.regular, fontSize: 15 }}>·</Text>
          <Text style={{ color: D.text2, fontFamily: F.regular, fontSize: 15 }}>{tx('Delivery {date}', { date: delivery })}</Text>
        </> : null}
      </View>
    </View>
  );
}

/* ---------- bento (§6.4) ---------- */
export function Bento({ children }: { children: ReactNode }) {
  return <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 10 }}>{children}</View>;
}

export function Tile({ label, value, meta, valueColor }: { label: string; value: string; meta?: string; valueColor?: string }) {
  const D = useD();
  const narrow = useNarrow();
  return (
    <View style={{ flexBasis: '47%', flexGrow: 1, minWidth: 0, minHeight: 92, paddingVertical: 14, paddingHorizontal: narrow ? 12 : 16,
      borderRadius: 16, borderWidth: 1, borderColor: D.border, backgroundColor: D.surface }}>
      <Text style={{ color: D.text2, fontFamily: F.regular, fontSize: narrow ? 13 : 14, lineHeight: 20 }}>{label}</Text>
      <Figure style={{ marginTop: 4, fontSize: 18, lineHeight: 24, color: valueColor ?? D.text }}>{value}</Figure>
      {meta ? <Meta style={{ marginTop: 2 }}>{meta}</Meta> : null}
    </View>
  );
}

/* ---------- row links (§6.5) ---------- */
export type RowLinkItem = { label: string; sub?: string; onPress: () => void };
export function RowLinks({ items, top = 12 }: { items: readonly (RowLinkItem | null | false | undefined)[]; top?: number }) {
  const D = useD();
  const rows = items.filter((item): item is RowLinkItem => !!item);
  if (!rows.length) return null;
  return (
    <View style={{ marginTop: top, borderTopWidth: 1, borderTopColor: D.border }}>
      {rows.map((row) => (
        <Pressable key={row.label} accessibilityRole="button" accessibilityLabel={row.sub ? row.label + '. ' + row.sub : row.label} onPress={row.onPress}
          style={({ pressed }) => ({ minHeight: 56, paddingVertical: 8, flexDirection: 'row', alignItems: 'center', gap: 12,
            borderBottomWidth: 1, borderBottomColor: D.border, backgroundColor: pressed ? D.surface2 : 'transparent' })}>
          <View style={{ flex: 1, minWidth: 0 }}>
            <Text style={{ color: D.text, fontFamily: F.medium, fontSize: 16, lineHeight: 22 }}>{row.label}</Text>
            {row.sub ? <Meta>{row.sub}</Meta> : null}
          </View>
          <DIcon name="chev" size={20} color={D.text3} />
        </Pressable>
      ))}
    </View>
  );
}

/* ---------- next-step grid (§6.5a) ---------- */
export type NextCard = { title: string; body: string; icon: DIconName; onPress: () => void };
export function NextStepGrid({ lead, pair, link, help }: {
  lead?: NextCard & { tone?: 'ask' | 'tint' };
  pair: readonly (NextCard | null | undefined | false)[];
  link?: { label: string; icon: DIconName; onPress: () => void };
  help?: { title: string; body: string; onPress: () => void };
}) {
  const D = useD();
  const narrow = useNarrow();
  const reduce = useReducedMotion();
  const cards = pair.filter((card): card is NextCard => !!card);
  return (
    <View style={{ gap: 10 }}>
      {lead ? (
        <Pressable accessibilityRole="button" accessibilityLabel={lead.title + '. ' + lead.body} onPress={lead.onPress}
          style={({ pressed }) => [{ minHeight: 75, gap: 4, paddingVertical: 14, paddingLeft: narrow ? 14 : 16, paddingRight: lead.tone === 'ask' ? (narrow ? 40 : 44) : 16,
            borderRadius: 16, borderWidth: 1, borderColor: D.brandTintBorder, backgroundColor: pressed ? D.brandTintPressed : D.brandTint }, press(pressed, reduce)]}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
            <DIcon name={lead.icon} size={20} color={D.brandInk} />
            <Text style={{ flexShrink: 1, color: D.text, fontFamily: F.semi, fontSize: narrow ? 15 : 16, lineHeight: 22 }}>{lead.title}</Text>
          </View>
          <Label>{lead.body}</Label>
          {lead.tone === 'ask' ? <View style={{ position: 'absolute', top: 14, right: 14 }}><DIcon name="arrowUR" size={18} color={D.brandInk} /></View> : null}
        </Pressable>
      ) : null}
      {cards.length ? (
        <View style={{ flexDirection: 'row', gap: 10, alignItems: 'stretch' }}>
          {cards.map((card) => (
            <Pressable key={card.title} accessibilityRole="button" accessibilityLabel={card.title + '. ' + card.body} onPress={card.onPress}
              style={({ pressed }) => [{ flex: 1, minWidth: 0, minHeight: 139, gap: 4, padding: narrow ? 14 : undefined, paddingVertical: 14, paddingHorizontal: narrow ? 14 : 16,
                borderRadius: 16, borderWidth: 1, borderColor: D.border, backgroundColor: pressed ? D.surface2 : D.surface }, press(pressed, reduce)]}>
              <View style={{ marginBottom: 2 }}><DIcon name={card.icon} size={22} color={D.text2} /></View>
              <Text style={{ color: D.text, fontFamily: F.semi, fontSize: narrow ? 15 : 16, lineHeight: narrow ? 21 : 22 }}>{card.title}</Text>
              <Label>{card.body}</Label>
            </Pressable>
          ))}
        </View>
      ) : null}
      {link ? (
        <Pressable accessibilityRole="button" accessibilityLabel={link.label} onPress={link.onPress}
          style={({ pressed }) => ({ marginTop: 2, minHeight: 48, paddingHorizontal: 4, borderRadius: 12, flexDirection: 'row', alignItems: 'center', gap: 10,
            backgroundColor: pressed ? D.surface2 : 'transparent' })}>
          <DIcon name={link.icon} size={20} color={D.text3} />
          <Text style={{ flex: 1, color: D.text, fontFamily: F.semi, fontSize: 15 }}>{link.label}</Text>
          <DIcon name="chev" size={20} color={D.text3} />
        </Pressable>
      ) : null}
      {help ? (
        <Pressable accessibilityRole="button" accessibilityLabel={help.title + '. ' + help.body} onPress={help.onPress}
          style={({ pressed }) => ({ minHeight: 56, paddingHorizontal: 4, borderRadius: 12, flexDirection: 'row', alignItems: 'center', gap: 12,
            backgroundColor: pressed ? D.surface2 : 'transparent' })}>
          <DIcon name="help" size={20} color={D.text2} />
          <View style={{ flex: 1 }}>
            <Text style={{ color: D.text, fontFamily: F.semi, fontSize: 15, lineHeight: 21 }}>{help.title}</Text>
            <Label>{help.body}</Label>
          </View>
          <DIcon name="chev" size={20} color={D.text3} />
        </Pressable>
      ) : null}
    </View>
  );
}

/* ---------- Ask OrderFit badge (§6.6) ---------- */
export function AskBadge({ onPress }: { onPress: () => void }) {
  const D = useD();
  const tx = useTx();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={tx('Ask OrderFit about this order')} onPress={onPress} hitSlop={{ top: 6, bottom: 6, left: 2, right: 2 }}
      style={({ pressed }) => ({ height: 32, paddingHorizontal: 12, borderRadius: 999, borderWidth: 1, borderColor: D.brandTintBorder,
        backgroundColor: pressed ? D.brandTintPressed : D.brandTint, flexDirection: 'row', alignItems: 'center', gap: 6 })}>
      <DIcon name="spark" size={14} color={D.brandInk} />
      <Text style={{ color: D.brandInk, fontFamily: F.semi, fontSize: 14 }}>{tx('Ask OrderFit')}</Text>
    </Pressable>
  );
}

/* ---------- tags / chips / pills ---------- */
export function StatusTag({ tone, children, icon }: { tone: 'safe' | 'neutral'; children: ReactNode; icon?: boolean }) {
  const D = useD();
  const c = tone === 'safe' ? { bg: D.safe.bg, ink: D.safe.ink } : { bg: D.surface2, ink: D.text2 };
  return (
    <View style={{ height: 28, paddingHorizontal: 10, borderRadius: 999, backgroundColor: c.bg, flexDirection: 'row', alignItems: 'center', gap: 4 }}>
      {icon ? <DIcon name="check" size={14} color={c.ink} /> : null}
      <Text style={{ color: c.ink, fontFamily: F.semi, fontSize: 14 }}>{children}</Text>
    </View>
  );
}

export type ChipVerdict = StateTone | 'confirmed' | 'pending';
export function VerdictChip({ verdict, label }: { verdict: ChipVerdict; label?: string }) {
  const D = useD();
  const tx = useTx();
  const c = verdict === 'confirmed' || verdict === 'pending' ? { bg: D.surface2, ink: D.text2, dot: D.text3 } : { bg: D[verdict].bg, ink: D[verdict].ink, dot: D[verdict].dot };
  const text = label ?? tx(verdict === 'safe' ? 'Safe' : verdict === 'adjust' ? 'Accept with changes' : verdict === 'risk' ? 'Risky' : verdict === 'confirmed' ? 'Confirmed' : 'Not checked');
  return (
    <View style={{ alignSelf: 'flex-start', height: 26, paddingHorizontal: 10, borderRadius: 999, backgroundColor: c.bg, flexDirection: 'row', alignItems: 'center', gap: 6 }}>
      <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: c.dot }} />
      <Text numberOfLines={1} style={{ color: c.ink, fontFamily: F.semi, fontSize: 14 }}>{text}</Text>
    </View>
  );
}

export function PlanPill({ children }: { children: ReactNode }) {
  const D = useD();
  return (
    <View style={{ height: 30, paddingHorizontal: 12, borderRadius: 999, borderWidth: 1, borderColor: D.border, backgroundColor: D.surface2, justifyContent: 'center' }}>
      <Text style={{ color: D.text, fontFamily: F.figBold, fontSize: 14, fontVariant: ['tabular-nums'] }}>{children}</Text>
    </View>
  );
}

/* ---------- order row (entry list, §6.12) ---------- */
/** Light card that holds OrderRows so the list reads the same on light and dark screens. */
export function OrderList({ children }: { children: ReactNode }) {
  const D = useD();
  return <View style={{ paddingHorizontal: 16, borderRadius: 16, borderWidth: 1, borderColor: D.border, backgroundColor: D.surface, overflow: 'hidden' }}>{children}</View>;
}

export function OrderRow({ customer, line, verdict, chipLabel, onPress }: { customer: string; line: string; verdict?: ChipVerdict; chipLabel?: string; onPress: () => void }) {
  const D = useD();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={[customer, line, chipLabel].filter(Boolean).join('. ')} onPress={onPress}
      style={({ pressed }) => ({ minHeight: 76, paddingVertical: 12, flexDirection: 'row', alignItems: 'center', gap: 12,
        borderBottomWidth: 1, borderBottomColor: D.border, backgroundColor: pressed ? D.surface2 : 'transparent' })}>
      <View style={{ flex: 1, minWidth: 0 }}>
        <Text numberOfLines={1} style={{ color: D.text, fontFamily: F.semi, fontSize: 17, lineHeight: 22 }}>{customer}</Text>
        <Text numberOfLines={1} style={{ marginTop: 2, color: D.text2, fontFamily: F.regular, fontSize: 14, lineHeight: 20 }}>{line}</Text>
        {verdict ? <View style={{ marginTop: 8 }}><VerdictChip verdict={verdict} label={chipLabel} /></View> : null}
      </View>
      <DIcon name="chev" size={20} color={D.text3} />
    </Pressable>
  );
}

/* ---------- payment breakdown (§6.8) ---------- */
export function PaymentBreakdown({ upfront, remaining, upfrontMeta, remainingMeta, editDates }: {
  upfront: string; remaining: string; upfrontMeta: string; remainingMeta: string; editDates?: () => void;
}) {
  const D = useD();
  const tx = useTx();
  const narrow = useNarrow();
  const col = (label: string, value: string, meta: string) => (
    <View style={{ flex: 1, minWidth: 0, paddingVertical: 14, paddingHorizontal: narrow ? 12 : 16 }}>
      <Text style={{ color: D.text2, fontFamily: F.regular, fontSize: narrow ? 13 : 14, lineHeight: 20 }}>{label}</Text>
      <Figure style={{ fontSize: 20, lineHeight: 26 }}>{value}</Figure>
      <Meta>{meta}</Meta>
    </View>
  );
  return (
    <View style={{ gap: 4 }}>
      <View style={{ minHeight: 44, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
        <Subhead>{tx('Payments')}</Subhead>
        {editDates ? <TextLink label={tx('Edit payment dates')} onPress={editDates} /> : null}
      </View>
      <View style={{ flexDirection: 'row', borderRadius: 16, borderWidth: 1, borderColor: D.border, backgroundColor: D.surface }}>
        {col(tx('Upfront payment'), upfront, upfrontMeta)}
        <View style={{ width: 1, backgroundColor: D.border }} />
        {col(tx('Remaining payment'), remaining, remainingMeta)}
      </View>
    </View>
  );
}

/* ---------- plan result card (§6.9) ---------- */
export type ResultState =
  | { kind: 'checking' }
  | { kind: 'safe'; figure: string }
  | { kind: 'notSafe'; figure: string; tone: 'adjust' | 'risk' }
  | { kind: 'failure'; retry: () => void }
  | { kind: 'idle'; title: string; body?: string; action?: { label: string; onPress: () => void } };

export function PlanResultCard({ state, compact }: { state: ResultState; compact?: boolean }) {
  const D = useD();
  const tx = useTx();
  const surface = state.kind === 'safe' ? D.safe : state.kind === 'notSafe' ? D[state.tone] : { bg: D.surface, border: D.border, ink: D.text };
  return (
    <View accessibilityLiveRegion="polite" aria-busy={state.kind === 'checking'}
      style={{ minHeight: compact ? 0 : 120, paddingVertical: 18, paddingHorizontal: 20, borderRadius: 20, borderWidth: 1, borderColor: surface.border, backgroundColor: surface.bg }}>
      {state.kind === 'checking' ? <>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
          <ActivityIndicator size="small" color={D.brandStrong} />
          <Text style={{ color: D.text2, fontFamily: F.semi, fontSize: 17 }}>{tx('Checking your payment plan…')}</Text>
        </View>
        <View style={{ marginTop: 16, gap: 10 }}>
          <View style={{ width: '46%', height: 12, borderRadius: 6, backgroundColor: D.skeleton }} />
          <View style={{ width: '34%', height: 24, borderRadius: 6, backgroundColor: D.skeleton }} />
        </View>
      </> : state.kind === 'failure' ? <>
        <Text style={{ color: D.text, fontFamily: F.bold, fontSize: 20, lineHeight: 26 }}>{tx("We couldn't check this plan.")}</Text>
        <Text style={[s.resultText, { color: D.text2 }]}>{tx("This isn't a problem with your order. Please try again.")}</Text>
        <View style={{ marginTop: 10 }}><ChipButton label={tx('Try again')} onPress={state.retry} /></View>
      </> : state.kind === 'idle' ? <>
        <Text style={{ color: D.text, fontFamily: F.bold, fontSize: 20, lineHeight: 26 }}>{state.title}</Text>
        {state.body ? <Text style={[s.resultText, { color: D.text2 }]}>{state.body}</Text> : null}
        {state.action ? <View style={{ marginTop: 10 }}><ChipButton label={state.action.label} onPress={state.action.onPress} /></View> : null}
      </> : <>
        <Text style={{ color: surface.ink, fontFamily: F.bold, fontSize: 20, lineHeight: 26 }}>{tx(state.kind === 'safe' ? 'This plan works.' : 'This plan still needs changes.')}</Text>
        <Text style={{ marginTop: 10, color: D.stateBody, fontFamily: F.medium, fontSize: 14, lineHeight: 20 }}>{tx(state.kind === 'safe' ? 'Cash above your reserve' : 'Extra cash you still need')}</Text>
        <Figure style={{ marginTop: 2, fontSize: 28, lineHeight: 34, letterSpacing: -0.28 }}>{state.figure}</Figure>
      </>}
    </View>
  );
}

/* ---------- policy note (§6.10) / blocked note (§6.11) ---------- */
export function PolicyNote({ children }: { children: ReactNode }) {
  const D = useD();
  return (
    <View style={{ marginTop: 10, flexDirection: 'row', alignItems: 'flex-start', gap: 12, paddingVertical: 14, paddingHorizontal: 16, borderRadius: 16, backgroundColor: D.surface2 }}>
      <DIcon name="info" size={20} color={D.text2} />
      <Text style={{ flex: 1, color: D.text, fontFamily: F.regular, fontSize: 15, lineHeight: 22 }}>{children}</Text>
    </View>
  );
}

export function BlockedNote({ reasons, lock }: { reasons: readonly string[]; lock?: boolean }) {
  const D = useD();
  const tx = useTx();
  return (
    <View accessibilityRole="alert" style={{ flexDirection: 'row', gap: 10, paddingVertical: 12, paddingHorizontal: 14, borderRadius: 14, backgroundColor: D.surface2 }}>
      <DIcon name={lock ? 'lock' : 'info'} size={20} color={D.text2} />
      <Text style={{ flex: 1, color: D.text, fontFamily: F.regular, fontSize: 15, lineHeight: 22 }}>
        <Text style={{ fontFamily: F.bold }}>{tx("You can't confirm this plan yet.")}</Text>{reasons.length ? ' ' + reasons.join(' ') : ''}
      </Text>
    </View>
  );
}

/* ---------- review rows (§6.11) ---------- */
export function KeyValueRow({ label, sub, value, last }: { label: string; sub?: string; value: string; last?: boolean }) {
  const D = useD();
  return (
    <View style={{ paddingVertical: 14, flexDirection: 'row', alignItems: 'flex-start', gap: 12, borderTopWidth: 1, borderTopColor: D.border, borderBottomWidth: last ? 1 : 0, borderBottomColor: D.border }}>
      <View style={{ flex: 1, minWidth: 0 }}>
        <Text style={{ color: D.text2, fontFamily: F.regular, fontSize: 16, lineHeight: 22 }}>{label}</Text>
        {sub ? <Meta>{sub}</Meta> : null}
      </View>
      <Figure style={{ fontSize: 18, lineHeight: 24, textAlign: 'right' }}>{value}</Figure>
    </View>
  );
}

export function CheckRow({ name, text, state }: { name: string; text: string; state: 'ok' | 'no' | 'wait' }) {
  const D = useD();
  const c = state === 'ok' ? { bg: D.safe.bg, ink: D.safe.ink, icon: 'check' as const } : state === 'no' ? { bg: D.risk.bg, ink: D.risk.ink, icon: 'cross' as const } : { bg: D.surface2, ink: D.text2, icon: 'dots' as const };
  return (
    <View accessibilityLabel={name + ': ' + text} style={{ paddingVertical: 10, flexDirection: 'row', alignItems: 'flex-start', gap: 12 }}>
      <View style={{ width: 24, height: 24, borderRadius: 12, backgroundColor: c.bg, alignItems: 'center', justifyContent: 'center' }}>
        <DIcon name={c.icon} size={14} color={c.ink} />
      </View>
      <View style={{ flex: 1, minWidth: 0 }}>
        <Label>{name}</Label>
        <Text style={{ color: D.text, fontFamily: F.semi, fontSize: 16, lineHeight: 22 }}>{text}</Text>
      </View>
    </View>
  );
}

/* ---------- success mark ---------- */
export function SuccessMark() {
  const D = useD();
  return (
    <View style={{ width: 72, height: 72, borderRadius: 36, backgroundColor: D.safe.bg, alignItems: 'center', justifyContent: 'center' }}>
      <DIcon name="check" size={36} color={D.safe.ink} stroke={2.4} />
    </View>
  );
}

/* ---------- bottom sheet (§6.14) ---------- */
export function BottomSheet({ open, title, intro, onClose, children, actions }: {
  open: boolean; title: string; intro?: string; onClose: () => void; children?: ReactNode; actions?: ReactNode;
}) {
  const D = useD();
  const insets = useSafeAreaInsets();
  const pad = usePad();
  const reduce = useReducedMotion();
  return (
    <Modal visible={open} transparent animationType={reduce ? 'none' : 'slide'} onRequestClose={onClose}>
      <View style={{ flex: 1, justifyContent: 'flex-end', backgroundColor: D.scrim }}>
        <Pressable accessible={false} focusable={false} tabIndex={-1} style={StyleSheet.absoluteFill} onPress={onClose} />
        <View accessibilityViewIsModal aria-modal role="dialog" aria-label={title}
          style={{ width: '100%', maxWidth: layout.readingWidth, alignSelf: 'center', maxHeight: '90%', backgroundColor: D.surface, borderTopLeftRadius: 24, borderTopRightRadius: 24 }}>
          <ScrollView keyboardShouldPersistTaps="handled" automaticallyAdjustKeyboardInsets style={{ flexGrow: 0 }}
            contentContainerStyle={{ paddingTop: 8, paddingHorizontal: pad, paddingBottom: 16 + insets.bottom }}>
            <View style={{ alignSelf: 'center', width: 36, height: 4, borderRadius: 2, backgroundColor: D.borderStrong, marginBottom: 16 }} />
            <Text accessibilityRole="header" style={{ color: D.text, fontFamily: F.semi, fontSize: 20, lineHeight: 26 }}>{title}</Text>
            {intro ? <Text style={{ marginTop: 6, color: D.text2, fontFamily: F.regular, fontSize: 15, lineHeight: 22 }}>{intro}</Text> : null}
            {children}
            {actions ? <View style={{ marginTop: 24, gap: 8 }}>{actions}</View> : null}
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

const s = StyleSheet.create({
  btn: { width: '100%', borderRadius: 14, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, paddingHorizontal: 16 },
  btnText: { fontFamily: F.semi, fontSize: 17, textAlign: 'center' },
  resultText: { marginTop: 4, fontFamily: F.regular, fontSize: 15, lineHeight: 22 },
});
