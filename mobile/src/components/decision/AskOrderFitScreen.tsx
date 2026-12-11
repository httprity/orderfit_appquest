import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { View } from 'react-native';

import { AskTypingIndicator } from '@/components/AskChat';
import { ConsultButton } from '@/components/ConsultButton';
import { Banner, Button, Card, Field, Heading, Pill, Screen, StickyBar, SummaryRow, T } from '@/components/ui';
import { askConfirmedOrder, type AskQuestion } from '@/lib/api/ask';
import type { MobileOrderReviewView } from '@/lib/api/orderfit';
import { formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
import { chatScope } from '@/lib/order-decision';
import { useDecisionState } from './DecisionState';

export function AskOrderFitScreen({ review, business, customer, draft }: {
  review: MobileOrderReviewView; business: string; customer: string; draft?: boolean;
}) {
  const { lang } = usePrefs();
  const { chats, setChats } = useDecisionState();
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

  function submit(value: string) {
    if (!value.trim() || ask.isPending || stale) return;
    ask.mutate({
      question: value.trim(), pending: last?.pending ?? undefined,
      savedInputHash: last?.saved_input_hash ?? undefined, replyLanguage: lang,
    });
  }

  return (
    <Screen title="Ask OrderFit" back bar={
      <StickyBar>
        <Field label="Ask a what-if question" placeholder="Ask a what-if question" value={question}
          maxLength={1000} editable={!ask.isPending && !stale} onChangeText={setQuestion} onSubmitEditing={() => submit(question)} />
        <Button label="Send" disabled={!question.trim() || stale} busy={ask.isPending} onPress={() => submit(question)} />
      </StickyBar>
    }>
      <Card>{<T>About {customer} · {formatMoney(review.order.order_value_minor, review.order.currency)} order.</T>}
        {draft ? <T>Your unsaved plan is kept for when you go back.</T> : null}
      </Card>
      {transcript.length === 0 ? <>
        <Heading title="Let's make this order work." />
        <T>Ask what would happen if something changes.</T>
        {['What if my customer pays only 10% upfront?', 'What if my supplier charges 5% more?'].map((text) => (
          <Button key={text} label={text} variant="outline" disabled={ask.isPending} onPress={() => submit(text)} />
        ))}
        <T>Answers are advice only. Nothing here changes your order.</T>
      </> : null}
      {transcript.map(({ question: asked, response }, index) => {
        const original = response.original?.current_plan;
        const hypothetical = response.hypothetical?.current_plan;
        const interpretation = response.provenance.interpretation;
        const below = (plan: NonNullable<typeof original>) => plan.headline.first_shortfall_date
          ? 'Yes, from ' + formatDay(plan.headline.first_shortfall_date, lang)
          : plan.headline.reserve_protected ? 'No' : 'Yes';
        return (
          <View key={index} style={{ gap: 10 }}>
            <Card tone="soft" style={{ maxWidth: '85%', alignSelf: 'flex-end' }}><T>{asked}</T></Card>
            <Pill tone={interpretation === 'live' ? 'warn' : 'neutral'}>
              {interpretation === 'live' ? 'AI live' : interpretation === 'template' ? 'Template' : interpretation === 'recorded' ? 'Recorded' : 'Test model'}
            </Pill>
            {response.error ? <Banner tone="warn">{response.error.message}</Banner> : null}
            {response.clarification ? <T>{response.clarification}</T> : null}
            {response.answer.map((text, line) => <T key={line}>{text}</T>)}
            {original && hypothetical ? (
              <Card>
                <Heading title="Original vs What-if" />
                <SummaryRow label="Verdict" value={response.original?.status + ' → ' + response.hypothetical?.status} />
                <SummaryRow label="Lowest projected cash" value={formatMoney(original.headline.lowest_cash_minor) + ' → ' + formatMoney(hypothetical.headline.lowest_cash_minor)} />
                <SummaryRow label="Falls below reserve" value={below(original) + ' → ' + below(hypothetical)} last />
              </Card>
            ) : null}
            {response.warnings.map((warning, line) => <Banner key={line} tone="warn">{warning.message}</Banner>)}
            {response.notices.map((notice, line) => <Banner key={line} tone="soft">{notice.message}</Banner>)}
            <T>{response.advisory}</T>
            <T>Your original order hasn&apos;t changed.</T>
            {response.status === 'unsupported' ? <ConsultButton snapshot={customer} /> : null}
          </View>
        );
      })}
      {last?.options.map((answer) => <Button key={answer} label={answer} variant="outline" disabled={ask.isPending || stale} onPress={() => submit(answer)} />)}
      {ask.isPending ? <AskTypingIndicator /> : null}
      {ask.isError ? <>
        <Banner tone="warn">We couldn&apos;t get an answer. Please try again.</Banner>
        <Button variant="outline" label="Try again" onPress={() => submit(ask.variables?.question ?? question)} />
      </> : null}
    </Screen>
  );
}
