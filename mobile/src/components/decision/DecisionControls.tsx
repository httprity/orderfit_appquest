import { useRef, useState } from 'react';
import { Pressable, Text, TextInput, View } from 'react-native';

import { validDate } from '@/components/OrderTermsFields';
import { fonts } from '@/constants/theme';
import { asciiDigits, formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
import { useTx } from '@/lib/decision-text';
import type { DecisionVerdict, PaymentDraft } from '@/lib/order-decision';
import type { SeriesPoint } from '@/lib/api/screen-types';
import {
  AssessmentSurface, BottomSheet, DIcon, GhostButton, PaymentBreakdown, PlanResultCard as ResultCard, PrimaryButton,
  StatusTag, TextLink, useLocalDigits, useNarrow, type ResultState,
  useD,
} from './kit';
import { useHorizontalScrub } from './use-horizontal-scrub';

export type Plan = {
  cash: boolean;
  policy: boolean | undefined;
  lowest: string;
  gap: string;
  margin: string;
  firstShortfall?: string | null;
  advance: string;
  advanceDate?: string | null;
  remaining: string;
  remainingDate?: string | null;
  bps?: number | null;
  /** The remaining payment's share as the engine reports it. Never derived in the app; absent when the contract has none. */
  remainingBps?: number | null;
  /** The engine's date of the lowest balance, used to mark the chart without searching the series. */
  lowestDate?: string | null;
  reserve?: string;
  points?: readonly SeriesPoint[];
  /** Engine messages and data warnings for this exact result. */
  notices?: readonly PlanNotice[];
  /**
   * The engine's financial_risk "existing_shortfall": the plan passes the cash check, but the business is already
   * below its reserve without this order. `cash` is true; the reserve figures must not be read as "above reserve".
   */
  preExisting?: boolean;
};

/** Server text is shown as sent; demo-engine flags map to translated copy. */
export type PlanNotice = { code: string; text: string } | { code: 'beyondCoverage' | 'baselineBelow'; date: string } | { code: 'preExisting' };

/** Engine notices for the result above them. Nothing is shown when there are none. */
export function Notices({ items, top = 10 }: { items?: readonly PlanNotice[]; top?: number }) {
  const D = useD();
  const { t, lang } = usePrefs();
  const tx = useTx();
  if (!items?.length) return null;
  // Different codes can carry the same plain wording (the app's pre-existing flag and the engine's message): show it once.
  const texts = [...new Set(items.map((item) => 'text' in item ? item.text : item.code === 'preExisting' ? tx('Your cash is already below your reserve without this order.')
    : t(item.code).replace('{date}', formatDay(item.date, lang, true))))];
  return (
    <View accessibilityRole="summary" style={{ marginTop: top, gap: 8 }}>
      {texts.map((text) => (
        <View key={text} style={{ flexDirection: 'row', alignItems: 'flex-start', gap: 10 }}>
          <View style={{ marginTop: 2 }}><DIcon name="info" size={16} color={D.text2} /></View>
          <Text style={{ flex: 1, color: D.text2, fontFamily: fonts.text, fontSize: 14, lineHeight: 20 }}>{text}</Text>
        </View>
      ))}
    </View>
  );
}

const COPY = {
  safe: { heading: "You're good to go.", copy: 'You have enough cash to complete this order.', label: 'Cash above your reserve' },
  adjust: { heading: 'Almost good to go.', copy: 'A small change to your payment terms could make this order safe.', label: 'Extra cash you need' },
  risk: { heading: 'This order is risky.', copy: 'Your current payment terms could leave your business short of cash.', label: 'Extra cash you need' },
  /** Unsafe only because of business policy: the engine says the cash itself stays above the reserve. */
  policy: { heading: 'These payment terms are outside your business policy.', copy: 'Your cash stays above your reserve, but the upfront payment is above your business limit.', label: 'Cash above your reserve' },
} as const;

/** Assessment for the saved terms (A, B, C). The figure is the engine's margin or gap. */
export function Assessment({ verdict, plan, currency }: { verdict: DecisionVerdict; plan: Plan; currency?: string }) {
  const tx = useTx();
  const policyOnly = verdict !== 'safe' && plan.cash && plan.policy === false;
  if (verdict === 'safe' && plan.preExisting) {
    return <AssessmentSurface tone="safe" heading={tx('This order passes the cash check.')} copy={tx('Your cash is already below your reserve without this order.')}
      label={tx('Lowest cash balance')} figure={formatMoney(plan.lowest, currency)} />;
  }
  const c = COPY[policyOnly ? 'policy' : verdict];
  return <AssessmentSurface tone={verdict} heading={tx(c.heading)} copy={tx(c.copy)} label={tx(c.label)}
    figure={formatMoney(verdict === 'safe' || policyOnly ? plan.margin : plan.gap, currency)} />;
}

/** "{pct}% · by {d Mon}" meta lines; amounts come from the engine result. */
export function Payments({ plan, draft, currency, editDates }: { plan?: Plan; draft?: PaymentDraft; currency?: string; editDates?: () => void }) {
  const tx = useTx();
  const { lang } = usePrefs();
  // An exact amount is labelled with the engine's figure (result or recommendation), never a re-derived one.
  const bps = draft?.exactAdvanceMinor != null ? plan?.bps ?? draft.labelBps ?? (draft.exactAdvanceMinor === '0' ? 0 : null) : draft?.bps ?? plan?.bps;
  const upfrontDate = draft?.advanceDate || plan?.advanceDate;
  const remainingDate = draft?.remainingDate || plan?.remainingDate;
  const by = (iso?: string | null) => iso ? tx('by {date}', { date: formatDay(iso, lang) }) : null;
  const pct = (value: number) => value / 100 + '%';
  return (
    <PaymentBreakdown editDates={editDates}
      upfront={formatMoney(plan?.advance, currency)}
      remaining={formatMoney(plan?.remaining, currency)}
      upfrontMeta={bps === 0 ? tx('No upfront payment') : [bps != null ? pct(bps) : null, by(upfrontDate)].filter(Boolean).join(' · ') || '—'}
      remainingMeta={[plan?.remainingBps != null ? pct(plan.remainingBps) : null, by(remainingDate)].filter(Boolean).join(' · ') || '—'} />
  );
}

const thumb = 28;

export function PercentageControl({ bps, baseline, recommended, maxBps, amountOnly, onChange, onReset }: {
  bps: number; baseline: number; recommended: boolean; maxBps?: number | null;
  amountOnly?: boolean;
  onChange: (bps: number) => void; onReset: () => void;
}) {
  const D = useD();
  const tx = useTx();
  const narrow = useNarrow();
  const digits = useLocalDigits();
  const [typing, setTyping] = useState<string>();
  const [focused, setFocused] = useState(false);
  const width = useRef(1);
  const pct = bps / 100;
  const base = baseline / 100;
  // A tap or drag on web can arrive without a position; never turn that into a NaN plan.
  const update = (value: number) => { if (Number.isFinite(value)) onChange(Math.max(0, Math.min(100, Math.round(value))) * 100); };
  const seek = (x: number) => update((x - thumb / 2) * 100 / Math.max(1, width.current - thumb));
  const scrub = useHorizontalScrub(seek);
  const changed = bps !== baseline;
  const at = (value: number) => ({ left: `${value}%` as `${number}%`, marginLeft: thumb / 2 - (value / 100) * thumb });
  /** A centred label column of a real width (web caps a one-line Text at its parent's width). */
  const label = (value: number, w: number) => ({ left: `${value}%` as `${number}%`, marginLeft: thumb / 2 - (value / 100) * thumb - w / 2, width: w });
  const stepper = (label: string, icon: 'minus' | 'plus', disabled: boolean, next: number) => (
    <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ disabled }} disabled={disabled} onPress={() => update(next)}
      style={({ pressed }) => ({ width: 48, height: 48, borderRadius: 24, alignItems: 'center', justifyContent: 'center', borderWidth: 1,
        borderColor: D.borderStrong, backgroundColor: disabled ? D.bg : pressed ? D.surface2 : D.surface })}>
      <DIcon name={icon} size={22} color={disabled ? D.disabledText : D.text} />
    </Pressable>
  );

  return (
    <View>
      <View style={{ flexDirection: 'row', justifyContent: 'center', alignItems: 'center', gap: narrow ? 12 : 16, marginTop: 12 }}>
        {stepper(tx('Decrease upfront percentage'), 'minus', bps <= 0, Math.ceil(pct) - 1)}
        <View style={{ minWidth: 120, paddingHorizontal: 4, paddingBottom: 2, flexDirection: 'row', alignItems: 'baseline', justifyContent: 'center', borderBottomWidth: 2, borderColor: focused ? D.brandStrong : D.borderStrong }}>
          <TextInput accessibilityLabel={tx('Upfront percentage')} keyboardType="number-pad" inputMode="numeric" selectTextOnFocus maxLength={3}
            value={digits(typing ?? (amountOnly ? '' : String(pct)))} placeholder="—" placeholderTextColor={D.text3} selectionColor={D.brandStrong}
            onFocus={() => { setFocused(true); setTyping(amountOnly ? '' : String(pct)); }}
            onChangeText={(value) => {
              const digits = asciiDigits(value).replace(/[^0-9]/g, '').slice(0, 3);
              setTyping(digits ? String(Math.min(100, Number(digits))) : '');
              if (digits) update(Number(digits));
            }}
            onBlur={() => { setFocused(false); setTyping(undefined); }}
            style={{ width: (narrow ? 32 : 36) * Math.max(1, (typing ?? (amountOnly ? '' : String(pct))).length || 1) + 4, textAlign: 'right', color: D.text, fontFamily: fonts.figXBold, fontSize: narrow ? 52 : 58, lineHeight: narrow ? 56 : 62, letterSpacing: -1.6, padding: 0, fontVariant: ['tabular-nums'] }} />
          <Text style={{ marginLeft: 2, color: D.text, fontFamily: fonts.figBold, fontSize: narrow ? 30 : 34 }}>%</Text>
        </View>
        {stepper(tx('Increase upfront percentage'), 'plus', bps >= 10000, Math.floor(pct) + 1)}
      </View>
      <Text style={{ marginTop: 6, textAlign: 'center', color: D.text2, fontFamily: fonts.text, fontSize: 14, lineHeight: 20 }}>{tx('of the order value, paid upfront')}</Text>
      <View style={{ marginTop: 4, minHeight: 44, flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'center', columnGap: 10 }}>
        {changed ? <>
          <StatusTag tone="neutral">{tx('Your choice')}</StatusTag>
          <TextLink label={tx(recommended ? 'Reset to recommended' : 'Reset to current')} onPress={onReset} />
        </> : recommended ? <StatusTag tone="safe" icon>{tx('Recommended')}</StatusTag> : <StatusTag tone="neutral">{tx('Current terms')}</StatusTag>}
      </View>
      <View style={{ marginTop: 4, paddingTop: 26, paddingBottom: 30 }}>
        <Text style={{ position: 'absolute', top: 4, left: 0, color: D.text3, fontFamily: fonts.text, fontSize: 13 }}>{digits('0%')}</Text>
        <Text style={{ position: 'absolute', top: 4, right: 0, color: D.text3, fontFamily: fonts.text, fontSize: 13 }}>{digits('100%')}</Text>
        {maxBps != null ? (
          <View pointerEvents="none" style={{ position: 'absolute', top: 2, ...label(maxBps / 100, 110), alignItems: 'center' }}>
            <Text numberOfLines={1} style={{ width: 110, textAlign: 'center', color: D.text2, fontFamily: fonts.textSemi, fontSize: 13, lineHeight: 16 }}>{tx('Your limit {pct}', { pct: maxBps / 100 + '%' })}</Text>
            <View style={{ marginTop: 3, width: 2, height: 10, borderRadius: 1, backgroundColor: D.text3 }} />
          </View>
        ) : null}
        <View {...scrub} onLayout={(event) => { width.current = event.nativeEvent.layout.width; }}>
          <Pressable accessibilityRole="adjustable" accessibilityLabel={tx('Upfront payment slider')}
            accessibilityValue={{ min: 0, max: 100, now: amountOnly ? undefined : pct, text: amountOnly ? tx('Choose a percentage') : tx('{pct} upfront', { pct: pct + '%' }) }}
            accessibilityActions={[{ name: 'increment' }, { name: 'decrement' }]}
            onAccessibilityAction={(event) => update(event.nativeEvent.actionName === 'increment' ? Math.floor(pct) + 1 : Math.ceil(pct) - 1)}
            onKeyDown={(event) => {
              const { key } = event as typeof event & { key?: string };
              if (key === 'ArrowRight' || key === 'ArrowUp') { event.preventDefault(); update(Math.floor(pct) + 1); }
              if (key === 'ArrowLeft' || key === 'ArrowDown') { event.preventDefault(); update(Math.ceil(pct) - 1); }
            }}
            onPress={(event) => seek(event.nativeEvent.locationX ?? (event.nativeEvent as { offsetX?: number }).offsetX ?? Number.NaN)}
            style={{ height: 44, justifyContent: 'center' }}>
            <View pointerEvents="none" style={{ height: 8, borderRadius: 4, backgroundColor: D.track }}>
              <View style={{ height: 8, borderRadius: 4, backgroundColor: D.brand, width: `${amountOnly ? 0 : pct}%` }} />
            </View>
            {!amountOnly ? <View pointerEvents="none" style={{ position: 'absolute', ...at(pct), marginLeft: -(pct / 100) * thumb, width: thumb, height: thumb, borderRadius: thumb / 2,
              borderWidth: 2, borderColor: D.brandStrong, backgroundColor: D.knob, boxShadow: `0 1px 3px ${D.knobShadow}` }} /> : null}
          </Pressable>
        </View>
        {changed && !amountOnly ? (
          <Pressable accessibilityRole="button" accessibilityLabel={tx(recommended ? 'Set to recommended {pct}' : 'Set to current {pct}', { pct: base + '%' })} onPress={onReset}
            style={{ position: 'absolute', bottom: 0, minHeight: 32, justifyContent: 'flex-end', paddingBottom: 2, ...label(base, 130), alignItems: 'center' }}>
            <View style={{ width: 2, height: 10, borderRadius: 1, marginBottom: 4, backgroundColor: D.safe.dot }} />
            <Text numberOfLines={1} style={{ width: 130, textAlign: 'center', color: D.safe.ink, fontFamily: fonts.textSemi, fontSize: 13, lineHeight: 16 }}>{tx(recommended ? 'Recommended {pct}' : 'Current {pct}', { pct: base + '%' })}</Text>
          </Pressable>
        ) : null}
      </View>
    </View>
  );
}

/** E — payment dates sheet. Edits a copy; nothing changes until Save. */
export function DateSheet({ draft, amounts, onCancel, onSave }: {
  draft: PaymentDraft; amounts?: { upfront: string; remaining: string; remainingBps?: number | null }; onCancel: () => void; onSave: (value: PaymentDraft) => void;
}) {
  const D = useD();
  const tx = useTx();
  const [advanceDate, setAdvanceDate] = useState(draft.advanceDate);
  const [remainingDate, setRemainingDate] = useState(draft.remainingDate);
  const [submitted, submit] = useState(false);
  const advanceEnabled = draft.bps !== 0 || Boolean(draft.exactAdvanceMinor && draft.exactAdvanceMinor !== '0');
  const error = (!(draft.bps === 10000 && !remainingDate) && !validDate(remainingDate)) || (advanceEnabled && !validDate(advanceDate))
    ? tx('Please choose both dates.') : advanceEnabled && remainingDate && remainingDate < advanceDate
      ? tx("The remaining payment can't be before the upfront payment.") : null;
  const digits = useLocalDigits();
  const pct = draft.exactAdvanceMinor != null ? (draft.labelBps != null ? draft.labelBps / 100 : null) : draft.bps / 100;
  const field = (label: string, hint: string, value: string, set: (v: string) => void, editable = true) => (
    <View style={{ marginTop: 20, gap: 4 }}>
      <Text style={{ color: D.text, fontFamily: fonts.textSemi, fontSize: 16, lineHeight: 22 }}>{label}</Text>
      <Text style={{ color: D.text3, fontFamily: fonts.text, fontSize: 14, lineHeight: 20 }}>{digits(hint)}</Text>
      <TextInput accessibilityLabel={label} placeholder="YYYY-MM-DD" placeholderTextColor={D.text3} editable={editable} value={value}
        onChangeText={(next) => set(asciiDigits(next))} inputMode="numeric"
        style={{ marginTop: 4, height: 48, paddingHorizontal: 14, borderRadius: 14, borderWidth: 1, borderColor: D.borderStrong,
          backgroundColor: editable ? D.surface : D.disabledBg, color: editable ? D.text : D.disabledText, fontFamily: fonts.figSemi, fontSize: 16 }} />
    </View>
  );
  return (
    <BottomSheet open title={tx('Payment dates')} onClose={onCancel}
      intro={tx('When should your customer pay? Changing a date means OrderFit checks your plan again.')}
      actions={<>
        <PrimaryButton label={tx('Save dates')} onPress={() => { submit(true); if (!error) onSave({ ...draft, advanceDate, remainingDate }); }} />
        <GhostButton label={tx('Cancel')} onPress={onCancel} />
      </>}>
      {field(tx('Upfront payment date'), advanceEnabled ? [amounts?.upfront, pct != null ? pct + '%' : null].filter(Boolean).join(' · ') : tx('No upfront payment in this plan'),
        advanceDate, setAdvanceDate, advanceEnabled)}
      {field(tx('Remaining payment date'), [amounts?.remaining, amounts?.remainingBps != null ? amounts.remainingBps / 100 + '%' : null].filter(Boolean).join(' · '), remainingDate, setRemainingDate)}
      {submitted && error ? <Text accessibilityRole="alert" style={{ marginTop: 12, color: D.risk.ink, fontFamily: fonts.textSemi, fontSize: 15, lineHeight: 22 }}>{error}</Text> : null}
    </BottomSheet>
  );
}

/** The result card for the current inputs only: checking, result or failure (never stale). */
export function PlanResultCard({ plan, checking, error, retry, currency, verdict, override }: {
  plan?: Plan; checking: boolean; error: boolean; retry: () => void; currency?: string; verdict: DecisionVerdict; override?: ResultState;
}) {
  const tx = useTx();
  const state: ResultState = override ? override : checking ? { kind: 'checking' }
    : error ? { kind: 'failure', retry }
      : plan ? plan.cash && plan.preExisting ? { kind: 'idle', title: tx('This order passes the cash check.'), body: tx('Your cash is already below your reserve without this order.') }
        : plan.cash ? { kind: 'safe', figure: formatMoney(plan.margin, currency) }
        : { kind: 'notSafe', figure: formatMoney(plan.gap, currency), tone: verdict === 'risk' ? 'risk' : 'adjust' }
        : { kind: 'checking' };
  return <ResultCard state={state} />;
}
