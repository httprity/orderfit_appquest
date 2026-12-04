import { useId } from 'react';
import { Text, View } from 'react-native';
import Svg, { Circle, Defs, Line, LinearGradient, Path, Polyline, Stop, Text as SvgText } from 'react-native-svg';

import { fonts } from '@/constants/theme';
import type { SeriesPoint } from '@/lib/api/generated-api';
import { formatDay } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

export type ChartMarker = { date: string; tone: 'in' | 'out' };

const W = 326;
const H = 178;
const PL = 10;
const PR = 10;
const PT = 26;
const PB = 34;

/**
 * Cash chart. Every value comes from the server series. Number() is used ONLY to place pixels
 * (layout); no balance, minimum or breach is computed here. Labels are server strings.
 */
export function CashChart({ points, breachDate, unsafe, minLabel, reserveLabel, markers, showBaseline = true, domain }: { points: readonly Pick<SeriesPoint, 'date' | 'candidate_trough_minor' | 'baseline_trough_minor' | 'reserve_minor'>[]; breachDate: string | null; unsafe: boolean; minLabel: string; reserveLabel: string; markers: readonly ChartMarker[]; showBaseline?: boolean; domain?: { lo: number; hi: number } }) {
  const { colors, t, lang } = usePrefs();
  const fillId = useId();
  if (points.length < 2) return null;
  const cand = points.map((p) => Number(p.candidate_trough_minor));
  const base = points.map((p) => Number(p.baseline_trough_minor));
  const reserve = Number(points[0].reserve_minor);
  const all = [...cand, ...base, reserve];
  // An optional shared domain keeps the vertical scale the same when comparing scenarios.
  const lo = Math.min(...all, ...(domain ? [domain.lo] : []));
  const hi = Math.max(...all, ...(domain ? [domain.hi] : []));
  const span = hi - lo || 1;
  const x = (i: number) => PL + (i / (points.length - 1)) * (W - PL - PR);
  const y = (v: number) => PT + (1 - (v - lo) / span) * (H - PT - PB);
  const line = (arr: number[]) => arr.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
  const idxOf = (d: string) => points.findIndex((p) => p.date === d);
  let minI = 0;
  cand.forEach((v, i) => { if (v < cand[minI]) minI = i; });
  const bi = breachDate ? idxOf(breachDate) : -1;
  const stroke = unsafe ? colors.red : colors.accent;
  const area = `M${x(0)},${H - PB} L${line(cand).replace(/ /g, ' L')} L${x(points.length - 1)},${H - PB} Z`;

  return (
    <View style={{ gap: 4 }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 6 }}>
        <View style={{ width: 16, borderTopWidth: 2, borderColor: colors.amber, borderStyle: 'dashed' }} />
        <Text style={{ color: colors.amber, fontFamily: fonts.textSemi, fontSize: 13 }}>{reserveLabel}</Text>
      </View>
      <Svg width="100%" height={174} viewBox={`0 0 ${W} ${H}`} accessibilityRole="image" accessibilityLabel={minLabel === '—' ? t('events30') : minLabel}>
        <Defs>
          <LinearGradient id={fillId} x1="0" y1="0" x2="0" y2="1">
            <Stop offset="0" stopColor={stroke} stopOpacity={0.17} />
            <Stop offset="1" stopColor={stroke} stopOpacity={0.025} />
          </LinearGradient>
        </Defs>
        {[0, 1, 2, 3].map((i) => {
          const gridY = PT + (H - PT - PB) * i / 3;
          return <Line key={i} x1={PL} x2={W - PR} y1={gridY} y2={gridY} stroke={colors.line} strokeWidth={1} />;
        })}
        <Path d={area} fill={`url(#${fillId})`} />
        {bi >= 0 ? <Line x1={x(bi)} x2={x(bi)} y1={PT} y2={H - PB} stroke={colors.red} strokeDasharray="2 4" opacity={0.6} /> : null}
        <Line x1={PL} x2={W - PR} y1={y(reserve)} y2={y(reserve)} stroke={colors.reserve} strokeWidth={1.4} strokeDasharray="5 4" />
        {showBaseline ? <Polyline points={line(base)} fill="none" stroke={colors.muted} strokeWidth={1.4} strokeDasharray="3 3" opacity={0.7} /> : null}
        <Polyline points={line(cand)} fill="none" stroke={stroke} strokeWidth={2.6} strokeLinejoin="round" strokeLinecap="round" />
        {markers.map((m, k) => {
          const i = idxOf(m.date);
          if (i < 0) return null;
          return (
            <Circle key={`${m.date}-${k}`} cx={x(i)} cy={y(cand[i])} r={4} fill={m.tone === 'in' ? colors.green : colors.red} stroke={colors.surface} strokeWidth={1.5} />
          );
        })}
        {minLabel !== '—' ? <Circle cx={x(minI)} cy={y(cand[minI])} r={5} fill={stroke} stroke={colors.surface} strokeWidth={2} /> : null}
        <SvgText x={PL} y={H - 9} fontSize={11} fontFamily={fonts.textSemi} fill={colors.muted}>{formatDay(points[0].date, lang)}</SvgText>
        <SvgText x={W - PR} y={H - 9} fontSize={11} fontFamily={fonts.textSemi} fill={colors.muted} textAnchor="end">{formatDay(points[points.length - 1].date, lang)}</SvgText>
        {bi >= 0 ? (
          <>
            <Circle cx={x(bi)} cy={y(cand[bi])} r={11} fill={colors.red} opacity={0.18} />
            <Circle cx={x(bi)} cy={y(cand[bi])} r={7} fill={colors.red} stroke={colors.surface} strokeWidth={2} />
          </>
        ) : null}
      </Svg>
    </View>
  );
}
