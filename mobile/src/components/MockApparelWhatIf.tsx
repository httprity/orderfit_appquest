import { useState } from 'react';
import { Banner, Button, Card, Field, Heading, T } from './ui';
import { ConsultButton } from './ConsultButton';
import { canPrepare, useMockApparelPreview, useRole } from '@/lib/api/hooks';
import type { DealView, EvaluationResultV1 } from '@/lib/api/generated-api';
import { asciiDigits } from '@/lib/format';
import { apparelVariables, type ApparelVariable } from '@/lib/mock/apparel-what-if';

const choices = Object.entries(apparelVariables) as [ApparelVariable, string][];
export function MockApparelWhatIf({ deal, evaluation }: { deal: DealView; evaluation: EvaluationResultV1 }) {
  const role = useRole();
  const preview = useMockApparelPreview(deal, evaluation);
  const [variable, setVariable] = useState<ApparelVariable>('fabric');
  const [value, setValue] = useState('');
  const [decrease, setDecrease] = useState(false);
  if (!deal.allowed_actions.includes('whatif') || !canPrepare(role)) return null;
  const stale = deal.is_stale || evaluation.is_stale || deal.live_evaluation_id !== evaluation.id;
  const signed = variable !== 'delay' && variable !== 'wastage';
  return (
    <Card>
      <Heading title="Apparel What-If" subtitle="Preview a change to this order using the demo cash forecast." />
      {choices.map(([id, label]) => (
        <Button key={id} label={label} variant={id === variable ? 'primary' : 'outline'} onPress={() => {
          setVariable(id);
          setDecrease(false);
          setValue('');
        }} />
      ))}
      {signed && <Button variant="outline" label={decrease ? 'Direction · decrease' : 'Direction · increase'}
        onPress={() => setDecrease(!decrease)} />}
      <Field label={variable === 'delay' ? 'Additional days' : 'Change (%)'} value={value}
        onChangeText={(text) => setValue(asciiDigits(text))} keyboardType={variable === 'delay' ? 'number-pad' : 'decimal-pad'} />
      {stale && <Banner tone="warn">Refresh the order evaluation to run a scenario.</Banner>}
      <Button label="Run demo What-If" busy={preview.isPending} disabled={stale || !value.trim() || preview.isPending}
        onPress={() => preview.mutate({ variable, value: value.trim(), decrease: signed && decrease })} />
      {preview.error && <Banner tone="warn">{preview.error.message}</Banner>}
      {!stale && preview.data && (
        <Card>
          <T selectable>{preview.data.snapshot}</T>
          <ConsultButton snapshot={preview.data.snapshot} />
        </Card>
      )}
    </Card>
  );
}
