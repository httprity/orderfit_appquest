import { Redirect } from 'expo-router';
import { isFeatureAvailable } from '@/lib/api/availability';
import { config } from '@/lib/config';
import { useEffect, useState } from 'react';
import { Banner, Card, Heading, Pill, Screen, T } from '@/components/ui';
import { status, useConsultations } from '@/lib/consultations';

/** Not backed in production builds: redirect instead of showing simulated content. */
export default function MyConsultationsRoute() {
  if (!isFeatureAvailable('consultations', config.dataMode)) return <Redirect href="/" />;
  return <MyConsultations />;
}

function MyConsultations() {
  const { service } = useConsultations();
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const rows = service.list();
  return (
    <Screen title="My Consultations" back>
      <Banner tone="soft">
        Demo consultation, not real financial advice. Updates are simulated during this session.
      </Banner>
      {!rows.length && <T>No requests yet. Request a consultation from any assessment result.</T>}
      {rows.map((r) => (
        <Card key={r.id}>
          <Heading title={r.consultant} subtitle={new Date(r.slot).toLocaleString()} />
          <Pill tone="neutral">{status(r, now)}</Pill>
          <T>{r.snapshot}</T>
          {!!r.reason && <T>{r.reason}</T>}
        </Card>
      ))}
    </Screen>
  );
}
