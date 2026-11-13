import { Link } from 'expo-router';

import { PlaceholderScreen } from '@/components/placeholder-screen';
import { ThemedText } from '@/components/themed-text';
import { mockSubscription } from '@/lib/mock/data';

/** Subscription status from the backend's local mirror (never a live Applink call per view). */
export default function Plan() {
  const sub = mockSubscription;
  return (
    <PlaceholderScreen
      title="OrderFit plan"
      purpose="Subscription state, the disclosed price and frequency, and an unsubscribe button as easy as subscribe."
      tasks={['FE-09', 'BE-05']}
      endpoints={['GET /api/v1/applink/subscription (proposed)', 'POST /api/v1/applink/subscription/cancel (proposed)']}>
      <ThemedText>State: {sub.state}</ThemedText>
      <ThemedText>
        {sub.plan.name}: BDT {sub.plan.amount_bdt} / {sub.plan.frequency}
      </ThemedText>
      <Link href="/plan/link-number">
        <ThemedText type="linkPrimary">Link Banglalink number (OTP) →</ThemedText>
      </Link>
      <Link href="/plan/pay">
        <ThemedText type="linkPrimary">One-off payment (CaaS) →</ThemedText>
      </Link>
    </PlaceholderScreen>
  );
}
