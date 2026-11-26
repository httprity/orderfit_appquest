import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { View } from 'react-native';

import { type IconName } from '@/components/Icon';
import { CashSettingsFields, useCashSettingsForm } from '@/components/CashSettingsFields';
import { AccountCard } from '@/components/AccountCard';
import { AdvancePolicyPicker, policyLabel, usePolicyForm } from '@/components/AdvancePolicyPicker';
import { Banner, Button, Card, IconTile, Pill, QueryBoundary, Screen, Segmented, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { isFeatureAvailable } from '@/lib/api/availability';
import { ApiError } from '@/lib/api/client';
import { canManageCash, canManagePolicy, useAdvancePolicy, useBusinessId, useRole, useSaveAdvancePolicy, type StoredPolicy } from '@/lib/api/hooks';
import { orderfitApi, type MobileCashSettingsUpdate, type MobileCashSettingsView } from '@/lib/api/orderfit';
import { config } from '@/lib/config';
import { readMockCashSettings, updateMockCashSettings } from '@/lib/mock/cash-settings';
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
  const { t, lang, setLang, themePref, setThemePref } = usePrefs();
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
      <CashSettingsSection />
      <PolicyCard />
    </Screen>
  );
}

const mockMode = config.dataMode === 'mock';
const cashSettingsKey = (business: string) => ['cash-settings', business];

function CashSettingsSection() {
  const { t } = usePrefs();
  const business = useBusinessId();
  const [savedRevision, setSavedRevision] = useState<number>();
  const query = useQuery({
    queryKey: cashSettingsKey(business),
    queryFn: async () => mockMode ? readMockCashSettings(business) : orderfitApi.cashSettings(business),
    refetchOnWindowFocus: false,
  });
  return (
    <>
      {mockMode ? <Banner tone="soft">{t('cashSettingsDemo')}</Banner> : null}
      <QueryBoundary q={query}>
        {(stored) => (
          <>
            <CashSettingsEditor
              key={`${business}:${stored.financial_revision}`}
              stored={stored}
              reload={() => void query.refetch()}
              onSave={setSavedRevision}
            />
            {savedRevision === stored.financial_revision ? <Banner tone="good">{t('cashSettingsSaved')}</Banner> : null}
          </>
        )}
      </QueryBoundary>
    </>
  );
}

function CashSettingsEditor({ stored, reload, onSave }: {
  stored: MobileCashSettingsView;
  reload: () => void;
  onSave: (revision: number) => void;
}) {
  const { t } = usePrefs();
  const client = useQueryClient();
  const business = useBusinessId();
  const editable = canManageCash(useRole());
  const form = useCashSettingsForm(stored);
  const opening = form.value.opening_cash;
  const reserve = form.value.reserve_policy;
  const changedOpening = !!opening && JSON.stringify(opening) !== JSON.stringify(stored.opening_cash);
  const changedReserve = !!reserve && JSON.stringify(reserve) !== JSON.stringify(stored.reserve_policy);
  const save = useMutation({
    mutationFn: async (body: MobileCashSettingsUpdate) => mockMode
      ? updateMockCashSettings(business, body)
      : orderfitApi.saveCashSettings(business, body),
    onSuccess: (saved) => {
      client.setQueryData(cashSettingsKey(business), saved);
      onSave(saved.financial_revision);
      for (const key of ['orders', 'order', 'order-review', 'mobile-bundle', 'mobile-evaluation', 'overview']) {
        void client.invalidateQueries({ queryKey: [key, business] });
      }
    },
  });
  const conflict = save.error instanceof ApiError && save.error.status === 409;
  return (
    <>
      <CashSettingsFields form={form} editable={editable && !save.isPending} />
      {!editable ? <Banner tone="soft">{t('cashSettingsReadOnly')}</Banner> : null}
      {editable ? <>
        {save.error ? <Banner tone="bad">{t(conflict ? 'cashSettingsConflict' : 'errorGeneric')}</Banner> : null}
        {conflict ? <Button label={t('cashSettingsReload')} variant="outline" onPress={reload} /> : null}
        <Button
          label={t('cashSettingsSave')}
          busy={save.isPending}
          disabled={!form.valid || (!changedOpening && !changedReserve) || conflict}
          onPress={() => save.mutate({
            expected_financial_revision: stored.financial_revision,
            opening_cash: changedOpening ? opening : null,
            reserve_policy: changedReserve ? reserve : null,
          })}
        />
      </> : null}
    </>
  );
}

/** Business advance-payment policy: used for every order's recommended terms. */
function PolicyCard() {
  const { t } = usePrefs();
  if (!isFeatureAvailable('advancePolicy', config.dataMode)) {
    return (
      <Card>
        <SettingsHeading title={t('policyTitle')} subtitle={t('policySub')} icon="cash" />
        <Banner tone="soft">{t('policyUnavailable')}</Banner>
      </Card>
    );
  }
  return <MockPolicyCard />;
}

function MockPolicyCard() {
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
