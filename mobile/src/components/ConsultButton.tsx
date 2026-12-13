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

/** Disclosure shown wherever consultant support is offered. */
export const consultDisclosure = 'AI recommendations are informational and may be reviewed by a human consultant.';

/** The existing consultant flow as an action, or undefined where the service is unavailable. */
export function useConsultAction(snapshot: string): (() => void) | undefined {
  const { begin } = useConsultations();
  if (!isFeatureAvailable('consultations', config.dataMode)) return undefined;
  return () => {
    begin(snapshot);
    router.push('/more/request-consultation');
  };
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
      <T>{consultDisclosure}</T>
    </>
  );
}
