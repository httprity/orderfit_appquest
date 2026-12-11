import { router } from 'expo-router';
import { Button, T } from './ui';
import { isFeatureAvailable } from '@/lib/api/availability';
import { config } from '@/lib/config';
import { useConsultations } from '@/lib/consultations';

/** The consultant service is simulated, so production builds render nothing. */
export function ConsultButton({ snapshot }: { snapshot: string }) {
  if (!isFeatureAvailable('consultations', config.dataMode)) return null;
  return <ConsultEntry snapshot={snapshot} />;
}

function ConsultEntry({ snapshot }: { snapshot: string }) {
  const { begin } = useConsultations();
  return (
    <>
      <Button
        variant="outline"
        label="Not sure about this? Talk to a consultant"
        onPress={() => {
          begin(snapshot);
          router.push('/more/request-consultation');
        }}
      />
      <T>AI recommendations are informational and may be reviewed by a human consultant.</T>
    </>
  );
}
