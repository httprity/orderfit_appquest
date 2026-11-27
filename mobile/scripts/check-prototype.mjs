import assert from 'node:assert/strict';

import { light, palettes } from '../src/constants/theme.ts';
import { mockAdvanceTerms, mockOptions, mockOverview, mockSeriesFor } from '../src/lib/mock/data.ts';
import { asciiDigits, formatMoney } from '../src/lib/format.ts';

const textPairs = [
  ['ink', 'paper'], ['muted', 'paper'], ['muted', 'surface'], ['muted', 'tabsBg'],
  ['navInactive', 'surface'], ['ink', 'tipIcon'], ['accentInk', 'smsOut'],
  ['accentInk', 'accentSoft'], ['onAccent', 'accent'], ['redInk', 'redSoft'],
  ['green', 'greenSoft'], ['amber', 'amberSoft'], ['neutralText', 'neutralBg'],
  ['ink', 'surface'], ['accentInk', 'surface'], ['redInk', 'surface'],
  ['green', 'surface'], ['amber', 'surface'], ['muted', 'tipBg'],
  ['ink', 'coolSurface'], ['accentInk', 'coolSurface'], ['accent', 'surface'],
  ['muted', 'disabled'], ['muted', 'nav'], ['accent', 'accentSoft'],
  ['white', 'heroFrom'], ['white', 'heroTo'], ['white', 'profileInk'],
];

function luminance(hex) {
  const channels = hex.slice(1).match(/../g).map((part) => parseInt(part, 16) / 255);
  const linear = channels.map((value) => value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4);
  return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
}

for (const [theme, palette] of Object.entries(palettes)) {
  const colors = { ...palette, white: '#ffffff', profileInk: light.ink };
  for (const [foreground, background] of textPairs) {
    const primary = luminance(colors[foreground]);
    const secondary = luminance(colors[background]);
    const ratio = (Math.max(primary, secondary) + 0.05) / (Math.min(primary, secondary) + 0.05);
    assert.ok(ratio >= 4.5, theme + ' ' + foreground + '/' + background + ' contrast ' + ratio.toFixed(2));
  }
}

assert.equal(asciiDigits('২০২৬-১১-১৪'), '2026-11-14');
assert.equal(asciiDigits('১,২০,০০০'), '1,20,000');
assert.equal(formatMoney(mockOverview.kpis.total_balance_minor), '৳1,80,000');
assert.equal(formatMoney(mockOverview.recent_settlements.find((item) => item.public_ref === 'A104').amount_minor), '৳3,00,000');
assert.equal(formatMoney(mockAdvanceTerms.dep_40.amountMinor), '৳1,20,000');
assert.equal(mockAdvanceTerms.dep_40.day, 1);
assert.equal(mockAdvanceTerms.dep_40_day8.day, 8);
assert.equal(formatMoney(mockOptions.find((option) => option.option_key === 'dep_40').scenarios[0].lowest_balance_minor), '৳70,000');
assert.equal(formatMoney(mockOptions.find((option) => option.option_key === 'dep_40_day8').scenarios[0].lowest_balance_minor), '−৳30,000');

for (const option of mockOptions) {
  const points = mockSeriesFor(option.option_key, 'base').points;
  const base = option.scenarios.find((scenario) => scenario.scenario === 'base');
  const lowest = points.reduce((value, point) => BigInt(point.candidate_trough_minor) < value ? BigInt(point.candidate_trough_minor) : value, BigInt(points[0].candidate_trough_minor));
  const breach = points.find((point) => BigInt(point.candidate_trough_minor) < BigInt(point.reserve_minor));
  assert.equal(base.lowest_balance_minor, String(lowest), option.option_key);
  assert.equal(base.first_breach_date, breach?.date ?? null, option.option_key);
  assert.equal(base.hard_feasible, !breach, option.option_key);
  const timing = mockAdvanceTerms[option.option_key];
  if (timing) {
    const point = points[timing.day];
    assert.equal(BigInt(point.candidate_close_minor) - BigInt(point.candidate_trough_minor), BigInt(timing.amountMinor));
  }
}

console.log('Synthetic balances, advance dates, chart verdicts and ' + (textPairs.length * 2) + ' contrast pairs passed.');
