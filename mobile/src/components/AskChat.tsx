import type { ReactNode } from 'react';
import { ActivityIndicator, Pressable, TextInput, View } from 'react-native';

import { Icon } from '@/components/Icon';
import { T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { usePrefs } from '@/lib/i18n';

export function AskMessage({ children, from }: { children: ReactNode; from: 'user' | 'assistant' }) {
  const { colors, lang } = usePrefs();
  const user = from === 'user';
  return (
    <View style={{ alignItems: user ? 'flex-end' : 'flex-start', gap: 5 }}>
      {!user ? <T style={{ color: colors.muted, fontFamily: fonts.textSemi, fontSize: 12 }}>OrderFit</T> : null}
      <View accessibilityLabel={user ? (lang === 'bn' ? 'আপনার বার্তা' : 'Your message') : undefined}
        style={{
          maxWidth: '92%', paddingHorizontal: 15, paddingVertical: 12, gap: 8,
          backgroundColor: user ? colors.accentSoft : colors.surface,
          borderWidth: 1, borderColor: user ? colors.accentSoft : colors.lineSoft,
          borderRadius: 18, borderBottomRightRadius: user ? 5 : 18, borderBottomLeftRadius: user ? 18 : 5,
        }}>
        {children}
      </View>
    </View>
  );
}

export function AskSuggestions({ items, onSelect, disabled = false }: {
  items: string[];
  onSelect: (value: string) => void;
  disabled?: boolean;
}) {
  const { colors } = usePrefs();
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
      {items.map((item) => (
        <Pressable key={item} accessibilityRole="button" disabled={disabled}
          accessibilityState={{ disabled }}
          onPress={() => onSelect(item)}
          style={({ pressed }) => ({
            minHeight: 44, justifyContent: 'center', paddingHorizontal: 13, paddingVertical: 8,
            borderRadius: 16, borderWidth: 1, borderColor: colors.line,
            backgroundColor: colors.surface, opacity: disabled ? 0.6 : pressed ? 0.75 : 1,
          })}>
          <T style={{ color: colors.accentInk, fontFamily: fonts.textSemi }}>{item}</T>
        </Pressable>
      ))}
    </View>
  );
}

export function AskComposer({ value, onChange, onSend, busy = false, disabled = false }: {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  busy?: boolean;
  disabled?: boolean;
}) {
  const { colors, lang } = usePrefs();
  const canSend = !!value.trim() && !busy && !disabled;
  const label = lang === 'bn' ? 'আপনার প্রশ্ন লিখুন' : 'Type your question';
  return (
    <View style={{ backgroundColor: colors.topbar, borderTopColor: colors.lineSoft, borderTopWidth: 1, paddingHorizontal: 16, paddingTop: 12, paddingBottom: 10, gap: 6 }}>
      <View style={{ flexDirection: 'row', alignItems: 'flex-end', gap: 8 }}>
        <TextInput
          accessibilityLabel={label}
          placeholder={label}
          placeholderTextColor={colors.muted}
          value={value}
          onChangeText={onChange}
          editable={!busy && !disabled}
          multiline
          maxLength={1000}
          style={{
            flex: 1, minHeight: 48, maxHeight: 120, paddingHorizontal: 14, paddingVertical: 11,
            borderRadius: 17, borderWidth: 1, borderColor: colors.inputBorder,
            backgroundColor: colors.surface, color: colors.ink, fontFamily: fonts.text, fontSize: 16,
          }}
        />
        <Pressable accessibilityRole="button" accessibilityLabel={lang === 'bn' ? 'প্রশ্ন পাঠান' : 'Send question'}
          accessibilityState={{ disabled: !canSend, busy }} disabled={!canSend} onPress={onSend}
          style={({ pressed }) => ({
            width: 48, height: 48, borderRadius: 16, justifyContent: 'center', alignItems: 'center',
            backgroundColor: canSend ? colors.accent : colors.disabled, opacity: pressed ? 0.75 : 1,
          })}>
          {busy ? <ActivityIndicator color={colors.muted} /> : <Icon name="send" size={20} color={canSend ? colors.onAccent : colors.muted} />}
        </Pressable>
      </View>
      <T style={{ color: colors.muted, fontSize: 12 }}>
        {lang === 'bn' ? 'কথোপকথন শুধু এই সেশনে থাকে।' : 'Conversation stays on this screen for this session.'}
      </T>
    </View>
  );
}
