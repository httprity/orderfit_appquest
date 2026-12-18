import { BusinessSector } from '@/components/BusinessSector';
import { AccountEmailSettings } from '@/components/AccountEmailSettings';
import { cashForecastKey } from '@/lib/api/cash-query-keys';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { View } from 'react-native';

import { type IconName } from '@/components/Icon';
import { CashSettingsFields, useCashSettingsForm } from '@/components/CashSettingsFields';
import { AdvancePolicyPicker, policyLabel, usePolicyForm } from '@/components/AdvancePolicyPicker';
import { Banner, Button, Card, Field, IconTile, Pill, QueryBoundary, Screen, Segmented, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { isFeatureAvailable } from '@/lib/api/availability';
import { ApiError, get } from '@/lib/api/client';
import type { components } from '@/lib/api/mobile-generated-api';
import { asciiDigits, formatDay, formatMoney } from '@/lib/format';
import { canManageCash, canManagePolicy, useAdvancePolicy, useBusinessId, useRole, useSaveAdvancePolicy, type StoredPolicy } from '@/lib/api/hooks';
import { orderfitApi, type MobileCashSettingsUpdate, type MobileCashSettingsView } from '@/lib/api/orderfit';
import { config } from '@/lib/config';
import { cashSettingsKey, useCashSettings } from '@/lib/api/cash-settings';
import { updateMockCashSettings } from '@/lib/mock/cash-settings';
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
      <Card>
        <SettingsHeading title={t('language')} subtitle={t('languageSub')} icon="language" />
        <Segmented variant="tiles" value={lang} onChange={setLang} items={[{ key: 'bn', label: 'বাংলা' }, { key: 'en', label: 'English' }]} />
      </Card>
      <Card>
        <SettingsHeading title={t('appearance')} subtitle={t('appearanceSub')} icon="signal" />
        <Segmented variant="tiles" value={themePref} onChange={setThemePref} items={[{ key: 'system', label: t('system') }, { key: 'light', label: t('light') }, { key: 'dark', label: t('dark') }]} />
      </Card>
      {!mockMode ? <AccountEmailSettings /> : null}
      <T style={{ fontFamily: fonts.textBold, fontSize: 17 }}>{t('businessRules')}</T>
      <BusinessSector />
      <CashSettingsSection />
      {mockMode ? <PolicyCard /> : null}
    </Screen>
  );
}

const mockMode = config.dataMode === 'mock';

function CashSettingsSection() {
  const { t } = usePrefs();
  const business = useBusinessId();
  const [savedRevision, setSavedRevision] = useState<number>();
  const query = useCashSettings();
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
  const { t, lang } = usePrefs();
  const client = useQueryClient();
  const business = useBusinessId();
  const role = useRole();
  const editable = canManageCash(role);
  const coverageEditable = role === 'owner' && !mockMode;
  const savedCoverage = stored.records_coverage?.complete_through ?? null;
  const [coverageDraft, setCoverageDraft] = useState(savedCoverage ?? '');
  const coverage = asciiDigits(coverageDraft.trim()) || null;
  const coverageDay = coverage ? new Date(coverage + 'T00:00:00Z') : null;
  const validCoverage = coverage === null || (
    /^\d{4}-\d{2}-\d{2}$/.test(coverage) &&
    coverage >= '2000-01-01' && coverage <= '2100-12-31' &&
    coverageDay !== null && !Number.isNaN(coverageDay.getTime()) &&
    coverageDay.toISOString().slice(0, 10) === coverage
  );
  const changedCoverage = coverageEditable && coverage !== savedCoverage;
  const [advanceDraft, setAdvanceDraft] = useState(
    stored.max_advance_bps === null ? '' : String(stored.max_advance_bps / 100),
  );
  const [bufferDraft, setBufferDraft] = useState(() => {
    const digits = stored.reserve_buffer_minor?.padStart(3, '0');
    return digits ? digits.slice(0, -2) + '.' + digits.slice(-2) : '';
  });
  const advance = asciiDigits(advanceDraft.trim());
  const advanceParts = /^(\d{1,3})(?:\.(\d{1,2}))?$/.exec(advance);
  const cap = advanceParts ? Number(advanceParts[1] + (advanceParts[2] ?? '').padEnd(2, '0')) : null;
  const buffer = asciiDigits(bufferDraft.trim());
  const bufferParts = /^(\d{1,14})(?:\.(\d{1,2}))?$/.exec(buffer);
  const bufferMinor = bufferParts
    ? (bufferParts[1] + (bufferParts[2] ?? '').padEnd(2, '0')).replace(/^0+(?=\d)/, '')
    : null;
  const validPolicy = (!advance || (cap !== null && cap <= 10000)) &&
    (!buffer || (bufferMinor !== null && Number(bufferMinor) <= 9_000_000_000_000_000));
  const changedCap = !mockMode && cap !== stored.max_advance_bps;
  const changedBuffer = !mockMode && bufferMinor !== stored.reserve_buffer_minor;
  const form = useCashSettingsForm(stored);
  const opening = form.value.opening_cash;
  const reserve = form.value.reserve_policy;
  const changedOpening = !!opening && JSON.stringify(opening) !== JSON.stringify(stored.opening_cash);
  const changedReserve = !!reserve && JSON.stringify(reserve) !== JSON.stringify(stored.reserve_policy);
  const cutoff = opening?.as_of_date;
  const preview = useQuery({
    queryKey: ['opening-reconciliation', business, cutoff, stored.financial_revision],
    enabled: !mockMode && editable && !!cutoff,
    queryFn: () => get<components['schemas']['OpeningCashReconciliationView']>(
      `/businesses/${business}/cash-settings/opening-reconciliation?cutoff=${cutoff}`,
    ),
  });
  type Disposition = components['schemas']['OpeningReconciliationDecision']['disposition'];
  const [selection, setSelection] = useState<{ cutoff?: string; revision?: number; values: Record<string, Disposition> }>({ values: {} });
  const values = selection.cutoff === cutoff && selection.revision === preview.data?.financial_revision
    ? selection.values : {};
  const postings = preview.data?.postings ?? [];
  const reconciliationNeeded = postings.some((row) => row.disposition === null || (values[row.id] && values[row.id] !== row.disposition));
  const independentChange = (changedCoverage || changedCap || changedBuffer) && !changedOpening && !changedReserve &&
    Object.keys(values).length === 0;
  const reconcile = !mockMode && !independentChange && !!opening &&
    (changedOpening || reconciliationNeeded);
  const stalePreview = !!preview.data && preview.data.financial_revision !== stored.financial_revision;
  const waitingForReconciliation = reconcile && (
    preview.data?.financial_revision !== stored.financial_revision
    || postings.some((row) => !(values[row.id] ?? (!changedOpening && row.disposition)))
  );
  const save = useMutation({
    mutationFn: async (body: MobileCashSettingsUpdate) => mockMode
      ? updateMockCashSettings(business, body)
      : orderfitApi.saveCashSettings(business, body),
    onSuccess: (saved) => {
      client.setQueryData(cashSettingsKey(business), saved);
      onSave(saved.financial_revision);
      void client.invalidateQueries({ queryKey: cashForecastKey(business) });
      for (const key of ['orders', 'order', 'order-review', 'order-coverage', 'mobile-bundle', 'mobile-evaluation', 'overview']) {
        void client.invalidateQueries({ queryKey: [key, business] });
      }
    },
  });
  const conflict = save.error instanceof ApiError && save.error.status === 409;
  return (
    <>
      <CashSettingsFields form={form} editable={editable && !save.isPending} />
      {!mockMode ? (
        <Card style={{ gap: 10 }}>
          <T style={{ fontFamily: fonts.textBold }}>{t('orderPolicy')}</T>
          <Field label={t('cashAdvanceCap')} placeholder={t('cashNoAdvanceCap')} keyboardType="decimal-pad"
            value={advanceDraft} editable={editable && !save.isPending} onChangeText={setAdvanceDraft} />
          <Field label={t('cashReserveBuffer')} keyboardType="decimal-pad"
            value={bufferDraft} editable={editable && !save.isPending} onChangeText={setBufferDraft} />
          {!validPolicy ? <Banner tone="warn">{t('cashBusinessPolicyInvalid')}</Banner> : null}
        </Card>
      ) : null}
      {!mockMode ? (
        <Card style={{ gap: 10 }}>
          <T style={{ fontFamily: fonts.textBold }}>{t('recordsCoverage')}</T>
          <T>{t('recordsCoverageHelp')}</T>
          {coverageEditable ? (
            <>
              <Field
                label={t('recordsCoverageDate')}
                placeholder="YYYY-MM-DD"
                value={coverageDraft}
                onChangeText={setCoverageDraft}
                maxLength={10}
                editable={!save.isPending}
              />
              {!validCoverage ? <Banner tone="warn">{t('recordsCoverageInvalid')}</Banner> : null}
            </>
          ) : (
            <T>{savedCoverage ? formatDay(savedCoverage, lang, true) : t('recordsCoverageUnknown')}</T>
          )}
        </Card>
      ) : null}
      {editable && !mockMode && preview.isError ? (
        <Button variant="outline" label={t('cashSettingsReload')} onPress={() => void preview.refetch()} />
      ) : null}
      {editable && postings.length > 0 ? (
        <Card>
          <T>{lang === 'bn' ? 'ওপেনিং ব্যালেন্সের আগের লেনদেন' : 'Postings before the start-of-day cutoff'}</T>
          {postings.map((row) => {
            const selected = values[row.id] ?? (!changedOpening ? row.disposition : null);
            return (
              <View key={row.id} style={{ gap: 6 }}>
                <T>{formatDay(row.effective_date, lang, true)} · {row.direction === 'out' ? '−' : '+'}{formatMoney(row.amount_minor, 'BDT')} · {row.reference ?? row.kind}</T>
                {(['included', 'apply'] as const).map((choice) => (
                  <Button
                    key={choice}
                    variant={selected === choice ? 'primary' : 'outline'}
                    label={choice === 'included' ? (lang === 'bn' ? 'ব্যালেন্সে অন্তর্ভুক্ত' : 'Already in balance') : (lang === 'bn' ? 'ব্যালেন্সে সমন্বয় করুন' : 'Apply to balance')}
                    disabled={save.isPending}
                    onPress={() => setSelection({
                      cutoff, revision: preview.data?.financial_revision, values: { ...values, [row.id]: choice },
                    })}
                  />
                ))}
              </View>
            );
          })}
        </Card>
      ) : null}
      {!editable ? <Banner tone="soft">{t('cashSettingsReadOnly')}</Banner> : null}
      {editable ? <>
        {save.error ? <Banner tone="bad">{t(conflict ? 'cashSettingsConflict' : 'errorGeneric')}</Banner> : null}
        {stalePreview && !independentChange && !conflict ? <Banner tone="bad">{t('cashSettingsConflict')}</Banner> : null}
        {conflict || (stalePreview && !independentChange) ? <Button label={t('cashSettingsReload')} variant="outline" onPress={reload} /> : null}
        <Button
          label={t('cashSettingsSave')}
          busy={save.isPending}
          disabled={!form.valid || !validCoverage || !validPolicy ||
            (!changedOpening && !changedReserve && !changedCoverage && !changedCap && !changedBuffer && !reconciliationNeeded) ||
            conflict || waitingForReconciliation}
          onPress={() => save.mutate({
            expected_financial_revision: stored.financial_revision,
            opening_cash: changedOpening || reconcile ? opening : null,
            opening_reconciliation: reconcile ? postings.flatMap((row) => {
              const disposition = values[row.id] ?? row.disposition;
              return disposition ? [{ posting_id: row.id, disposition }] : [];
            }) : undefined,
            reserve_policy: changedReserve ? reserve : null,
            max_advance_bps: changedCap ? cap : undefined,
            reserve_buffer_minor: changedBuffer ? bufferMinor : undefined,
            records_coverage: changedCoverage ? { complete_through: coverage } : undefined,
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
  const [editing, setEditing] = useState(false);
  if (editing && canManagePolicy(role)) {
    return <EditPolicy stored={stored} onClose={() => setEditing(false)} />;
  }
  return (
    <View style={{ gap: 10 }}>
      <Pill tone={stored.policy.kind === 'unspecified' ? 'warn' : 'neutral'}>{policyLabel(t, stored.policy)}</Pill>
      {canManagePolicy(role)
        ? <Button variant="outline" label={t('editPolicy')} onPress={() => setEditing(true)} />
        : <T>{t('policyReadOnly')}</T>}
    </View>
  );
}

function EditPolicy({ stored, onClose }: { stored: StoredPolicy; onClose: () => void }) {
  const { t } = usePrefs();
  const save = useSaveAdvancePolicy();
  const form = usePolicyForm(stored.policy);
  const changed = JSON.stringify(form.policy) !== JSON.stringify(stored.policy);
  return (
    <View style={{ gap: 10 }}>
      <AdvancePolicyPicker form={form} />
      {save.error ? <Banner tone="bad">{t(save.error instanceof ApiError && save.error.status === 409 ? 'conflict' : 'errorGeneric')}</Banner> : null}
      <Button label={t('policySave')} busy={save.isPending} disabled={!form.policy || !changed}
        onPress={() => form.policy && save.mutate({ policy: form.policy, expectedVersion: stored.version }, { onSuccess: onClose })} />
      <Button variant="outline" label={t('cancel')} disabled={save.isPending} onPress={onClose} />
    </View>
  );
}
