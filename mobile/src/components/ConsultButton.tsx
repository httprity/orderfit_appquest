import { router } from 'expo-router';
import { Button, T } from './ui';
import { useConsultations } from '@/lib/consultations';

export function ConsultButton({ snapshot }: { snapshot: string }) {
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
