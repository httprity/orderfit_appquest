import { View } from 'react-native';
import Svg, { Circle, G, Line, Path, Polyline, Text as SvgText } from 'react-native-svg';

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
  const { colors } = usePrefs();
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
    <View accessibilityRole="image" accessibilityLabel={`${minLabel}`} style={{ height: 183 }}>
      <Svg width="100%" height="100%" viewBox={`0 0 ${W} ${H}`}>
        <Path d={area} fill={stroke} opacity={0.08} />
        <Line x1={PL} x2={W - PR} y1={y(reserve)} y2={y(reserve)} stroke={colors.reserve} strokeWidth={1.4} strokeDasharray="5 4" />
        <SvgText x={W - PR} y={y(reserve) - 5} fontSize={9} fontFamily={fonts.figSemi} fill={colors.amber} textAnchor="end">{reserveLabel}</SvgText>
        {showBaseline ? <Polyline points={line(base)} fill="none" stroke={colors.muted} strokeWidth={1.4} strokeDasharray="3 3" opacity={0.7} /> : null}
        <Polyline points={line(cand)} fill="none" stroke={stroke} strokeWidth={2.6} strokeLinejoin="round" strokeLinecap="round" />
        {markers.map((m, k) => {
          const i = idxOf(m.date);
          if (i < 0) return null;
          return (
            <G key={`${m.date}-${k}`}>
              <Circle cx={x(i)} cy={H - PB + 8} r={3.5} fill={m.tone === 'in' ? colors.green : colors.red} />
              <SvgText x={x(i)} y={H - 8} fontSize={9} fontFamily={fonts.textSemi} fill={colors.muted} textAnchor="middle">{m.label}</SvgText>
            </G>
          );
        })}
        <Circle cx={x(minI)} cy={y(cand[minI])} r={4} fill={stroke} />
        <SvgText x={Math.min(Math.max(x(minI), 40), W - 40)} y={y(cand[minI]) - 9} fontSize={10} fontFamily={fonts.figBold} fill={stroke} textAnchor="middle">{minLabel}</SvgText>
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
