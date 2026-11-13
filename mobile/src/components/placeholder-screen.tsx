import type { ReactNode } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';

import { ThemedText } from '@/components/themed-text';
import { ThemedView } from '@/components/themed-view';
import { Spacing } from '@/constants/theme';
import { config } from '@/lib/config';

type Props = {
  title: string;
  /** One line: what this screen is for in the OrderFit journey. */
  purpose: string;
  /** Task IDs from docs/appquest/ROLES.md that build this screen. */
  tasks: string[];
  /** Backend endpoints the screen will call (live mode). */
  endpoints?: string[];
  children?: ReactNode;
};

/** Scaffold-only screen body. Replace with the real screen when its task starts. */
export function PlaceholderScreen({ title, purpose, tasks, endpoints = [], children }: Props) {
  return (
    <ThemedView style={styles.fill}>
      <ScrollView contentInsetAdjustmentBehavior="automatic" contentContainerStyle={styles.body}>
        <ThemedText type="subtitle">{title}</ThemedText>
        <ThemedText themeColor="textSecondary">{purpose}</ThemedText>
        <View style={styles.meta}>
          <ThemedText type="smallBold">Scaffold · {config.dataMode} data</ThemedText>
          <ThemedText type="small">Tasks: {tasks.join(', ')}</ThemedText>
          {endpoints.map((e) => (
            <ThemedText key={e} type="code">
              {e}
            </ThemedText>
          ))}
        </View>
        {children}
      </ScrollView>
    </ThemedView>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  body: { padding: Spacing.three, gap: Spacing.three },
  meta: { gap: Spacing.one },
});
