import { useLocalSearchParams } from 'expo-router';

import { OrderDecision } from '@/components/decision/OrderDecision';

export default function DecisionRoute() {
  const { step } = useLocalSearchParams<{ step?: string }>();
  switch (step) {
    case 'plan':
    case 'details':
    case 'review':
    case 'ask':
    case 'success': return <OrderDecision step={step} />;
    default: return <OrderDecision step="entry" />;
  }
}
