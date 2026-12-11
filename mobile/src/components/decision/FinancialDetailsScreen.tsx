import { useId, useRef, useState } from 'react';
import { Pressable, useWindowDimensions, View } from 'react-native';
import Svg, { Circle, ClipPath, Defs, Line, Path, Polyline, Rect } from 'react-native-svg';

import { CalculationDetails } from '@/components/CashResult';
import { ConsultButton } from '@/components/ConsultButton';
import { Button, Card, Heading, List, Pill, Row, Screen, Sheet, SummaryRow, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import type { SeriesPoint } from '@/lib/api/screen-types';
import { formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
import type { DecisionVerdict, PaymentDraft } from '@/lib/order-decision';
import { Metric, Pair, type Plan } from './DecisionControls';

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
  impact?: string;
  verdict: DecisionVerdict;
  error: boolean;
  checkedAt?: string | null;
  calculation: () => void;
  report?: () => void;
};

export function FinancialDetailsScreen({ order, saved, plan, draft, points, savedPoints, without, impact, verdict, error, checkedAt, calculation, report }: Props) {
  const { colors, lang, t } = usePrefs();
  const { width } = useWindowDimensions();
  const [explain, setExplain] = useState(false);
  const [expanded, setExpanded] = useState(0);
  const money = (value?: string | null) => formatMoney(value, order.currency);
  const value = plan?.cash ? plan.margin : plan?.gap;
  const reserve = plan?.reserve ?? (plan ? points?.[0]?.reserve_minor : undefined);
  const label = plan?.cash ? 'Cash above your reserve' : 'Extra money you need';
  const tone = plan?.cash ? 'good' : verdict === 'risk' ? 'bad' : 'warn';
  const figureColor = tone === 'good' ? colors.green : tone === 'bad' ? colors.redInk : colors.amber;
  const pct = draft?.bps ?? saved.bps;
  const comparison = (title: string, amount?: string, safe?: boolean) => (
    <Card style={{ flex: 1, minWidth: 0, gap: 4, padding: 12 }}>
      <T style={{ fontFamily: fonts.textBold }}>{title}</T>
      <T>Lowest cash balance</T>
      <T fig style={{ fontFamily: fonts.figBold, fontSize: 19 }}>{money(amount)}</T>
      <Pill tone={safe === undefined ? 'neutral' : safe ? 'good' : 'bad'}>{safe === undefined ? 'Not checked' : safe ? 'Enough cash' : 'Not enough cash'}</Pill>
    </Card>
  );
  return (
    <Screen title="Financial details" back>
      <T>{order.customer}</T>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', minHeight: 44, gap: 8, justifyContent: 'space-between', alignItems: 'center' }}>
        <T style={{ fontFamily: fonts.textBold }}>{draft ? 'Your adjusted payment plan' : 'Your current payment plan'}</T>
        {pct != null ? <Pill tone="neutral">{pct / 100}% upfront</Pill> : null}
      </View>
      {draft ? <T>{saved.bps === draft.bps ? 'Not saved · new payment dates' : saved.bps == null ? 'Not saved' : 'Not saved · saved terms are ' + saved.bps / 100 + '% upfront'}</T> : null}
      <Card tone={plan ? tone : undefined} style={{ gap: 6 }}>
        <T style={{ fontFamily: fonts.textBold }}>{plan ? label : error ? "We couldn't check this plan." : "This plan hasn't been checked yet."}</T>
        {plan ? <>
          <T fig style={{ fontSize: 34, color: figureColor, fontFamily: fonts.figBold }}>{money(value)}</T>
          <T>{plan.cash ? 'Your cash stays this much above the amount your business needs to keep.'
            : 'You need this amount to complete the order while protecting your minimum cash reserve.'}</T>
        </> : null}
      </Card>
      <Pair>
        <Metric label="Lowest cash balance" value={money(plan?.lowest)} />
        <Metric label="Minimum cash to keep" value={money(reserve)} />
      </Pair>
      {plan?.firstShortfall ? <Card><T>Cash falls below your reserve from</T>
        <T style={{ fontFamily: fonts.textBold }}>{formatDay(plan.firstShortfall, lang, true)}</T></Card> : null}
      <Heading title="What happens if you take this order?" />
      <View style={{ flexDirection: width <= 340 ? 'column' : 'row', gap: 10 }}>
        {comparison('Without this order', without?.lowest, without?.cash)}
        {comparison('With this order', plan?.lowest, plan?.cash)}
      </View>
      {impact != null ? <Card><SummaryRow label="Impact on your lowest cash balance" value={(impact.startsWith('-') || impact === '0' ? '' : '+') + money(impact)} last /></Card> : null}
      <Heading title="How your cash changes" />
      {plan && points && points.length > 1 ? (
        <DecisionChart points={points} savedPoints={draft ? savedPoints : undefined} plan={plan} verdict={verdict} currency={order.currency} />
      ) : <T>No cash forecast is available for this plan.</T>}
      <Heading title="Understand your finances" />
      <Button variant="outline" label="What do these numbers mean?" onPress={() => { setExpanded(0); setExplain(true); }} />
      <List>
        <Row icon="receipt" title="Full calculation" sub="How we worked it out" onPress={calculation} />
        {report ? <Row icon="receipt" title="Download report" sub={draft ? 'PDF for the saved evaluation' : 'Save as PDF'} onPress={report} /> : null}
      </List>
      <CalculationDetails />
      <ConsultButton snapshot={[order.customer, plan ? label + ' · ' + money(value) : null].filter(Boolean).join('\n')} />
      {checkedAt ? <T>Forecast as of {formatDay(checkedAt.slice(0, 10), lang, true)} · {order.currency}</T> : null}
      <T>{t('projNote')}</T>
      {explain ? <Sheet open title="Let's understand your numbers" closeLabel="Got it" onClose={() => setExplain(false)}>
        {!plan ? <T>This plan hasn&apos;t been checked yet.</T> : [
          { name: 'Lowest cash balance', amount: plan.lowest, body: 'This is the least cash your business would have at any point while doing this order.' },
          { name: 'Minimum cash to keep', amount: reserve, body: 'The money your business wants to keep aside at all times, for bills and emergencies.' },
          { name: label, amount: value, body: plan.cash ? 'Your cash stays this much above the amount your business needs to keep.'
            : 'This is the extra money you would need so your cash never drops below the amount you want to keep.' },
        ].map((row, index) => (
          <View key={row.name}>
            <Pressable accessibilityRole="button" accessibilityState={{ expanded: expanded === index }} onPress={() => setExpanded(expanded === index ? -1 : index)}
              style={{ minHeight: 56, justifyContent: 'center' }}>
              <T style={{ fontFamily: fonts.textBold }}>{row.name} · {money(row.amount)}</T>
            </Pressable>
            {expanded === index ? <T>{row.body}</T> : null}
          </View>
        ))}
      </Sheet> : null}
    </Screen>
  );
}

function DecisionChart({ points, savedPoints, verdict, plan, currency }: {
  points: readonly ForecastPoint[]; savedPoints?: readonly SeriesPoint[];
  verdict: DecisionVerdict; plan: Plan; currency?: string;
}) {
  const { colors, lang } = usePrefs();
  const [selected, setSelected] = useState<number>();
  const [width, setWidth] = useState(300);
  const start = useRef({ x: 0, y: 0, offset: 0 });
  const seek = (x: number) => {
    setSelected(Math.max(0, Math.min(points.length - 1, Math.round((x - 10) / Math.max(1, width - 20) * (points.length - 1)))));
  };
  const savedByDate = new Map(savedPoints?.map((point) => [point.date, point.candidate_trough_minor]));
  const active = points.map((point) => point.candidate_trough_minor);
  const baseline = points.map((point) => point.baseline_trough_minor);
  const old = points.map((point) => savedByDate.get(point.date));
  const levels = [...active, ...baseline, ...old, ...points.map((p) => p.reserve_minor)].flatMap((v) => v == null ? [] : [Number(v)]);
  const min = Math.min(...levels);
  const span = Math.max(...levels) - min || 1;
  const x = (index: number) => 10 + index * (width - 20) / (points.length - 1);
  const y = (value: string) => 15 + (1 - (Number(value) - min) / span) * 150;
  const line = (values: (string | undefined)[]) => values.flatMap((v, i) => v == null ? [] : [x(i) + ',' + y(v)]).join(' ');
  const reserve = points.map((p) => p.reserve_minor);
  const reserveTrace = line(reserve).replace(/ /g, ' L');
  const activeTrace = line(active).replace(/ /g, ' L');
  const color = plan.cash ? colors.green : verdict === 'risk' ? colors.red : colors.amber;
  const lowest = points.findIndex((p) => p.candidate_trough_minor === plan.lowest);
  const index = selected == null ? undefined : Math.min(selected, points.length - 1);
  const point = index == null ? undefined : points[index];
  const money = (value?: string) => formatMoney(value, currency);
  const step = (delta: number) => setSelected((at) => Math.max(0, Math.min(points.length - 1, (at ?? (delta > 0 ? -1 : points.length)) + delta)));
  const shadeId = 'forecast-reserve-clip-' + useId().replace(/[^a-zA-Z0-9]/g, '');
  return (
    <Card style={{ gap: 8, padding: 12 }}>
      <View accessibilityLiveRegion="polite" style={{ minHeight: 58 }}>
        {point ? <>
          <T style={{ fontFamily: fonts.textBold }}>{formatDay(point.date, lang, true)}</T>
          <T>With this order · {money(point.candidate_trough_minor)}</T>
          {point.baseline_trough_minor != null ? <T>Without this order · {money(point.baseline_trough_minor)}</T> : null}
          {savedByDate.has(point.date) ? <T>Saved terms · {money(savedByDate.get(point.date))}</T> : null}
          <T>Minimum to keep · {money(point.reserve_minor)}</T>
        </> : <T>Touch the chart to see each date.</T>}
      </View>
      <View onLayout={(event) => setWidth(event.nativeEvent.layout.width)}
        onTouchStart={({ nativeEvent: event }) => { start.current = { x: event.pageX, y: event.pageY, offset: event.locationX }; }}
        onMoveShouldSetResponderCapture={({ nativeEvent: event }) => {
          const dx = Math.abs(event.pageX - start.current.x);
          return dx > 5 && dx > Math.abs(event.pageY - start.current.y);
        }}
        onResponderMove={({ nativeEvent: event }) => seek(start.current.offset + event.pageX - start.current.x)}>
        <Pressable accessibilityRole="adjustable" accessibilityLabel={'Cash forecast. Lowest ' + money(plan.lowest) + '. Minimum to keep ' + money(points[0].reserve_minor)}
          accessibilityActions={[{ name: 'increment' }, { name: 'decrement' }]}
          onAccessibilityAction={(event) => step(event.nativeEvent.actionName === 'increment' ? 1 : -1)}
          onKeyDown={(event) => {
            const { key } = event as typeof event & { key?: string };
            if (key === 'ArrowRight' || key === 'ArrowLeft') { event.preventDefault(); step(key === 'ArrowRight' ? 1 : -1); }
          }}
          {...{ onMouseMove: (event: { nativeEvent: { offsetX?: number } }) => {
            if (event.nativeEvent.offsetX != null) seek(event.nativeEvent.offsetX);
          } }}
          onPress={(event) => seek(event.nativeEvent.locationX)}>
          <View pointerEvents="none">
            <Svg width="100%" height={180} viewBox={'0 0 ' + width + ' 180'}>
              <Defs><ClipPath id={shadeId}>
                <Path d={`M${reserveTrace} L${x(points.length - 1)},180 L${x(0)},180 Z`} />
              </ClipPath></Defs>
              {[15, 65, 115, 165].map((at) => <Line key={at} x1={10} x2={width - 10} y1={at} y2={at} stroke={colors.lineSoft} />)}
              {plan.firstShortfall ? <Path d={`M${activeTrace} L${x(points.length - 1)},15 L${x(0)},15 Z`} fill={color} opacity={0.14} clipPath={`url(#${shadeId})`} /> : null}
              {baseline.every((v) => v != null) ? <Polyline points={line(baseline)} stroke={colors.muted} strokeWidth={2} fill="none" /> : null}
              {old.filter((v) => v != null).length > 1 ? <Polyline points={line(old)} stroke={colors.amber} strokeWidth={2} strokeDasharray="6 4" fill="none" /> : null}
              <Polyline points={line(reserve)} stroke={colors.reserve} strokeWidth={1} strokeDasharray="3 3" fill="none" />
              <Polyline points={line(active)} stroke={color} strokeWidth={3} fill="none" />
              {lowest >= 0 ? <Circle cx={x(lowest)} cy={y(active[lowest])} r={5} fill={colors.surface} stroke={color} strokeWidth={2} /> : null}
              {index != null ? <>
                <Line x1={x(index)} x2={x(index)} y1={15} y2={165} stroke={colors.muted} />
                <Circle cx={x(index)} cy={y(active[index])} r={5} fill={color} />
              </> : null}
              <Rect width={width} height={180} fill="transparent" />
            </Svg>
          </View>
        </Pressable>
      </View>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
        <T>{formatDay(points[0].date, lang)}</T><T>{formatDay(points[points.length - 1].date, lang)}</T>
      </View>
      <T style={{ color, fontFamily: fonts.textBold }}>With this order · Lowest {money(plan.lowest)}</T>
      {baseline.every((v) => v != null) ? <T>Without this order</T> : null}
      {savedPoints ? <T>Saved terms · dashed</T> : null}
      <T>Minimum to keep · {money(points[0].reserve_minor)}</T>
      {plan.firstShortfall ? <T>The shaded area shows when your cash falls below the amount your business needs to keep.</T> : null}
    </Card>
  );
}
