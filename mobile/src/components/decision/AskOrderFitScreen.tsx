import { useMutation } from '@tanstack/react-query';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ActivityIndicator, Animated, Easing, KeyboardAvoidingView, Platform, Pressable, ScrollView, Text, TextInput, View, type ScrollViewInstance } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { useConsultAction } from '@/components/ConsultButton';
import { fonts } from '@/constants/theme';
import { askConfirmedOrder, type AskQuestion } from '@/lib/api/ask';
import { previewMockPaymentPlan } from '@/lib/api/hooks';
import type { MobileOrderReviewView } from '@/lib/api/orderfit';
import type { DealView, EvaluationResultV1 } from '@/lib/api/screen-types';
import { asciiDigits, formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
import { engineText, useTx, type Tx } from '@/lib/decision-text';
import { chatScope, type DecisionVerdict, type PaymentDraft } from '@/lib/order-decision';
import { useReducedMotion } from '@/lib/use-reduced-motion';
import type { Plan } from './DecisionControls';
import { useDecisionState, type MockTurn } from './DecisionState';
import { Body, ChipButton, DIcon, DScreen, Meta, PageTitle, useD, useLocalDigits, usePad } from './kit';

type Tone = 'safe' | 'adjust' | 'risk';
const verdictLabel = (tone: Tone, tx: Tx) => tx(tone === 'safe' ? 'Safe' : tone === 'adjust' ? 'Needs changes' : 'Risky');
const suggestions = (verdict: DecisionVerdict, tx: Tx) => [
  tx(verdict === 'risk' ? 'What if my customer pays 50% upfront?' : 'What if my customer pays only 10% upfront?'),
  tx('What if my supplier charges 5% more?'),
];

/* ---------- shared chat presentation (§6.13) ---------- */
function ContextStrip({ customer, value, draft, current }: { customer: string; value: string; draft?: PaymentDraft; current?: number | null }) {
  const D = useD();
  const tx = useTx();
  return (
    <View style={{ marginTop: 4, paddingVertical: 12, paddingHorizontal: 14, borderRadius: 16, backgroundColor: D.surface2 }}>
      <Text style={{ color: D.text2, fontFamily: fonts.text, fontSize: 14, lineHeight: 20 }}>
        {tx('About')} <Text style={{ color: D.text, fontFamily: fonts.textBold }}>{customer}</Text> · {tx('{amount} order.', { amount: value })}
      </Text>
      <Text style={{ color: D.text2, fontFamily: fonts.text, fontSize: 14, lineHeight: 20 }}>
        {/* Ask answers from the saved order context only; an unsaved plan is never sent. */}
        {[current != null ? tx('Answers use your saved terms ({pct} upfront).', { pct: current / 100 + '%' }) : tx('Answers use your saved terms.'),
          draft ? tx('Your unsaved plan is kept for when you go back.') : null].filter(Boolean).join(' ')}
      </Text>
    </View>
  );
}

function Intro({ suggestions, onPick, disabled }: { suggestions: readonly string[]; onPick: (text: string) => void; disabled: boolean }) {
  const D = useD();
  const tx = useTx();
  return (
    <View style={{ marginTop: 20 }}>
      <PageTitle header>{tx("Let's make this order work.")}</PageTitle>
      <Body style={{ marginTop: 4, color: D.text2 }}>{tx('Ask what would happen if something changes.')}</Body>
      <View style={{ marginTop: 16, gap: 8 }}>
        {suggestions.map((text) => (
          <Pressable key={text} accessibilityRole="button" disabled={disabled} onPress={() => onPick(text)}
            style={({ pressed }) => ({ minHeight: 52, paddingVertical: 12, paddingHorizontal: 16, borderRadius: 16, borderWidth: 1, borderColor: D.borderStrong,
              backgroundColor: pressed ? D.surface2 : D.surface, justifyContent: 'center', opacity: disabled ? 0.6 : 1 })}>
            <Text style={{ color: D.text, fontFamily: fonts.textMedium, fontSize: 16, lineHeight: 22 }}>{text}</Text>
          </Pressable>
        ))}
      </View>
      <Meta style={{ marginTop: 12 }}>{tx('Answers are advice only. Nothing here changes your order.')}</Meta>
    </View>
  );
}

function UserBubble({ children }: { children: ReactNode }) {
  const D = useD();
  const tx = useTx();
  return (
    <View accessibilityLabel={tx('Your question')} style={{ alignSelf: 'flex-end', maxWidth: '85%', paddingVertical: 10, paddingHorizontal: 14, backgroundColor: D.brandTint,
      borderWidth: 1, borderColor: D.brandTintBorder, borderTopLeftRadius: 18, borderTopRightRadius: 18, borderBottomRightRadius: 6, borderBottomLeftRadius: 18 }}>
      <Text style={{ color: D.text, fontFamily: fonts.text, fontSize: 16, lineHeight: 22 }}>{children}</Text>
    </View>
  );
}

function Provenance({ live, label }: { live: boolean; label: string }) {
  const D = useD();
  return (
    <View style={{ alignSelf: 'flex-start', height: 24, paddingHorizontal: 8, borderRadius: 999, flexDirection: 'row', alignItems: 'center', gap: 6,
      backgroundColor: live ? D.brandTint : D.surface2 }}>
      <View style={{ width: 6, height: 6, borderRadius: 3, backgroundColor: live ? D.brandInk : D.text2 }} />
      <Text style={{ color: live ? D.brandInk : D.text2, fontFamily: fonts.textSemi, fontSize: 13 }}>{label}</Text>
    </View>
  );
}

function Comparison({ rows, label }: { rows: NonNullable<MockTurn['compare']>['rows']; label?: string }) {
  const D = useD();
  const tx = useTx();
  const cell = (text: string, opts: { head?: boolean; tone?: Tone; flex: number; right?: boolean }) => (
    <Text style={{ flex: opts.flex, minWidth: 0, color: opts.tone ? D[opts.tone].ink : opts.head ? D.text2 : D.text,
      fontFamily: opts.head || opts.tone ? fonts.textSemi : fonts.text, fontSize: 14, lineHeight: 20 }}>{text}</Text>
  );
  return (
    <View style={{ borderRadius: 16, borderWidth: 1, borderColor: D.border, backgroundColor: D.surface, overflow: 'hidden' }}>
      <View style={{ flexDirection: 'row', gap: 8, paddingVertical: 10, paddingHorizontal: 12, backgroundColor: D.surface2 }}>
        {cell('', { head: true, flex: 1.15 })}{cell(tx('Original'), { head: true, flex: 1 })}{cell(label ?? tx('What-if'), { head: true, flex: 1 })}
      </View>
      {rows.map((row) => (
        <View key={row.label} style={{ flexDirection: 'row', gap: 8, paddingVertical: 10, paddingHorizontal: 12, borderTopWidth: 1, borderTopColor: D.border }}>
          {cell(row.label, { head: true, flex: 1.15 })}
          {cell(row.original, { flex: 1, tone: row.originalTone })}
          {cell(row.whatIf, { flex: 1, tone: row.tone })}
        </View>
      ))}
    </View>
  );
}

function Unchanged() {
  const D = useD();
  const tx = useTx();
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
      <DIcon name="check" size={18} color={D.safe.dot} stroke={2.6} />
      <Text style={{ color: D.text, fontFamily: fonts.textSemi, fontSize: 15 }}>{tx("Your original order hasn't changed.")}</Text>
    </View>
  );
}

/** Exported for scripts/check-ask-typing.mjs. */
export function Typing() {
  const D = useD();
  const tx = useTx();
  const [phase] = useState(() => new Animated.Value(0));
  const reduce = useReducedMotion();
  useEffect(() => {
    if (reduce) return;
    const loop = Animated.loop(Animated.timing(phase, { toValue: 1, duration: 1000, easing: Easing.linear, useNativeDriver: Platform.OS !== 'web', isInteraction: false }));
    loop.start();
    return () => loop.stop();
  }, [phase, reduce]);
  return (
    <View accessible accessibilityLabel={tx('OrderFit is answering')} accessibilityLiveRegion="polite" style={{ flexDirection: 'row', gap: 6, paddingVertical: 6 }}>
      {[0, 1, 2].map((i) => (
        <Animated.View key={i} style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: D.text3,
          opacity: reduce ? 0.6 : phase.interpolate({ inputRange: [0, 0.33, 0.66, 1], outputRange: [0, 1, 2, 3].map((k) => (k === i || k === i + 1) ? 1 : 0.3) }) }} />
      ))}
    </View>
  );
}

function Composer({ value, onChange, onSend, busy, disabled }: { value: string; onChange: (v: string) => void; onSend: () => void; busy: boolean; disabled?: boolean }) {
  const D = useD();
  const tx = useTx();
  const [focus, setFocus] = useState(false);
  const can = !!value.trim() && !busy && !disabled;
  return (
    <View style={{ flexDirection: 'row', gap: 8 }}>
      <TextInput accessibilityLabel={tx('Ask a what-if question')} placeholder={tx('Ask a what-if question')} placeholderTextColor={D.text3} value={value}
        onChangeText={onChange} onSubmitEditing={onSend} editable={!busy && !disabled} maxLength={1000} returnKeyType="send"
        onFocus={() => setFocus(true)} onBlur={() => setFocus(false)}
        style={{ flex: 1, height: 48, paddingHorizontal: 14, borderRadius: 14, borderWidth: 1, borderColor: focus ? D.brandStrong : D.borderStrong,
          backgroundColor: busy || disabled ? D.disabledBg : D.surface, color: D.text, fontFamily: fonts.text, fontSize: 16,
          boxShadow: focus ? `0 0 0 3px ${D.focusRing}` : undefined }} />
      <Pressable accessibilityRole="button" accessibilityLabel={tx('Send question')} accessibilityState={{ disabled: !can, busy }} disabled={!can} onPress={onSend}
        style={({ pressed }) => ({ width: 48, height: 48, borderRadius: 14, alignItems: 'center', justifyContent: 'center',
          backgroundColor: !can ? D.disabledBg : pressed ? D.brandPressed : D.brandStrong })}>
        {busy ? <ActivityIndicator color={D.disabledText} /> : <DIcon name="send" size={22} color={can ? D.onBrand : D.disabledText} />}
      </Pressable>
    </View>
  );
}

function ChatScreen({ customer, header, children, composer }: { customer: string; header: ReactNode; children: ReactNode; composer: ReactNode }) {
  const D = useD();
  const tx = useTx();
  const pad = usePad();
  const insets = useSafeAreaInsets();
  const scroll = useRef<ScrollViewInstance>(null);
  return (
    <DScreen title={tx('Ask OrderFit')} subtitle={customer} scroll={false}>
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
        <ScrollView ref={scroll} onContentSizeChange={() => scroll.current?.scrollToEnd({ animated: false })} keyboardShouldPersistTaps="handled"
          contentContainerStyle={{ paddingTop: 8, paddingHorizontal: pad, paddingBottom: 32 }}>
          {header}
          <View accessibilityLiveRegion="polite" style={{ marginTop: 24, gap: 16 }}>{children}</View>
        </ScrollView>
        <View style={{ paddingTop: 12, paddingHorizontal: pad, paddingBottom: 12 + insets.bottom, borderTopWidth: 1, borderTopColor: D.border, backgroundColor: D.bg }}>
          {composer}
        </View>
      </KeyboardAvoidingView>
    </DScreen>
  );
}

/* ---------- D (live): the existing order-scoped assistant API ---------- */
export function AskOrderFitScreen({ review, business, customer, draft, verdict, current }: {
  review: MobileOrderReviewView; business: string; customer: string; draft?: PaymentDraft; verdict: DecisionVerdict;
  /** Saved upfront share from the stored evaluation, for the context line. */
  current?: number | null;
}) {
  const tx = useTx();
  const { lang } = usePrefs();
  const { chats, setChats } = useDecisionState();
  const consult = useConsultAction(customer);
  const scope = chatScope(business, review.order_id, JSON.stringify([
    review.confirmed_snapshot?.snapshot_id, review.input_version, review.financial_revision,
  ]));
  const transcript = chats[scope] ?? [];
  const last = transcript.at(-1)?.response;
  const [question, setQuestion] = useState('');
  const ask = useMutation({
    mutationFn: (input: AskQuestion) => askConfirmedOrder(business, review, input),
    onSuccess: (response, input) => {
      setChats((previous) => ({ ...previous, [scope]: [...(previous[scope] ?? []), { question: input.question, response }] }));
      setQuestion('');
    },
  });
  const stale = last?.error?.code === 'STALE_CONTEXT' || last?.error?.code === 'WRONG_ORDER';
  const digits = useLocalDigits();
  const money = (value?: string | null) => digits(formatMoney(value, review.order.currency));

  function submit(value: string) {
    if (!value.trim() || ask.isPending || stale) return;
    ask.mutate({
      question: value.trim(), pending: last?.pending ?? undefined,
      savedInputHash: last?.saved_input_hash ?? undefined, replyLanguage: lang,
    });
  }
  // Only the engine's own verdicts get a colour. 'review' (verdict withheld) is neither safe nor risky.
  const statusTone = (status?: string | null): Tone | undefined => status === 'safe' ? 'safe' : status === 'adjust' ? 'adjust'
    : status === 'unsafe' || status === 'not_safe' ? 'risk' : undefined;
  const statusText = (status?: string | null) => {
    const tone = statusTone(status);
    return tone ? verdictLabel(tone, tx) : status === 'review' ? tx('Needs review') : '—';
  };

  return (
    <ChatScreen customer={customer}
      header={<>
        <ContextStrip customer={customer} value={money(review.order.order_value_minor)} draft={draft} current={current} />
        <Intro disabled={ask.isPending || stale}
          suggestions={suggestions(verdict, tx)}
          onPick={submit} />
      </>}
      composer={<Composer value={question} onChange={setQuestion} onSend={() => submit(question)} busy={ask.isPending} disabled={stale} />}>
      {transcript.map(({ question: asked, response }, index) => {
        const original = response.original?.current_plan;
        const hypothetical = response.hypothetical?.current_plan;
        const interpretation = response.provenance.interpretation;
        const protectedPlan = (plan: NonNullable<typeof original>) => !plan.headline.first_shortfall_date && plan.headline.reserve_protected;
        const below = (plan: NonNullable<typeof original>) => plan.headline.first_shortfall_date
          ? tx('Yes, from {date}', { date: formatDay(plan.headline.first_shortfall_date, lang) })
          : tx(plan.headline.reserve_protected ? 'No' : 'Yes');
        const o = statusTone(response.original?.status);
        const h = statusTone(response.hypothetical?.status);
        return (
          <View key={index} style={{ gap: 10 }}>
            <UserBubble>{asked}</UserBubble>
            <Provenance live={interpretation === 'live'}
              label={tx(interpretation === 'live' ? 'AI live' : interpretation === 'template' ? 'Template' : interpretation === 'recorded' ? 'Recorded' : 'Test model')} />
            {response.error ? <Body>{response.error.message}</Body> : null}
            {response.clarification ? <Body>{response.clarification}</Body> : null}
            {response.answer.map((text, line) => <Body key={line}>{text}</Body>)}
            {original && hypothetical ? <Comparison rows={[
              { label: tx('Verdict'), original: statusText(response.original?.status), whatIf: statusText(response.hypothetical?.status), originalTone: o, tone: h },
              { label: tx('Lowest projected cash'), original: money(original.headline.lowest_cash_minor), whatIf: money(hypothetical.headline.lowest_cash_minor) },
              { label: tx('Falls below reserve'), original: below(original), whatIf: below(hypothetical),
                originalTone: protectedPlan(original) ? 'safe' : 'risk', tone: protectedPlan(hypothetical) ? 'safe' : 'risk' },
            ]} /> : null}
            {response.warnings.map((warning, line) => <Meta key={'w' + line}>{engineText(warning, tx)}</Meta>)}
            {response.notices.map((notice, line) => <Meta key={'n' + line}>{engineText(notice, tx)}</Meta>)}
            {response.advisory ? <Meta>{response.advisory}</Meta> : null}
            <Unchanged />
            {response.status === 'unsupported' && consult ? <ChipButton label={tx('Talk to a consultant')} onPress={consult} /> : null}
          </View>
        );
      })}
      {last?.options.length ? <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {last.options.map((answer) => <ChipButton key={answer} label={answer} disabled={ask.isPending || stale} onPress={() => submit(answer)} />)}
      </View> : null}
      {ask.isPending ? <Typing /> : null}
      {ask.isError ? <View style={{ gap: 8 }}>
        <Body>{tx("We couldn't get an answer. Please try again.")}</Body>
        <ChipButton label={tx('Try again')} onPress={() => submit(ask.variables?.question ?? question)} />
      </View> : null}
    </ChatScreen>
  );
}

/* ---------- D (demo data): order-scoped what-ifs answered by the demo engine ---------- */
export function MockAskOrderFitScreen({ deal, evaluation, customer, saved, draft, verdict, consult }: {
  deal: DealView; evaluation: EvaluationResultV1; customer: string; saved: Plan; draft?: PaymentDraft; verdict: DecisionVerdict; consult?: () => void;
}) {
  const tx = useTx();
  const { lang } = usePrefs();
  const { mockChats, setMockChats } = useDecisionState();
  const scope = JSON.stringify([deal.id, evaluation.id, deal.version]);
  const transcript = mockChats[scope] ?? [];
  const [question, setQuestion] = useState('');
  const [pending, setPending] = useState<string | null>(null);
  const busy = pending !== null;
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  const digits = useLocalDigits();
  const money = (value?: string | null) => digits(formatMoney(value, deal.currency));
  const below = (date?: string | null) => date ? tx('Yes, from {date}', { date: formatDay(date, lang) }) : tx('No');

  function answer(text: string): MockTurn {
    // The demo parser understands English and Bangla wording and digits; the live assistant parses on the server.
    const plain = asciiDigits(text);
    const percent = plain.match(/(\d{1,3})\s*%/);
    if (percent && /upfront|advance|pays|pay |অগ্রিম/i.test(plain) && Number(percent[1]) <= 100) {
      const bps = Number(percent[1]) * 100;
      try {
        const result = previewMockPaymentPlan(deal, evaluation, bps);
        const upfront = money(result.payments.find((line) => line.key === 'advance')?.amountMinor ?? '0');
        const tone: Tone = result.hard_feasible ? 'safe' : verdict === 'risk' ? 'risk' : 'adjust';
        return {
          question: text, kind: 'answer',
          text: tx('What-if result: customer pays {pct} upfront ({amount}).', { pct: bps / 100 + '%', amount: upfront }),
          compare: { label: tx('{pct} upfront', { pct: bps / 100 + '%' }), rows: [
            { label: tx('Verdict'), original: verdictLabel(verdict, tx), whatIf: verdictLabel(tone, tx), originalTone: verdict, tone },
            { label: tx('Lowest projected cash'), original: money(saved.lowest), whatIf: money(result.lowest_balance_minor) },
            { label: tx('Falls below reserve'), original: below(saved.firstShortfall), whatIf: below(result.first_breach_date),
              originalTone: saved.firstShortfall ? 'risk' : 'safe', tone: result.first_breach_date ? 'risk' : 'safe' },
          ] },
        };
      } catch {
        return { question: text, kind: 'unsupported', text: tx("We couldn't check that plan. This isn't a problem with your order.") };
      }
    }
    if (/supplier|cost|fabric|সরবরাহকারী|খরচ|কাপড়/i.test(plain)) return { question: text, kind: 'missing', text: tx('Missing information: supplier cost for this order.') };
    return { question: text, kind: 'unsupported', text: tx('Unsupported question. Ask about upfront payment for this order.') };
  }

  function submit(value: string) {
    const text = value.trim();
    if (!text || busy) return;
    setPending(text);
    setQuestion('');
    timer.current = setTimeout(() => {
      setMockChats((previous) => ({ ...previous, [scope]: [...(previous[scope] ?? []), answer(text)] }));
      setPending(null);
    }, 600);
  }

  return (
    <ChatScreen customer={customer}
      header={<>
        <ContextStrip customer={customer} value={money(deal.order_value_minor)} draft={draft} current={saved.bps} />
        <Intro disabled={busy}
          suggestions={suggestions(verdict, tx)}
          onPick={submit} />
      </>}
      composer={<Composer value={question} onChange={setQuestion} onSend={() => submit(question)} busy={busy} />}>
      {transcript.map((turn, index) => (
        <View key={index} style={{ gap: 10 }}>
          <UserBubble>{turn.question}</UserBubble>
          <Provenance live={false} label={tx('Template · demo data')} />
          <Body>{turn.text}</Body>
          {turn.compare ? <Comparison rows={turn.compare.rows} label={turn.compare.label} /> : null}
          {turn.kind !== 'unsupported' ? <Unchanged /> : null}
          {turn.kind === 'unsupported' && consult ? <ChipButton label={tx('Talk to a consultant')} onPress={consult} /> : null}
        </View>
      ))}
      {pending !== null ? <View style={{ gap: 10 }}><UserBubble>{pending}</UserBubble><Typing /></View> : null}
    </ChatScreen>
  );
}
