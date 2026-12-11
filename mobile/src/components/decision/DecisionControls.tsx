import { ActivityIndicator, Pressable, TextInput, View } from 'react-native';
import { useRef, useState, type ReactNode } from 'react';

import { Button, Card, Field, Heading, Pill, Sheet, T } from '@/components/ui';
import { validDate } from '@/components/OrderTermsFields';
import { fonts } from '@/constants/theme';
import { asciiDigits, formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
import type { DecisionVerdict, PaymentDraft } from '@/lib/order-decision';
import type { SeriesPoint } from '@/lib/api/screen-types';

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
  reserve?: string;
  points?: readonly SeriesPoint[];
};

export function Assessment({ verdict, plan, currency, result = false }: {
  verdict: DecisionVerdict; plan: Plan; currency?: string; result?: boolean;
}) {
  const { colors } = usePrefs();
  const good = result ? plan.cash : verdict === 'safe';
  const tone = good ? 'good' : verdict === 'risk' ? 'bad' : 'warn';
  const ink = tone === 'good' ? colors.green : tone === 'bad' ? colors.redInk : colors.amber;
  const title = result ? (good ? 'This plan works.' : 'This plan still needs changes.')
    : verdict === 'safe' ? "You're good to go." : verdict === 'adjust' ? 'Almost good to go.' : 'This order is risky.';
  const copy = verdict === 'safe' ? 'You have enough cash to complete this order.'
    : verdict === 'adjust' ? 'A small change to your payment terms could make this order safe.'
      : 'Your current payment terms could leave your business short of cash.';
  return (
    <Card tone={tone} style={{ gap: 6, padding: 20 }}>
      <View accessibilityLiveRegion={result ? 'polite' : undefined} style={{ gap: 6 }}>
        <T style={{ color: ink, fontSize: 22, fontFamily: fonts.textBold }}>{title}</T>
        {!result ? <T>{copy}</T> : null}
        <T style={{ color: ink }}>{good ? 'Cash above your reserve' : result ? 'Extra cash you still need' : 'Extra cash you need'}</T>
        <T fig style={{ color: ink, fontSize: result ? 28 : 36, fontFamily: fonts.figBold }}>{formatMoney(good ? plan.margin : plan.gap, currency)}</T>
      </View>
    </Card>
  );
}

export function Metric({ label, value, sub }: { label: string; value: string; sub?: string }) {
  const { colors } = usePrefs();
  return (
    <Card style={{ flex: 1, minWidth: 0, padding: 12 }}>
      <T style={{ color: colors.muted, fontSize: 14 }}>{label}</T>
      <T fig style={{ fontFamily: fonts.figBold, fontSize: 18 }}>{value}</T>
      {sub ? <T style={{ color: colors.muted, fontSize: 14 }}>{sub}</T> : null}
    </Card>
  );
}

export function Pair({ children }: { children: ReactNode }) {
  return <View style={{ flexDirection: 'row', gap: 10, alignItems: 'stretch' }}>{children}</View>;
}

export function Payments({ plan, draft, currency }: { plan?: Plan; draft?: PaymentDraft; currency?: string }) {
  const { lang } = usePrefs();
  const date = (value?: string | null) => value ? formatDay(value, lang) : '—';
  const bps = draft?.exactAdvanceMinor != null ? plan?.bps : draft?.bps ?? plan?.bps;
  const upfront = draft?.advanceDate || plan?.advanceDate;
  const remaining = draft?.remainingDate || plan?.remainingDate;
  return (
    <Pair>
      <Metric label="Upfront payment" value={formatMoney(plan?.advance, currency)}
        sub={bps === 0 ? 'No upfront payment' : [bps != null ? (bps / 100) + '%' : null, upfront ? 'by ' + date(upfront) : null].filter(Boolean).join(' · ')} />
      <Metric label="Remaining payment" value={formatMoney(plan?.remaining, currency)}
        sub={[bps != null ? (10000 - bps) / 100 + '%' : null, remaining ? 'by ' + date(remaining) : null].filter(Boolean).join(' · ')} />
    </Pair>
  );
}

export function PercentageControl({ bps, baseline, recommended, maxBps, amountOnly, onChange, onReset }: {
  bps: number; baseline: number; recommended: boolean; maxBps?: number | null;
  amountOnly?: boolean;
  onChange: (bps: number) => void; onReset: () => void;
}) {
  const { colors } = usePrefs();
  const [typing, setTyping] = useState<string>();
  const width = useRef(1);
  const origin = useRef({ x: 0, y: 0, offset: 0 });
  const pct = bps / 100;
  const update = (value: number) => onChange(Math.max(0, Math.min(100, value)) * 100);
  const seek = (x: number) => update(Math.round((x - 14) * 100 / Math.max(1, width.current - 28)));
  const changed = bps !== baseline;

  return (
    <View style={{ gap: 8 }}>
      <View style={{ flexDirection: 'row', justifyContent: 'center', alignItems: 'center', gap: 10 }}>
        <Pressable accessibilityRole="button" accessibilityLabel="Decrease upfront percentage" disabled={bps <= 0}
          onPress={() => update(Math.ceil(pct) - 1)} style={{ width: 48, height: 48, borderRadius: 24, alignItems: 'center', justifyContent: 'center', borderWidth: 1, borderColor: colors.line }}>
          <T style={{ fontSize: 24 }}>−</T>
        </Pressable>
        <View style={{ flexDirection: 'row', alignItems: 'baseline', minWidth: 105, maxWidth: '48%', justifyContent: 'center', borderBottomWidth: 2, borderColor: colors.line }}>
          <TextInput accessibilityLabel="Upfront percentage" keyboardType="numeric" selectTextOnFocus maxLength={3}
            value={typing ?? (amountOnly ? '' : String(pct))} placeholder="—" onFocus={() => setTyping(amountOnly ? '' : String(pct))}
            onChangeText={(value) => {
              const digits = asciiDigits(value).replace(/[^0-9]/g, '').slice(0, 3);
              setTyping(digits ? String(Math.min(100, Number(digits))) : '');
              if (digits) update(Number(digits));
            }} onBlur={() => setTyping(undefined)}
            style={{ minWidth: 68, flexShrink: 1, textAlign: 'right', color: colors.ink, fontFamily: fonts.figBold, fontSize: 42, padding: 0 }} />
          <T fig style={{ fontSize: 26 }}>%</T>
        </View>
        <Pressable accessibilityRole="button" accessibilityLabel="Increase upfront percentage" disabled={bps >= 10000}
          onPress={() => update(Math.floor(pct) + 1)} style={{ width: 48, height: 48, borderRadius: 24, alignItems: 'center', justifyContent: 'center', borderWidth: 1, borderColor: colors.line }}>
          <T style={{ fontSize: 24 }}>+</T>
        </Pressable>
      </View>
      <T style={{ textAlign: 'center', color: colors.muted }}>of the order value, paid upfront</T>
      <View style={{ alignItems: 'center' }}>
        <Pill tone={!changed && recommended ? 'good' : 'neutral'}>{changed ? 'Your choice' : recommended ? 'Recommended' : 'Current terms'}</Pill>
        {changed ? <Button variant="outline" label={recommended ? 'Reset to recommended' : 'Reset to current'} onPress={onReset} /> : null}
      </View>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
        <T>0%</T>{maxBps != null ? <T>Your limit {maxBps / 100}%</T> : null}<T>100%</T>
      </View>
      <View onLayout={(event) => { width.current = event.nativeEvent.layout.width; }}
        onTouchStart={({ nativeEvent: event }) => { origin.current = { x: event.pageX, y: event.pageY, offset: event.locationX }; }}
        onMoveShouldSetResponderCapture={({ nativeEvent: event }) => {
          const dx = Math.abs(event.pageX - origin.current.x);
          return dx > 5 && dx > Math.abs(event.pageY - origin.current.y);
        }}
        onResponderMove={({ nativeEvent: event }) => seek(origin.current.offset + event.pageX - origin.current.x)}>
        <Pressable accessibilityRole="adjustable" accessibilityLabel="Upfront payment slider"
          accessibilityValue={{ min: 0, max: 100, now: amountOnly ? undefined : pct, text: amountOnly ? 'Choose a percentage' : pct + '% upfront' }}
          accessibilityActions={[{ name: 'increment' }, { name: 'decrement' }]}
          onAccessibilityAction={(event) => update(event.nativeEvent.actionName === 'increment' ? Math.floor(pct) + 1 : Math.ceil(pct) - 1)}
          onKeyDown={(event) => {
            const { key } = event as typeof event & { key?: string };
            if (key === 'ArrowRight' || key === 'ArrowUp') { event.preventDefault(); update(Math.floor(pct) + 1); }
            if (key === 'ArrowLeft' || key === 'ArrowDown') { event.preventDefault(); update(Math.ceil(pct) - 1); }
          }}
          onPress={(event) => seek(event.nativeEvent.locationX)}
          style={{ height: 44, justifyContent: 'center' }}>
          <View pointerEvents="none" style={{ height: 8, marginHorizontal: 14, borderRadius: 4, backgroundColor: colors.trackBg }}>
            <View style={{ height: 8, borderRadius: 4, backgroundColor: colors.accent, width: pct + '%' as `${number}%` }} />
            {maxBps != null ? <View style={{ position: 'absolute', top: -7, width: 2, height: 7, backgroundColor: colors.muted, left: maxBps / 100 + '%' as `${number}%` }} /> : null}
            {changed ? <View style={{ position: 'absolute', bottom: -7, width: 2, height: 7, backgroundColor: colors.green, left: baseline / 100 + '%' as `${number}%` }} /> : null}
            {!amountOnly ? <View style={{ position: 'absolute', left: pct + '%' as `${number}%`, marginLeft: -14, top: -10, width: 28, height: 28, borderRadius: 14, borderWidth: 2, borderColor: colors.accent, backgroundColor: colors.surface }} /> : null}
          </View>
        </Pressable>
      </View>
      {changed && recommended ? <Button variant="outline" label={'Recommended ' + baseline / 100 + '%'} onPress={onReset} /> : null}
    </View>
  );
}

export function DateSheet({ draft, onCancel, onSave }: { draft: PaymentDraft; onCancel: () => void; onSave: (value: PaymentDraft) => void }) {
  const [advanceDate, setAdvanceDate] = useState(draft.advanceDate);
  const [remainingDate, setRemainingDate] = useState(draft.remainingDate);
  const [submitted, submit] = useState(false);
  const advanceEnabled = draft.bps !== 0 || Boolean(draft.exactAdvanceMinor && draft.exactAdvanceMinor !== '0');
  const error = (!(draft.bps === 10000 && !remainingDate) && !validDate(remainingDate)) || (advanceEnabled && !validDate(advanceDate))
    ? 'Please choose valid payment dates.' : advanceEnabled && remainingDate < advanceDate
      && remainingDate ? "The remaining payment can't be before the upfront payment." : null;
  return (
    <Sheet open onClose={onCancel} title="Payment dates" closeLabel="Cancel">
      <T>When should your customer pay? Changing a date means OrderFit checks your plan again.</T>
      <Field label="Upfront payment date" placeholder="YYYY-MM-DD" editable={advanceEnabled} value={advanceDate} onChangeText={(value) => setAdvanceDate(asciiDigits(value))} />
      <Field label="Remaining payment date" placeholder="YYYY-MM-DD" value={remainingDate} onChangeText={(value) => setRemainingDate(asciiDigits(value))} />
      {submitted && error ? <View accessibilityRole="alert"><T>{error}</T></View> : null}
      <Button label="Save dates" onPress={() => { submit(true); if (!error) onSave({ ...draft, advanceDate, remainingDate }); }} />
    </Sheet>
  );
}

export function PlanResultCard({ plan, checking, error, retry, currency, verdict }: {
  plan?: Plan; checking: boolean; error: boolean; retry: () => void; currency?: string; verdict: DecisionVerdict;
}) {
  return (
    <View accessibilityLiveRegion="polite" aria-busy={checking}>
      {checking ? <Card style={{ minHeight: 120, gap: 12 }}><ActivityIndicator /><T>Checking your payment plan…</T></Card>
        : error ? <Card style={{ gap: 8 }}><Heading title="We couldn't check this plan." /><Button variant="outline" label="Try again" onPress={retry} /></Card>
          : plan ? <Assessment plan={plan} verdict={verdict} currency={currency} result /> : null}
    </View>
  );
}
