import { PlaceholderScreen } from '@/components/placeholder-screen';

export default function Overview() {
  return (
    <PlaceholderScreen
      title="Overview"
      purpose="Cash position, reserve headroom and the latest order verdicts, as the engine produced them."
      tasks={['FE-04']}
      endpoints={['GET /api/v1/businesses/{id}/overview']}
    />
  );
}
