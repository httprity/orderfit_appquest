import { router } from 'expo-router';
import { Pressable, StyleSheet } from 'react-native';

import { PlaceholderScreen } from '@/components/placeholder-screen';
import { ThemedText } from '@/components/themed-text';
import { Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import { mockDeals } from '@/lib/mock/data';

export default function Deals() {
  const theme = useTheme();
  const row = [styles.row, { backgroundColor: theme.backgroundElement }];
  return (
    <PlaceholderScreen
      title="Orders"
      purpose="Every customer order under review, with its status and decision."
      tasks={['FE-05']}
      endpoints={['GET /api/v1/businesses/{id}/deals']}>
      <Pressable style={row} accessibilityRole="button" onPress={() => router.push('/deals/new')}>
        <ThemedText type="smallBold">+ New order</ThemedText>
      </Pressable>
      {mockDeals.map((deal) => (
        <Pressable key={deal.id} style={row} accessibilityRole="button"
          onPress={() => router.push({ pathname: '/deals/[id]', params: { id: deal.id } })}>
          <ThemedText type="smallBold">{deal.ref} · {deal.customer}</ThemedText>
          <ThemedText type="small" themeColor="textSecondary">{deal.status}</ThemedText>
        </Pressable>
      ))}
    </PlaceholderScreen>
  );
}

const styles = StyleSheet.create({
  row: { borderRadius: 12, padding: Spacing.three, gap: Spacing.half },
});
