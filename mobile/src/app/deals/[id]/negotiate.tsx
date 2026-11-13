import { useLocalSearchParams } from 'expo-router';

import { PlaceholderScreen } from '@/components/placeholder-screen';

export default function Negotiate() {
  const { id } = useLocalSearchParams<{ id: string }>();
  return (
    <PlaceholderScreen
      title={`Negotiate ${id}`}
      purpose="Ask an AI what-if, compare the engine's fork, prepare the exact bundle, step up and approve, run in the sandbox."
      tasks={['FE-08', 'BE-02']}
      endpoints={['Preparation, bundles and step-up routes: see docs/contracts/state-action-matrix.md']}
    />
  );
}
