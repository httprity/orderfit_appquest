import { Text, View } from 'react-native';
import Svg, { Circle, Line, Path, Polyline, Text as SvgText } from 'react-native-svg';

import { fonts } from '@/constants/theme';
import type { SeriesPoint } from '@/lib/api/generated-api';
import { usePrefs } from '@/lib/i18n';

export type ChartMarker = { date: string; label: string; tone: 'in' | 'out' };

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
export function CashChart({ points, breachDate, unsafe, minLabel, reserveLabel, markers, showBaseline = true }: { points: readonly SeriesPoint[]; breachDate: string | null; unsafe: boolean; minLabel: string; reserveLabel: string; markers: readonly ChartMarker[]; showBaseline?: boolean }) {
  const { colors, t } = usePrefs();
  if (points.length < 2) return null;
  const cand = points.map((p) => Number(p.candidate_trough_minor));
  const base = points.map((p) => Number(p.baseline_trough_minor));
  const reserve = Number(points[0].reserve_minor);
  const all = [...cand, ...base, reserve];
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const span = hi - lo || 1;
  const x = (i: number) => PL + (i / (points.length - 1)) * (W - PL - PR);
  const y = (v: number) => PT + (1 - (v - lo) / span) * (H - PT - PB);
  const line = (arr: number[]) => arr.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
  const idxOf = (d: string) => points.findIndex((p) => p.date === d);
  let minI = 0;
  cand.forEach((v, i) => { if (v < cand[minI]) minI = i; });
  const bi = breachDate ? idxOf(breachDate) : -1;
  const stroke = unsafe ? colors.red : colors.teal;
  const area = `M${x(0)},${H - PB} L${line(cand).replace(/ /g, ' L')} L${x(points.length - 1)},${H - PB} Z`;

  return (
    <View style={{ gap: 4 }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 6 }}>
        <View style={{ width: 16, borderTopWidth: 2, borderColor: colors.amber, borderStyle: 'dashed' }} />
        <Text style={{ color: colors.amber, fontFamily: fonts.textSemi, fontSize: 13 }}>{reserveLabel}</Text>
      </View>
      <Svg width="100%" height={174} viewBox={`0 0 ${W} ${H}`} accessibilityRole="image" accessibilityLabel={minLabel === '—' ? t('events30') : minLabel}>
        <Path d={area} fill={stroke} opacity={0.08} />
        <Line x1={PL} x2={W - PR} y1={y(reserve)} y2={y(reserve)} stroke={colors.reserve} strokeWidth={1.4} strokeDasharray="5 4" />
        {showBaseline ? <Polyline points={line(base)} fill="none" stroke={colors.muted} strokeWidth={1.4} strokeDasharray="3 3" opacity={0.7} /> : null}
        <Polyline points={line(cand)} fill="none" stroke={stroke} strokeWidth={2.6} strokeLinejoin="round" strokeLinecap="round" />
        {markers.map((m, k) => {
          const i = idxOf(m.date);
          if (i < 0) return null;
          return (
            <Circle key={`${m.date}-${k}`} cx={x(i)} cy={H - PB + 8} r={3.5} fill={m.tone === 'in' ? colors.green : colors.red} />
          );
        })}
        {minLabel !== '—' ? <>
          <Circle cx={x(minI)} cy={y(cand[minI])} r={4} fill={stroke} />
          <SvgText x={Math.min(Math.max(x(minI), 48), W - 48)} y={y(cand[minI]) - 9} fontSize={12} fontFamily={fonts.figBold} fill={unsafe ? colors.redInk : colors.tealDark} textAnchor="middle">{minLabel}</SvgText>
        </> : null}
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
