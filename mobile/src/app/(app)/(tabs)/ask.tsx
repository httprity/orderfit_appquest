import { useLocalSearchParams, useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, View, type ScrollViewInstance } from 'react-native';

import { AskComposer, AskMessage, AskSuggestions } from '@/components/AskChat';
import { OrderRegister } from '@/components/StandaloneOrders';
import { Empty, Heading, List, Pill, QueryBoundary, Row, Screen, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { useBusinessId, useDeals } from '@/lib/api/hooks';
import { useCustomerNames } from '@/lib/api/names';
import type { DealView } from '@/lib/api/screen-types';
import { config } from '@/lib/config';
import { formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
import { dealStatus } from '@/lib/status';

export default function AskScreen() {
  const { t, lang } = usePrefs();
  const router = useRouter();
  return (
    <Screen title={t('askOrderFit')} scroll={false}>
      {config.dataMode === 'mock' ? <DemoOrders /> : (
        <ScrollView contentContainerStyle={{ padding: 18, gap: 16 }} keyboardShouldPersistTaps="handled">
          <Heading title={lang === 'bn' ? 'একটি অর্ডার বেছে নিন' : 'Choose an order'}
            subtitle={lang === 'bn' ? 'নিশ্চিত শর্ত বদলালে নগদ টাকার ওপর কী প্রভাব পড়বে তা জিজ্ঞেস করুন।' : 'Ask how a change to confirmed terms would affect your cash.'} />
          <OrderRegister onSelect={(id) => router.push({ pathname: '/deals/[id]/workflow', params: { id, focus: 'ask' } })} />
        </ScrollView>
      )}
    </Screen>
  );
}

function DemoOrders() {
  const { t, lang } = usePrefs();
  const businessId = useBusinessId();
  const orders = useDeals();
  const names = useCustomerNames();
  const { order } = useLocalSearchParams<{ order?: string }>();
  const router = useRouter();
  return (
    <QueryBoundary q={orders}>{({ items }) => {
      const selected = items.find((item) => item.id === order);
      if (selected) return (
        <DemoConversation key={businessId + ':' + selected.id} deal={selected}
          customer={names[selected.inputs.customer_id ?? '']}
          onChangeOrder={() => router.setParams({ order: '' })} />
      );
      return (
        <ScrollView contentContainerStyle={{ padding: 18, gap: 16 }} keyboardShouldPersistTaps="handled">
          <Heading title={lang === 'bn' ? 'একটি অর্ডার বেছে নিন' : 'Choose an order'}
            subtitle={lang === 'bn' ? 'একটি নমুনা অর্ডার নিয়ে প্রশ্ন করুন।' : 'Choose a sample order to start a conversation.'} />
          <Pill tone="neutral">{t('demoData')}</Pill>
          {items.length ? <List>{items.map((item) => <Row key={item.id} icon="receipt" title={item.public_ref}
            sub={names[item.inputs.customer_id ?? '']} onPress={() => router.setParams({ order: item.id })} />)}</List>
            : <Empty title={t('emptyOrders')} />}
        </ScrollView>
      );
    }}</QueryBoundary>
  );
}

const questions = [
  { en: 'What is the order value?', bn: 'অর্ডারের মোট দাম কত?', aliases: ['order value', 'amount', 'দাম'] },
  { en: 'What is the order status?', bn: 'অর্ডারটি কোন অবস্থায় আছে?', aliases: ['order status', 'status', 'অবস্থা'] },
] as const;

function DemoConversation({ deal, customer, onChangeOrder }: { deal: DealView; customer?: string; onChangeOrder: () => void }) {
  const { lang, t, colors } = usePrefs();
  const [draft, setDraft] = useState('');
  const [turns, setTurns] = useState<{ question: string; answer: string }[]>([]);
  const scroll = useRef<ScrollViewInstance>(null);

  function ask(input: string) {
    const question = input.trim();
    if (!question) return;
    const normalize = (text: string) => text.trim().toLowerCase().replace(/[?？।]+$/, '');
    const index = questions.findIndex(({ en, bn, aliases }) =>
      [en, bn, ...aliases].some((example) => normalize(example) === normalize(question)));
    const answers = [formatMoney(deal.order_value_minor, deal.currency), t(dealStatus(deal.status).key)];
    const answer = answers[index] ?? (lang === 'bn' ? 'ডেমোতে নিচের দুটি প্রশ্নের উত্তর পাওয়া যায়।' : 'In this demo, I can answer the two suggested questions.');
    setTurns((current) => [...current, { question, answer }]);
    setDraft('');
  }

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
      <View style={{ paddingHorizontal: 18, paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: colors.lineSoft, flexDirection: 'row', alignItems: 'center', gap: 12 }}>
        <View style={{ flex: 1 }}>
          <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{[deal.public_ref, customer].filter(Boolean).join(' · ')}</T>
          <T style={{ color: colors.muted, fontSize: 12 }}>{t('demoData')}</T>
        </View>
        <Pressable accessibilityRole="button" onPress={onChangeOrder} style={{ minHeight: 44, justifyContent: 'center', paddingHorizontal: 8 }}>
          <T style={{ color: colors.accentInk, fontFamily: fonts.textBold }}>{lang === 'bn' ? 'বদলান' : 'Change'}</T>
        </Pressable>
      </View>
      <ScrollView ref={scroll} onContentSizeChange={() => scroll.current?.scrollToEnd({ animated: false })} showsVerticalScrollIndicator={false}
        contentContainerStyle={{ padding: 18, gap: 14, flexGrow: 1 }} keyboardShouldPersistTaps="handled">
        <AskMessage from="assistant">
          <T style={{ fontSize: 15, lineHeight: 22 }}>{lang === 'bn'
            ? 'নমুনা অর্ডারের সংরক্ষিত দাম বা বর্তমান অবস্থা জানতে আমাকে প্রশ্ন করুন।'
            : 'Ask me about the saved value or current status of this sample order.'}</T>
        </AskMessage>
        {turns.map((turn, index) => (
          <View key={index} style={{ gap: 14 }} accessibilityLiveRegion="polite">
            <AskMessage from="user"><T style={{ fontSize: 15 }}>{turn.question}</T></AskMessage>
            <AskMessage from="assistant"><T style={{ fontSize: 15 }}>{turn.answer}</T></AskMessage>
          </View>
        ))}
        <AskSuggestions items={questions.map((item) => item[lang])} onSelect={ask} />
      </ScrollView>
      <AskComposer value={draft} onChange={setDraft} onSend={() => ask(draft)} />
    </KeyboardAvoidingView>
  );
}
