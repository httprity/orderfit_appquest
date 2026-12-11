import { useMutation } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { View } from 'react-native';

import { AskComposer, AskMessage, AskSuggestions } from '@/components/AskChat';
import { Banner, Button, Card, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { askConfirmedOrder, type AskQuestion, type AskResponse } from '@/lib/api/ask';
import type { MobileOrderReviewView } from '@/lib/api/orderfit';
import { usePrefs } from '@/lib/i18n';

type Turn = { question: string; result?: AskResponse; error?: string };

export function ConfirmedOrderAsk({ businessId, review, onRefresh, initiallyOpen = false }: {
  initiallyOpen?: boolean;
  businessId: string;
  review: MobileOrderReviewView;
  onRefresh: () => void;
}) {
  const { lang, t, colors } = usePrefs();
  const msg = (en: string, bn: string) => lang === 'bn' ? bn : en;
  const [open, setOpen] = useState(initiallyOpen);
  const [question, setQuestion] = useState('');
  const [turns, setTurns] = useState<Turn[]>([]);
  const [context, setContext] = useState<Pick<AskResponse, 'pending' | 'saved_input_hash' | 'options' | 'error'> | null>(null);
  const inFlight = useRef(false);
  const ask = useMutation({
    mutationFn: (input: AskQuestion) => askConfirmedOrder(businessId, review, input),
  });
  const stale = context?.error?.code === 'STALE_CONTEXT' || context?.error?.code === 'WRONG_ORDER';
  const sources = {
    template: msg('Template interpretation', 'নির্ধারিত নিয়মে ব্যাখ্যা'),
    live: msg('Live model interpretation', 'লাইভ মডেলের ব্যাখ্যা'),
    recorded: msg('Recorded model interpretation', 'রেকর্ড করা মডেলের ব্যাখ্যা'),
    mock: msg('Test model interpretation', 'পরীক্ষামূলক মডেলের ব্যাখ্যা'),
  };

  function clear() {
    setQuestion('');
    setTurns([]);
    setContext(null);
    ask.reset();
  }

  function submit(text: string) {
    const trimmed = text.trim();
    if (!trimmed || inFlight.current || stale) return;
    inFlight.current = true;
    setQuestion('');
    setTurns((current) => [...current, { question: trimmed }]);
    ask.mutate({
      question: trimmed,
      pending: context?.pending ?? undefined,
      savedInputHash: context?.saved_input_hash ?? undefined,
      replyLanguage: lang,
    }, {
      onSuccess: (result) => {
        setContext(result);
        setTurns((current) => current.map((turn, index) => index === current.length - 1 ? { ...turn, result } : turn));
      },
      onError: (error) => {
        setQuestion(trimmed);
        setTurns((current) => current.map((turn, index) => index === current.length - 1 ? { ...turn, error: error.message } : turn));
      },
      onSettled: () => { inFlight.current = false; },
    });
  }

  return (
    <Card style={{ padding: 0, overflow: 'hidden' }}>
      <View style={{ padding: 14 }}>
        <Button variant="outline" label={open ? msg('Close Ask', 'প্রশ্ন বন্ধ করুন') : msg('Ask OrderFit', 'অর্ডারফিটকে জিজ্ঞেস করুন')}
          onPress={() => setOpen(!open)} />
      </View>
      {open ? (
        <>
          <View style={{ paddingHorizontal: 14, paddingBottom: 14, gap: 14 }}>
            <AskMessage from="assistant">
              <T style={{ fontSize: 15 }}>{msg('Ask how a change to these confirmed terms could affect your cash.', 'নিশ্চিত শর্ত বদলালে নগদ টাকার ওপর কী প্রভাব পড়বে তা জিজ্ঞেস করুন।')}</T>
            </AskMessage>
            {turns.map((turn, index) => (
              <View key={index} style={{ gap: 14 }} accessibilityLiveRegion="polite">
                <AskMessage from="user"><T style={{ fontSize: 15 }}>{turn.question}</T></AskMessage>
                {turn.error ? <AskMessage from="assistant"><T>{turn.error}</T></AskMessage> : null}
                {turn.result ? (
                  <AskMessage from="assistant">
                    {turn.result.error ? <T>{turn.result.error.message}</T> : null}
                    {turn.result.clarification ? <T>{turn.result.clarification}</T> : null}
                    {turn.result.changes.map((change, i) => <T key={i}>{change.text}</T>)}
                    {turn.result.answer.map((line, i) => <T key={i}>{line}</T>)}
                    {[...turn.result.notices, ...turn.result.warnings].map((notice, i) => (
                      <Banner key={`${notice.code}:${i}`} tone="soft">{notice.message}</Banner>
                    ))}
                    <T style={{ color: colors.muted, fontSize: 12, fontFamily: fonts.textSemi }}>{sources[turn.result.provenance.interpretation]}</T>
                    {turn.result.provenance.fallback_code ? <T>{msg('Model unavailable. Used template interpretation.', 'মডেল ব্যবহার করা যায়নি। নির্ধারিত নিয়মে ব্যাখ্যা করা হয়েছে।')}</T> : null}
                    <T style={{ color: colors.muted, fontSize: 12 }}>{turn.result.advisory}</T>
                  </AskMessage>
                ) : null}
              </View>
            ))}
            {ask.isPending ? <View accessibilityLiveRegion="polite"><T style={{ color: colors.muted }}>{msg('Thinking…', 'ভাবছি…')}</T></View> : null}
            {!stale && context?.options.length ? <AskSuggestions items={context.options} onSelect={submit} disabled={ask.isPending} /> : null}
            {!stale && !turns.length ? <AskSuggestions items={[msg('What if my customer pays 10% upfront?', 'গ্রাহক ১০% অগ্রিম দিলে কী হবে?')]} onSelect={submit} disabled={ask.isPending} /> : null}
            {stale ? <Button variant="outline" label={t('cashSettingsReload')} onPress={() => { clear(); onRefresh(); }} /> : null}
            {context?.pending && !stale ? <Button variant="outline" label={msg('Start over', 'আবার শুরু করুন')} disabled={ask.isPending} onPress={clear} /> : null}
          </View>
          {!stale ? <AskComposer value={question} onChange={setQuestion} onSend={() => submit(question)} busy={ask.isPending} /> : null}
        </>
      ) : null}
    </Card>
  );
}
