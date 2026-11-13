import { Link, useLocalSearchParams } from 'expo-router';

import { PlaceholderScreen } from '@/components/placeholder-screen';
import { ThemedText } from '@/components/themed-text';

export default function DealDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return (
    <PlaceholderScreen
      title={`Order ${id}`}
      purpose="Review inputs, confirm and evaluate, then read the saved evaluation: daily cash, verdict and ranked options."
      tasks={['FE-05', 'FE-08']}
      endpoints={[
        'GET /api/v1/businesses/{id}/deals/{deal_id}/review',
        'POST /api/v1/businesses/{id}/deals/{deal_id}/confirm',
        'POST /api/v1/businesses/{id}/deals/{deal_id}/evaluations',
        'GET /api/v1/evaluations/{evaluation_id}/series',
      ]}>
      <Link href={{ pathname: '/deals/[id]/negotiate', params: { id } }}>
        <ThemedText type="linkPrimary">Open negotiation →</ThemedText>
      </Link>
    </PlaceholderScreen>
  );
}
