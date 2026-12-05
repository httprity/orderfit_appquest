import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { View } from 'react-native';

import { Banner, Button, Card, Field, T } from '@/components/ui';
import { askConfirmedOrder, type AskQuestion } from '@/lib/api/ask';
import type { MobileOrderReviewView } from '@/lib/api/orderfit';
import { usePrefs } from '@/lib/i18n';

export function ConfirmedOrderAsk({ businessId, review, onRefresh }: {
  businessId: string;
  review: MobileOrderReviewView;
  onRefresh: () => void;
}) {
  const { lang, t } = usePrefs();
  const msg = (en: string, bn: string) => lang === 'bn' ? bn : en;
  const [open, setOpen] = useState(false);
  const [question, setQuestion] = useState('');
  const ask = useMutation({
    mutationFn: (input: AskQuestion) => askConfirmedOrder(businessId, review, input),
  });
  const result = ask.data;
  const stale = result?.error?.code === 'STALE_CONTEXT' || result?.error?.code === 'WRONG_ORDER';
  const prompt = result?.pending ?? (ask.isError ? ask.variables?.pending : undefined);
  const sources = {
    template: msg('Template interpretation', 'নির্ধারিত নিয়মে ব্যাখ্যা'),
    live: msg('Live model interpretation', 'লাইভ মডেলের ব্যাখ্যা'),
    recorded: msg('Recorded model interpretation', 'রেকর্ড করা মডেলের ব্যাখ্যা'),
    mock: msg('Test model interpretation', 'পরীক্ষামূলক মডেলের ব্যাখ্যা'),
  };

  function clear() {
    setQuestion('');
    ask.reset();
  }

  function submit(text: string) {
    const trimmed = text.trim();
    if (!trimmed || ask.isPending || stale) return;
    setQuestion(trimmed);
    ask.mutate({
      question: trimmed,
      pending: prompt ?? undefined,
      savedInputHash: result?.saved_input_hash ?? ask.variables?.savedInputHash,
      replyLanguage: lang,
    }, {
      onSuccess: () => setQuestion(''),
    });
  }

  return (
    <Card>
      <Button variant="outline" label={open ? msg('Close Ask', 'প্রশ্ন বন্ধ করুন') : msg('Ask OrderFit', 'অর্ডারফিটকে জিজ্ঞেস করুন')}
        onPress={() => { clear(); setOpen(!open); }} />
      {open ? (
        <>
          {result?.error ? <Banner tone="warn">{result.error.message}</Banner> : null}
          {result?.clarification ? <T>{result.clarification}</T> : null}
          {result?.options.length ? (
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
              {result.options.map((option) => (
                <Button key={option} variant="outline" label={option} onPress={() => submit(option)} />
              ))}
            </View>
          ) : null}
          {stale ? (
            <Button variant="outline" label={t('cashSettingsReload')} onPress={() => { clear(); onRefresh(); }} />
          ) : (
            <>
              <Field
                label={prompt ? msg('Your reply', 'আপনার উত্তর') : msg('Your question about this order', 'এই অর্ডার নিয়ে আপনার প্রশ্ন')}
                placeholder={msg('What if my customer pays 10% upfront?', 'গ্রাহক ১০% অগ্রিম দিলে কী হবে?')}
                value={question}
                onChangeText={setQuestion}
                maxLength={1000}
                editable={!ask.isPending}
                multiline
              />
              <Button label={prompt ? msg('Reply', 'উত্তর দিন') : msg('Ask', 'জিজ্ঞেস করুন')}
                busy={ask.isPending} disabled={!question.trim()} onPress={() => submit(question)} />
              {prompt ? <Button variant="outline" label={msg('Start over', 'আবার শুরু করুন')} onPress={clear} /> : null}
            </>
          )}
          {ask.isError ? <Banner tone="warn">{ask.error.message}</Banner> : null}
          {result?.changes.map((change) => <T key={change.kind}>{change.text}</T>)}
          {result?.answer.map((line, index) => <T key={index}>{line}</T>)}
          {[...(result?.notices ?? []), ...(result?.warnings ?? [])].map((notice, index) => (
            <Banner key={`${notice.code}:${index}`} tone="soft">{notice.message}</Banner>
          ))}
          {result && !stale ? (
            <>
              <T>{sources[result.provenance.interpretation]}</T>
              {result.provenance.fallback_code ? (
                <T>{msg('Model unavailable. Used template interpretation.', 'মডেল ব্যবহার করা যায়নি। নির্ধারিত নিয়মে ব্যাখ্যা করা হয়েছে।')}</T>
              ) : null}
              <T>{result.advisory}</T>
            </>
          ) : null}
        </>
      ) : null}
    </Card>
  );
}
