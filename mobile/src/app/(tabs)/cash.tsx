import { PlaceholderScreen } from '@/components/placeholder-screen';

export default function Cash() {
  return (
    <PlaceholderScreen
      title="Cash"
      purpose="Opening balance, dated baseline cash events and the reserve policy the engine checks against."
      tasks={['FE-06']}
      endpoints={['GET /api/v1/businesses/{id}/baseline', 'GET /api/v1/businesses/{id}/cash-flow', 'GET /api/v1/businesses/{id}/constraints']}
    />
  );
}
