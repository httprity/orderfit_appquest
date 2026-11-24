import { View } from 'react-native';

import { type IconName } from '@/components/Icon';
import { AccountCard } from '@/components/AccountCard';
import { AdvancePolicyPicker, policyLabel, usePolicyForm } from '@/components/AdvancePolicyPicker';
import { Banner, Button, Card, IconTile, Pill, QueryBoundary, Screen, Segmented, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { ApiError } from '@/lib/api/client';
import { canManagePolicy, useAdvancePolicy, useReserve, useRole, useSaveAdvancePolicy, type StoredPolicy } from '@/lib/api/hooks';
import { formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

function SettingsHeading({ title, subtitle, icon }: { title: string; subtitle: string; icon: IconName | 'language' }) {
  const { colors } = usePrefs();
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, marginBottom: 11 }}>
      <IconTile name={icon} />
      <View style={{ flex: 1 }}>
        <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{title}</T>
        <T style={{ color: colors.muted, fontSize: 12 }}>{subtitle}</T>
      </View>
    </View>
  );
}

export default function Settings() {
  const { t, lang, setLang, themePref, setThemePref, colors } = usePrefs();
  const reserve = useReserve();
  return (
    <Screen title={t('settings')} back>
      <AccountCard />
      <Card>
        <SettingsHeading title={t('language')} subtitle={t('languageSub')} icon="language" />
        <Segmented variant="tiles" value={lang} onChange={setLang} items={[{ key: 'bn', label: 'বাংলা' }, { key: 'en', label: 'English' }]} />
      </Card>
      <Card>
        <SettingsHeading title={t('appearance')} subtitle={t('appearanceSub')} icon="signal" />
        <Segmented variant="tiles" value={themePref} onChange={setThemePref} items={[{ key: 'system', label: t('system') }, { key: 'light', label: t('light') }, { key: 'dark', label: t('dark') }]} />
      </Card>
      <Card>
        <SettingsHeading title={t('defaultReserve')} subtitle={t('defaultReserveSub')} icon="shield" />
        <QueryBoundary q={reserve}>
          {(p) => (
            <View style={{ alignSelf: 'flex-start', borderRadius: 12, paddingHorizontal: 12, paddingVertical: 5, backgroundColor: colors.tealSoft }}>
              <T fig style={{ fontFamily: fonts.figXBold, fontSize: 18, color: colors.tealDark }}>{formatMoney(p.items.find((item) => item.is_default)?.reserve_minor)}</T>
            </View>
          )}
        </QueryBoundary>
      </Card>
      <PolicyCard />
    </Screen>
  );
}

/** Business advance-payment policy: used for every order's recommended terms. */
function PolicyCard() {
  const { t } = usePrefs();
  const policy = useAdvancePolicy();
  return (
    <Card>
      <SettingsHeading title={t('policyTitle')} subtitle={t('policySub')} icon="cash" />
      {policy.error ? <Banner tone="soft">{t('policyUnavailable')}</Banner> : (
        <QueryBoundary q={policy}>{(stored) => <PolicyEditor key={stored.version} stored={stored} />}</QueryBoundary>
      )}
    </Card>
  );
}

function PolicyEditor({ stored }: { stored: StoredPolicy }) {
  const { t } = usePrefs();
  const role = useRole();
  const save = useSaveAdvancePolicy();
  const form = usePolicyForm(stored.policy.kind === 'unspecified' ? { kind: 'flexible' } : stored.policy);
  const editable = canManagePolicy(role);
  const changed = JSON.stringify(form.policy) !== JSON.stringify(stored.policy);
  return (
    <View style={{ gap: 10 }}>
      <Pill tone={stored.policy.kind === 'unspecified' ? 'warn' : 'neutral'}>{policyLabel(t, stored.policy)}</Pill>
      <AdvancePolicyPicker form={form} disabled={!editable} />
      {editable ? (
        <>
          {save.error ? <Banner tone="bad">{t(save.error instanceof ApiError && save.error.status === 409 ? 'conflict' : 'errorGeneric')}</Banner> : null}
          <Button label={t('policySave')} busy={save.isPending} disabled={!form.policy || !changed} onPress={() => form.policy && save.mutate({ policy: form.policy, expectedVersion: stored.version })} />
        </>
      ) : <Banner tone="soft">{t('policyReadOnly')}</Banner>}
    </View>
  );
}
