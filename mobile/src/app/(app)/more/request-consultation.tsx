import { isFeatureAvailable } from '@/lib/api/availability';
import { config } from '@/lib/config';
import { router, Redirect } from 'expo-router';
import { useState } from 'react';
import { Banner, Button, Card, Field, Heading, Pill, Screen, T } from '@/components/ui';
import { consultants, slots, useConsultations } from '@/lib/consultations';

const reasons = ["I don't trust this number", 'My situation is unusual', 'Want a second opinion'];
/** Not backed in production builds: redirect instead of showing simulated content. */
export default function RequestConsultationRoute() {
  if (!isFeatureAvailable('consultations', config.dataMode)) return <Redirect href="/" />;
  return <RequestConsultation />;
}

function RequestConsultation() {
  const { service, snapshot } = useConsultations();
  const [reason, setReason] = useState('');
  const [person, setPerson] = useState(0);
  const [slot, setSlot] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [receipt, setReceipt] = useState('');
  const consultant = consultants[person];
  const available = slots(consultant.hours).filter(
    (time) => !service.list().some((r) => r.slot === time && r.consultant === consultant.name),
  );
  async function submit() {
    if (busy || !slot) return;
    setBusy(true);
    setError('');
    try {
      const row = await service.submit({
        snapshot,
        reason: reason.trim(),
        consultant: consultant.name,
        slot,
      });
      setReceipt(row.id);
    } catch {
      setError('Slot unavailable. Choose another time.');
      setSlot('');
    } finally {
      setBusy(false);
    }
  }
  return (
    <Screen title={receipt ? 'Request confirmed' : 'Request consultation'} back>
      <Banner tone="soft">Demo consultation, not real financial advice.</Banner>
      {receipt ? (
        <Card>
          <Heading title={'Demo request #' + receipt} subtitle="Pending human verification" />
          <T>
            {consultant.name} · {new Date(slot).toLocaleString()}
          </T>
          <Button label="My Consultations" onPress={() => router.replace('/more/consultations')} />
        </Card>
      ) : !snapshot ? (
        <T>Open a result and select Talk to a consultant.</T>
      ) : (
        <>
          <Card>
            <Heading title="Result for human verification" />
            <T>{snapshot}</T>
          </Card>
          <Field label="Reason (optional)" value={reason} maxLength={400} onChangeText={setReason} />
          {reasons.map((r) => (
            <Button
              key={r}
              variant={r === reason ? 'primary' : 'outline'}
              label={r}
              onPress={() => setReason(r)}
            />
          ))}
          <Heading title="Choose a demo consultant" />
          {consultants.map((c, i) => (
            <Card key={c.name}>
              <Pill tone="neutral">{c.initials}</Pill>
              <T>
                {c.specialty} · ★ {c.rating}
              </T>
              <Button
                label={c.name}
                variant={person === i ? 'primary' : 'outline'}
                onPress={() => {
                  setPerson(i);
                  setSlot('');
                }}
              />
            </Card>
          ))}
          <Heading title="Available appointments" subtitle="Times shown in your local timezone" />
          {available.length === 0 && <T>No available appointments. Choose another consultant.</T>}
          {available.map((s) => (
            <Button
              key={s}
              label={new Date(s).toLocaleString()}
              variant={slot === s ? 'primary' : 'outline'}
              onPress={() => setSlot(s)}
            />
          ))}
          {!!error && <Banner tone="warn">{error}</Banner>}
          <Button label="Submit Request" disabled={!slot} busy={busy} onPress={() => void submit()} />
        </>
      )}
    </Screen>
  );
}
