import { PlaceholderScreen } from '@/components/placeholder-screen';

/**
 * Manual order entry only. The web app's "AI Document Intake (Auto)" screens are UI mocks
 * (hard-coded values, no backend call); do not port them.
 */
export default function NewDeal() {
  return (
    <PlaceholderScreen
      title="New order"
      purpose="Customer, order value, dates, payment terms and dated costs, in integer minor units."
      tasks={['FE-05']}
      endpoints={['POST /api/v1/businesses/{id}/deals']}
    />
  );
}
