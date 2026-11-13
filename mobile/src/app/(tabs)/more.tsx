import { router } from 'expo-router';
import { Pressable, StyleSheet } from 'react-native';

import { PlaceholderScreen } from '@/components/placeholder-screen';
import { ThemedText } from '@/components/themed-text';
import { Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import { useSession } from '@/lib/auth/session';

export default function More() {
  const theme = useTheme();
  const { signOut } = useSession();
  const row = [styles.row, { backgroundColor: theme.backgroundElement }];

  return (
    <PlaceholderScreen
      title="More"
      purpose="Plan and Banglalink number, customers, payees, financing offers, audit trail, team and settings."
      tasks={['FE-07', 'FE-09']}>
      <Pressable style={row} accessibilityRole="button" onPress={() => router.push('/plan')}>
        <ThemedText type="smallBold">OrderFit plan · Banglalink</ThemedText>
      </Pressable>
      <Pressable style={row} onPress={() => void signOut()} accessibilityRole="button">
        <ThemedText type="smallBold">Sign out</ThemedText>
      </Pressable>
    </PlaceholderScreen>
  );
}

const styles = StyleSheet.create({
  row: { borderRadius: 12, padding: Spacing.three },
});
