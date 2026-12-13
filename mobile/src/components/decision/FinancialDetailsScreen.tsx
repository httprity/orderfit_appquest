import { useId, useState } from 'react';
import { Pressable, Text, useWindowDimensions, View } from 'react-native';
import Svg, { Circle, ClipPath, Defs, Line, Path, Polyline, Rect, Text as SvgText } from 'react-native-svg';

import { consultDisclosure } from '@/components/ConsultButton';
import { fonts } from '@/constants/theme';
import type { SeriesPoint } from '@/lib/api/screen-types';
import { formatDay, formatMoney, localDigits } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
import { useTx } from '@/lib/decision-text';
import type { DecisionVerdict, PaymentDraft } from '@/lib/order-decision';
import { Notices, type Plan } from './DecisionControls';
import { BottomSheet, DIcon, DScreen, Label, Meta, NextStepGrid, PlanPill, PrimaryButton, Subhead, useD, useLocalDigits, type DPalette, type StateTone } from './kit';
import { useHorizontalScrub } from './use-horizontal-scrub';

export type ForecastPoint = Omit<SeriesPoint, 'baseline_trough_minor' | 'baseline_close_minor'> &
  Partial<Pick<SeriesPoint, 'baseline_trough_minor' | 'baseline_close_minor'>>;

type Props = {
  order: { customer: string; currency?: string };
  saved: Plan;
  plan?: Plan;
  draft?: PaymentDraft;
  points?: readonly ForecastPoint[];
  savedPoints?: readonly SeriesPoint[];
  without?: { lowest: string; cash: boolean };
  /**
   * Change in the lowest balance caused by the order, exactly as a server field reports it. No current contract
   * supplies it (see INTEGRATION-NOTES), so the strip stays hidden; the app must never subtract the two figures.
   */
  impact?: string;
  verdict: DecisionVerdict;
  error: boolean;
  checkedAt?: string | null;
  calculation: () => void;
  report?: () => void;
  consult?: () => void;
};

const negative = (value?: string | null) => !!value && value.startsWith('-');

function FdTitle({ children }: { children: string }) {
  const D = useD();
  return <Text accessibilityRole="header" style={{ marginTop: 24, marginBottom: 12, color: D.text, fontFamily: fonts.textSemi, fontSize: 19, lineHeight: 25 }}>{children}</Text>;
}

function Card({ children, style }: { children: React.ReactNode; style?: object }) {
  const D = useD();
  return <View style={[{ flex: 1, minWidth: 0, padding: 14, borderRadius: 16, borderWidth: 1, borderColor: D.border, backgroundColor: D.surface }, style]}>{children}</View>;
}

/** F — every figure belongs to one active scenario: the checked draft, otherwise the saved terms. */
export function FinancialDetailsScreen({ order, saved, plan, draft, points, savedPoints, without, impact, verdict, error, checkedAt, calculation, report, consult }: Props) {
  const D = useD();
  const tx = useTx();
  const { lang, t } = usePrefs();
  const { width } = useWindowDimensions();
  const narrow = width <= 340;
  const [explain, setExplain] = useState(false);
  const digits = useLocalDigits();
  const money = (value?: string | null) => digits(formatMoney(value, order.currency));
  const reserve = plan?.reserve ?? (plan ? points?.[0]?.reserve_minor : undefined);
  const tone: StateTone = plan?.cash ? 'safe' : verdict === 'risk' ? 'risk' : 'adjust';
  const pct = draft?.bps ?? saved.bps;
  const adjusted = !!draft;
  const heroSize = Math.max(30, Math.min(36, width * 0.09));
  const hero = plan ? D[tone] : { bg: D.surface, border: D.border, ink: D.text };
  const comparison = (title: string, amount?: string, safe?: boolean, withOrder?: boolean) => (
    <Card style={narrow ? { flex: 0 } : undefined}>
      <Text style={{ color: D.text, fontFamily: fonts.textSemi, fontSize: 15, lineHeight: 21 }}>{title}</Text>
      <Text style={{ color: D.text3, fontFamily: fonts.text, fontSize: 13, lineHeight: 18 }}>{tx('Lowest cash balance')}{withOrder && adjusted && pct != null ? ' · ' + tx('{pct} plan', { pct: pct / 100 + '%' }) : ''}</Text>
      <Text style={{ marginTop: 6, color: negative(amount) ? D.risk.ink : D.text, fontFamily: fonts.figBold, fontSize: Math.max(19, Math.min(24, width * 0.06)), fontVariant: ['tabular-nums'] }}>{money(amount)}</Text>
      <View style={{ marginTop: 6, flexDirection: 'row', alignItems: 'center', gap: 6 }}>
        {safe === undefined ? null : <View style={{ width: 18, height: 18, borderRadius: 9, alignItems: 'center', justifyContent: 'center', backgroundColor: safe ? D.safe.bg : D.risk.bg }}>
          <DIcon name={safe ? 'check' : 'cross'} size={11} color={safe ? D.safe.ink : D.risk.ink} />
        </View>}
        <Text style={{ color: safe === undefined ? D.text3 : safe ? D.safe.ink : D.risk.ink, fontFamily: fonts.textSemi, fontSize: 14 }}>
          {tx(safe === undefined ? 'Not checked' : safe ? 'Enough cash' : 'Not enough cash')}
        </Text>
      </View>
    </Card>
  );
  return (
    <DScreen title={tx('Financial details')} subtitle={order.customer} hideScrollbar>
      <View style={{ minHeight: 44, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
        <View style={{ flex: 1, minWidth: 0 }}>
          <Subhead>{tx(adjusted ? 'Your adjusted payment plan' : 'Your current payment plan')}</Subhead>
          {adjusted ? <Meta>{saved.bps === draft.bps ? tx('Not saved · new payment dates') : saved.bps == null ? tx('Not saved') : tx('Not saved · saved terms are {pct} upfront', { pct: saved.bps / 100 + '%' })}</Meta> : null}
        </View>
        {pct != null ? <PlanPill>{tx('{pct} upfront', { pct: pct / 100 + '%' })}</PlanPill> : null}
      </View>

      <View style={{ marginTop: 12, gap: 10 }}>
        <View style={{ padding: 16, borderRadius: 16, borderWidth: 1, borderColor: hero.border, backgroundColor: hero.bg }}>
          <Text style={{ color: D.stateBody, fontFamily: fonts.textSemi, fontSize: 15, lineHeight: 22 }}>
            {tx(plan ? (plan.cash ? 'Cash above your reserve' : 'Extra money you need') : error ? "We couldn't check this plan." : "This plan hasn't been checked yet.")}
          </Text>
          {plan ? <Text style={{ color: hero.ink, fontFamily: fonts.figBold, fontSize: heroSize, lineHeight: heroSize * 1.15, fontVariant: ['tabular-nums'] }}>{money(plan.cash ? plan.margin : plan.gap)}</Text> : null}
          <Text style={{ marginTop: 2, color: D.stateBody, fontFamily: fonts.text, fontSize: 14, lineHeight: 20 }}>
            {tx(!plan ? (error ? "This isn't a problem with your order. Go back and try again." : 'Go back to your payment plan to see its figures.')
              : plan.cash ? 'Your cash stays this much above the amount your business needs to keep.'
                : 'You need this amount to complete the order while protecting your minimum cash reserve.')}
          </Text>
        </View>
        <Notices items={plan?.notices} top={0} />
        <View style={{ flexDirection: 'row', gap: 10 }}>
          <Card>
            <Label>{tx('Lowest cash balance')}</Label>
            <Text style={{ marginTop: 'auto', paddingTop: 4, color: negative(plan?.lowest) ? D.risk.ink : D.text, fontFamily: fonts.figBold, fontSize: Math.max(19, Math.min(24, width * 0.06)), fontVariant: ['tabular-nums'] }}>{plan ? money(plan.lowest) : '—'}</Text>
          </Card>
          <Card>
            <Label>{tx('Minimum cash to keep')}</Label>
            <Text style={{ marginTop: 'auto', paddingTop: 4, color: D.text, fontFamily: fonts.figBold, fontSize: Math.max(19, Math.min(24, width * 0.06)), fontVariant: ['tabular-nums'] }}>{money(reserve)}</Text>
          </Card>
        </View>
        {plan?.firstShortfall ? (
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12, paddingHorizontal: 14, borderRadius: 16, borderWidth: 1, borderColor: D.border, backgroundColor: D.surface }}>
            <View style={{ width: 36, height: 36, borderRadius: 10, backgroundColor: D.risk.bg, alignItems: 'center', justifyContent: 'center' }}>
              <DIcon name="calendar" size={20} color={D.risk.ink} />
            </View>
            <View style={{ flex: 1 }}>
              <Label style={{ color: D.text }}>{tx('Cash falls below your reserve from')}</Label>
              <Text style={{ color: D.text, fontFamily: fonts.textSemi, fontSize: 16, lineHeight: 22 }}>{formatDay(plan.firstShortfall, lang, true)}</Text>
            </View>
          </View>
        ) : null}
      </View>

      <FdTitle>{tx('What happens if you take this order?')}</FdTitle>
      <View style={{ flexDirection: narrow ? 'column' : 'row', gap: 10 }}>
        {comparison(tx('Without this order'), without?.lowest, without?.cash)}
        {comparison(tx('With this order'), plan?.lowest, plan?.cash, true)}
      </View>
      {impact != null ? (
        <View style={{ marginTop: 10, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10, paddingVertical: 12, paddingHorizontal: 14, borderRadius: 16, backgroundColor: D.surface2 }}>
          <Label style={{ flex: 1 }}>{tx('Impact on your lowest cash balance')}</Label>
          <Text style={{ color: D.text, fontFamily: fonts.figBold, fontSize: 16, fontVariant: ['tabular-nums'] }}>{(impact.startsWith('-') || impact === '0' ? '' : '+') + money(impact)}</Text>
        </View>
      ) : null}

      <FdTitle>{tx('How your cash changes')}</FdTitle>
      {plan && points && points.length > 1 ? (
        <DecisionChart points={points} savedPoints={adjusted ? savedPoints : undefined} plan={plan} verdict={verdict} currency={order.currency}
          pct={pct} savedPct={saved.bps} savedTone={saved.cash ? 'safe' : verdict === 'risk' ? 'risk' : 'adjust'} />
      ) : <Card style={{ flex: 0 }}><Label>{tx('No cash forecast is available for this plan.')}</Label></Card>}

      <FdTitle>{tx('Understand your finances')}</FdTitle>
      <NextStepGrid
        lead={{ title: tx('What do these numbers mean?'), body: tx('Understand your cash and financial risk in simple words.'), icon: 'book', tone: 'tint', onPress: () => setExplain(true) }}
        pair={[
          { title: tx('Full calculation'), body: tx('How we worked it out'), icon: 'calc', onPress: calculation },
          // The report is a paid PDF of the stored (saved-terms) evaluation; an unsaved plan has no reportable evaluation.
          report ? { title: tx('Download report'), body: tx(adjusted ? 'Paid PDF · saved terms, not this plan' : 'Paid PDF · saved terms'), icon: 'download', onPress: report } : null,
        ]}
        help={consult ? { title: tx('Need some help?'), body: tx('Talk to a consultant'), onPress: consult } : undefined} />

      <View style={{ marginTop: 24, gap: 6 }}>
        {checkedAt ? <Meta style={{ lineHeight: 21 }}>{tx('Forecast as of {date}', { date: formatDay(checkedAt.slice(0, 10), lang, true) })} · {order.currency}</Meta> : null}
        <Meta style={{ lineHeight: 21 }}>{t('projNote')}</Meta>
        {consult ? <Meta style={{ lineHeight: 21 }}>{consultDisclosure}</Meta> : null}
      </View>

      {explain ? <ExplanationSheet customer={order.customer} pct={pct} adjusted={adjusted} plan={plan} reserve={reserve} money={money} onClose={() => setExplain(false)} /> : null}
    </DScreen>
  );
}

/** F-sheet: plain explanations generated from the active scenario's own figures. */
function ExplanationSheet({ customer, pct, adjusted, plan, reserve, money, onClose }: {
  customer: string; pct?: number | null; adjusted: boolean; plan?: Plan; reserve?: string; money: (value?: string | null) => string; onClose: () => void;
}) {
  const D = useD();
  const tx = useTx();
  const { t } = usePrefs();
  const [open, setOpen] = useState(0);
  const rows = plan ? [
    { name: tx('Lowest cash balance'), amount: plan.lowest, body: negative(plan.lowest)
      ? tx('At its lowest, your cash would go below zero. You would be {amount} short, before keeping anything aside.', { amount: money(plan.lowest.slice(1)) })
      : tx('This is the least cash your business would have at any point while doing this order.') },
    { name: tx('Minimum cash to keep'), amount: reserve, body: tx('The money your business wants to keep aside at all times, for bills and emergencies.') },
    plan.cash
      ? { name: tx('Cash above your reserve'), amount: plan.margin, body: tx('Your cash stays this much above the amount your business needs to keep, even at its lowest point.') }
      : { name: tx('Extra money you need'), amount: plan.gap, body: tx('This is the extra money you would need so your cash never drops below the amount you want to keep.') },
  ] : [];
  return (
    <BottomSheet open title={tx("Let's understand your numbers")} onClose={onClose}
      intro={[customer, pct != null ? tx(adjusted ? '{pct} upfront (not saved)' : '{pct} upfront', { pct: pct / 100 + '%' }) : null].filter(Boolean).join(' · ')}
      actions={<PrimaryButton label={tx('Got it')} onPress={onClose} />}>
      <View style={{ marginTop: 12 }}>
        {!plan ? <Label>{tx("This plan hasn't been checked yet.")}</Label> : rows.map((row, index) => (
          <View key={row.name} style={{ borderTopWidth: index ? 1 : 0, borderTopColor: D.border }}>
            <Pressable accessibilityRole="button" accessibilityState={{ expanded: open === index }} onPress={() => setOpen(open === index ? -1 : index)}
              style={{ minHeight: 56, flexDirection: 'row', alignItems: 'center', gap: 10 }}>
              <Text style={{ flex: 1, color: D.text, fontFamily: fonts.textSemi, fontSize: 16, lineHeight: 22 }}>{row.name}</Text>
              <Text style={{ color: negative(row.amount) ? D.risk.ink : D.text, fontFamily: fonts.figBold, fontSize: 16, fontVariant: ['tabular-nums'] }}>{money(row.amount)}</Text>
              <View style={{ transform: [{ rotate: open === index ? '90deg' : '0deg' }] }}><DIcon name="chev" size={20} color={D.text3} /></View>
            </Pressable>
            {open === index ? <Text style={{ paddingBottom: 14, color: D.text2, fontFamily: fonts.text, fontSize: 15, lineHeight: 22 }}>{row.body}</Text> : null}
          </View>
        ))}
      </View>
      <View style={{ marginTop: 12, gap: 8, padding: 12, borderRadius: 12, backgroundColor: D.surface2 }}>
        <Text style={{ color: D.text, fontFamily: fonts.textSemi, fontSize: 15 }}>{t('calcKicker')}</Text>
        {(['rule1', 'rule2'] as const).map((rule) => (
          <Text key={rule} style={{ color: D.text2, fontFamily: fonts.text, fontSize: 14, lineHeight: 20 }}>
            <Text style={{ color: D.text, fontFamily: fonts.textSemi }}>{t(`${rule}T`)}</Text> {t(`${rule}B`)}
          </Text>
        ))}
      </View>
    </BottomSheet>
  );
}

/** Chart label with a white halo so it stays readable over lines. */
function Halo({ x, y, weight, fill, anchor, children }: { x: number; y: number; weight: '600' | '700'; fill: string; anchor: 'end' | 'middle'; children: string }) {
  const D = useD();
  return <>
    <SvgText fontFamily={fonts.text} x={x} y={y} fontSize={12} fontWeight={weight} fill={D.surface} stroke={D.surface} strokeWidth={3} strokeLinejoin="round" textAnchor={anchor}>{children}</SvgText>
    <SvgText fontFamily={fonts.text} x={x} y={y} fontSize={12} fontWeight={weight} fill={fill} textAnchor={anchor}>{children}</SvgText>
  </>;
}

const lineColors = (D: DPalette) => ({ safe: D.safe.dot, adjust: D.adjust.dot, risk: D.risk.dot });

/** Axis tick label (pixels only; the engine's figures are shown elsewhere). Bangla uses Bangla digits and units. */
function lakh(value: number, lang: 'bn' | 'en') {
  const taka = value / 100;
  if (taka === 0) return localDigits('৳0', lang);
  const abs = Math.abs(taka);
  const text = abs >= 100000 ? (abs / 100000).toFixed(abs % 100000 ? 1 : 0).replace(/\.0$/, '') + (lang === 'bn' ? ' লাখ' : 'L')
    : (abs / 1000).toFixed(0) + (lang === 'bn' ? ' হাজার' : 'k');
  return localDigits((taka < 0 ? '\u2212\u2060' : '') + '৳' + text, lang);
}

function DecisionChart({ points, savedPoints, verdict, plan, currency, pct, savedPct, savedTone }: {
  points: readonly ForecastPoint[]; savedPoints?: readonly SeriesPoint[];
  verdict: DecisionVerdict; plan: Plan; currency?: string; pct?: number | null; savedPct?: number | null; savedTone: StateTone;
}) {
  const D = useD();
  const lineColor = lineColors(D);
  const tx = useTx();
  const { lang } = usePrefs();
  const [selected, setSelected] = useState<number>();
  const [width, setWidth] = useState(300);
  const height = 200;
  const m = { l: 50, r: 10, t: 16, b: 28 };
  const plotW = Math.max(1, width - m.l - m.r);
  const plotH = height - m.t - m.b;
  const seek = (offset: number) => {
    setSelected(Math.max(0, Math.min(points.length - 1, Math.round((offset - m.l) / plotW * (points.length - 1)))));
  };
  const scrub = useHorizontalScrub(seek);
  const savedByDate = new Map(savedPoints?.map((point) => [point.date, point.candidate_trough_minor]));
  const active = points.map((point) => point.candidate_trough_minor);
  const baseline = points.map((point) => point.baseline_trough_minor);
  const old = points.map((point) => savedByDate.get(point.date));
  const reserve = points.map((p) => p.reserve_minor);
  // Pixel scale only: the values drawn are the engine's own forecast points.
  const levels = [...active, ...baseline, ...old, ...reserve, '0'].flatMap((v) => v == null ? [] : [Number(v)]);
  const rawMin = Math.min(...levels);
  const rawMax = Math.max(...levels);
  const stepTaka = [50000, 100000, 200000, 250000, 500000, 1000000].find((step) => (rawMax - rawMin) / 100 / step <= 3) ?? 1000000;
  const step = stepTaka * 100;
  const min = Math.floor(rawMin / step) * step;
  const max = Math.ceil(rawMax / step) * step || step;
  const ticks: number[] = [];
  for (let v = min; v <= max + 1; v += step) ticks.push(v);
  const x = (index: number) => m.l + index * plotW / (points.length - 1);
  const y = (value: string | number) => m.t + (1 - (Number(value) - min) / (max - min || 1)) * plotH;
  const line = (values: (string | undefined)[]) => values.flatMap((v, i) => v == null ? [] : [x(i) + ',' + y(v)]).join(' ');
  const tone: StateTone = plan.cash ? 'safe' : verdict === 'risk' ? 'risk' : 'adjust';
  const color = lineColor[tone];
  // Below-reserve shading and the lowest marker follow the engine's own answers (first shortfall date, lowest
  // date or value); the app never decides either by comparing amounts itself.
  const shaded = !!plan.firstShortfall;
  const byDate = plan.lowestDate ? points.findIndex((point) => point.date === plan.lowestDate) : -1;
  const lowest = byDate >= 0 ? byDate : active.indexOf(plan.lowest);
  const index = selected == null ? undefined : Math.min(selected, points.length - 1);
  const point = index == null ? undefined : points[index];
  const digits = useLocalDigits();
  const money = (value?: string) => digits(formatMoney(value, currency));
  const move = (delta: number) => setSelected((at) => Math.max(0, Math.min(points.length - 1, (at ?? (delta > 0 ? -1 : points.length)) + delta)));
  const shadeId = 'forecast-reserve-clip-' + useId().replace(/[^a-zA-Z0-9]/g, '');
  const reserveTrace = points.map((_, i) => `${i ? 'L' : 'M'}${x(i)},${y(reserve[i])}`).join(' ');
  const activeTrace = points.map((_, i) => `${i ? 'L' : 'M'}${x(i)},${y(active[i])}`).join(' ');
  const hasBaseline = baseline.every((v) => v != null);
  const hasSaved = old.filter((v) => v != null).length > 1;
  const marked = lowest >= 0;
  const lowLabel = tx('Lowest {amount}', { amount: money(plan.lowest) });
  const lowX = marked ? Math.max(m.l + 58, Math.min(width - m.r - 58, x(lowest))) : 0;
  const lowY = marked ? y(active[lowest]) : 0;
  const middle = Math.floor((points.length - 1) / 2);
  const dot = (c: string, dashed?: boolean) => <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: dashed ? 'transparent' : c, borderWidth: dashed ? 1.5 : 0, borderColor: c }} />;
  const swatch = (c: string, style: 'solid' | 'dashed' | 'thin' | 'fill') => (
    <Svg width={24} height={10}>
      {style === 'fill' ? <Rect x={0} y={0} width={24} height={10} rx={2} fill={c} opacity={0.14} />
        : <Line x1={0} x2={24} y1={5} y2={5} stroke={c} strokeWidth={style === 'solid' ? 3 : style === 'thin' ? 2 : 1.25} strokeDasharray={style === 'dashed' ? '3 3' : undefined} />}
    </Svg>
  );
  const legend = (c: string, kind: 'solid' | 'dashed' | 'thin' | 'fill', text: string) => (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>{swatch(c, kind)}<Text style={{ color: D.text2, fontFamily: fonts.text, fontSize: 13, lineHeight: 18 }}>{text}</Text></View>
  );
  const readRow = (c: string, name: string, value?: string, dashed?: boolean) => (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>{dot(c, dashed)}<Text style={{ color: D.text, fontFamily: fonts.text, fontSize: 14, lineHeight: 20 }}>{name} <Text style={{ fontFamily: fonts.figBold }}>{money(value)}</Text></Text></View>
  );
  return (
    <View style={{ padding: 12, borderRadius: 16, borderWidth: 1, borderColor: D.border, backgroundColor: D.surface }}>
      <View accessibilityLiveRegion="polite" style={{ minHeight: 62 }}>
        {point ? <>
          <Text style={{ color: D.text, fontFamily: fonts.textBold, fontSize: 14, lineHeight: 20 }}>{formatDay(point.date, lang, true)}</Text>
          {readRow(color, tx('With this order'), point.candidate_trough_minor)}
          {hasSaved && savedByDate.has(point.date) ? readRow(lineColor[savedTone], tx('Saved terms'), savedByDate.get(point.date), true) : null}
          {point.baseline_trough_minor != null ? readRow(D.chartBaseline, tx('Without this order'), point.baseline_trough_minor) : null}
          {readRow(D.text3, tx('Minimum to keep'), point.reserve_minor, true)}
        </> : <Text style={{ color: D.text, fontFamily: fonts.text, fontSize: 14, lineHeight: 20 }}>{tx('Touch the chart to see each date.')}</Text>}
      </View>
      <View {...scrub} onLayout={(event) => setWidth(event.nativeEvent.layout.width)}>
        <Pressable accessibilityRole="adjustable"
          accessibilityLabel={tx('Cash forecast. With this order, lowest {amount}. Minimum to keep {reserve}.', { amount: money(plan.lowest), reserve: money(reserve[0]) })}
          accessibilityActions={[{ name: 'increment' }, { name: 'decrement' }]}
          onAccessibilityAction={(event) => move(event.nativeEvent.actionName === 'increment' ? 1 : -1)}
          onKeyDown={(event) => {
            const { key } = event as typeof event & { key?: string };
            if (key === 'ArrowRight' || key === 'ArrowLeft') { event.preventDefault(); move(key === 'ArrowRight' ? 1 : -1); }
          }}
          {...{ onMouseMove: (event: { nativeEvent: { offsetX?: number } }) => {
            if (event.nativeEvent.offsetX != null) seek(event.nativeEvent.offsetX);
          } }}
          onPress={(event) => seek(event.nativeEvent.locationX)}>
          <View pointerEvents="none">
            <Svg width="100%" height={height} viewBox={`0 0 ${width} ${height}`}>
              <Defs><ClipPath id={shadeId}>
                <Path d={`${reserveTrace} L${x(points.length - 1)},${height} L${x(0)},${height} Z`} />
              </ClipPath></Defs>
              {ticks.map((v) => <Line key={v} x1={m.l} x2={width - m.r} y1={y(v)} y2={y(v)} stroke={v === 0 ? D.borderStrong : D.chartGrid} strokeWidth={1} />)}
              {ticks.map((v) => <SvgText fontFamily={fonts.text} key={'t' + v} x={m.l - 8} y={y(v) + 4} fontSize={12} fill={D.text3} textAnchor="end">{lakh(v, lang)}</SvgText>)}
              {shaded ? <Path d={`${activeTrace} L${x(points.length - 1)},${m.t} L${x(0)},${m.t} Z`} fill={color} opacity={0.14} clipPath={`url(#${shadeId})`} /> : null}
              {hasBaseline ? <Polyline points={line(baseline)} stroke={D.chartBaseline} strokeWidth={2} fill="none" /> : null}
              {hasSaved ? <Polyline points={line(old)} stroke={lineColor[savedTone]} strokeWidth={2} strokeDasharray="6 4" fill="none" /> : null}
              <Polyline points={line(reserve)} stroke={D.text3} strokeWidth={1.25} strokeDasharray="3 3" fill="none" />
              <Halo x={width - m.r} y={y(reserve[reserve.length - 1]) - 6} weight="600" fill={D.text2} anchor="end">{tx('Minimum to keep')}</Halo>
              <Polyline points={line(active)} stroke={color} strokeWidth={3} fill="none" strokeLinejoin="round" />
              {marked ? <>
                <Circle cx={x(lowest)} cy={lowY} r={5} fill={D.surface} stroke={color} strokeWidth={2.5} />
                <Halo x={lowX} y={lowY < m.t + 22 ? lowY + 20 : lowY - 10} weight="700" fill={D.text} anchor="middle">{lowLabel}</Halo>
              </> : null}
              {[0, middle, points.length - 1].map((i) => (
                <SvgText fontFamily={fonts.text} key={'x' + i} x={x(i)} y={height - 8} fontSize={12} fill={D.text3} textAnchor={i === 0 ? 'start' : i === points.length - 1 ? 'end' : 'middle'}>{formatDay(points[i].date, lang)}</SvgText>
              ))}
              {index != null ? <>
                <Line x1={x(index)} x2={x(index)} y1={m.t} y2={height - m.b} stroke={D.text2} strokeWidth={1} />
                {hasBaseline ? <Circle cx={x(index)} cy={y(baseline[index]!)} r={4.5} fill={D.chartBaseline} /> : null}
                {old[index] != null ? <Circle cx={x(index)} cy={y(old[index]!)} r={4.5} fill={lineColor[savedTone]} /> : null}
                <Circle cx={x(index)} cy={y(active[index])} r={4.5} fill={color} />
              </> : null}
              <Rect width={width} height={height} fill="transparent" />
            </Svg>
          </View>
        </Pressable>
      </View>
      <View style={{ marginTop: 8, flexDirection: 'row', flexWrap: 'wrap', columnGap: 14, rowGap: 6 }}>
        {legend(color, 'solid', pct != null ? tx('With this order ({pct} upfront)', { pct: pct / 100 + '%' }) : tx('With this order'))}
        {hasSaved ? legend(lineColor[savedTone], 'dashed', savedPct != null ? tx('Saved terms ({pct} upfront)', { pct: savedPct / 100 + '%' }) : tx('Saved terms')) : null}
        {hasBaseline ? legend(D.chartBaseline, 'thin', tx('Without this order')) : null}
        {legend(D.text3, 'dashed', tx('Minimum cash to keep ({amount})', { amount: money(reserve[0]) }))}
        {shaded ? legend(color, 'fill', tx('Below what you need to keep')) : null}
      </View>
      <Text style={{ marginTop: 10, color: D.text, fontFamily: fonts.text, fontSize: 14, lineHeight: 20 }}>
        {tx(shaded ? 'The shaded area shows when your cash falls below the amount your business needs to keep.'
          : 'Your cash stays above the dashed line, the amount your business needs to keep.')}
      </Text>
    </View>
  );
}
