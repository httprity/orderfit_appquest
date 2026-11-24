import { useState } from 'react';
import { View } from 'react-native';

import { Field, Segmented, T } from '@/components/ui';
import { fitInput, type AdvancePolicy } from '@/lib/api/hooks';
import { asciiDigits } from '@/lib/format';
import { usePrefs, type StringKey } from '@/lib/i18n';

type Kind = AdvancePolicy['kind'];
const SUB: Record<Kind, StringKey | null> = { flexible: 'policyFlexibleSub', limited: 'policyLimitedSub', none: 'policyNoneSub', unspecified: null };

/** Form state for choosing a business advance policy; `policy` is null while the input is invalid. */
export function usePolicyForm(initial: AdvancePolicy) {
  const [kind, setKind] = useState<Kind>(initial.kind);
  const [maxText, setMaxText] = useState(initial.kind === 'limited' ? fitInput.formatBps(initial.maxBps).replace('%', '') : '10');
  const max = fitInput.parsePercent(asciiDigits(maxText));
  const policy: AdvancePolicy | null = kind === 'limited' ? (max.ok ? { kind, maxBps: max.bps } : null) : { kind } as AdvancePolicy;
  return { kind, setKind, maxText, setMaxText: (v: string) => setMaxText(asciiDigits(v)), policy };
}

/** Flexible, up-to-a-limit or no-advance (plus "decide later" during sign-up). */
export function AdvancePolicyPicker({ form, allowLater = false, disabled = false }: { form: ReturnType<typeof usePolicyForm>; allowLater?: boolean; disabled?: boolean }) {
  const { t, colors } = usePrefs();
  const items: { key: Kind; label: string }[] = [
    ...(allowLater ? [{ key: 'unspecified' as const, label: t('policyLater') }] : []),
    { key: 'flexible', label: t('policyFlexible') },
    { key: 'limited', label: t('policyLimited') },
    { key: 'none', label: t('policyNone') },
  ];
  const sub = SUB[form.kind];
  return (
    <View style={{ gap: 10 }} pointerEvents={disabled ? 'none' : 'auto'}>
      <Segmented variant="tiles" value={form.kind} onChange={form.setKind} items={items} />
      {form.kind === 'limited' ? <Field label={t('policyMaxField')} value={form.maxText} onChangeText={form.setMaxText} keyboardType="decimal-pad" suffix="%" editable={!disabled} /> : null}
      {form.kind === 'limited' && !form.policy ? <T style={{ color: colors.redInk, fontSize: 12 }}>{t('errPercent')}</T> : null}
      {sub ? <T style={{ color: colors.muted, fontSize: 12 }}>{t(sub)}</T> : null}
    </View>
  );
}

/** Short label for the saved policy. */
export function policyLabel(t: (k: StringKey) => string, policy: AdvancePolicy) {
  switch (policy.kind) {
    case 'flexible': return t('policyChipFlexible');
    case 'limited': return t('policyChipLimited').replace('{pct}', fitInput.formatBps(policy.maxBps));
    case 'none': return t('policyChipNone');
    case 'unspecified': return t('policyChipUnset');
  }
}
