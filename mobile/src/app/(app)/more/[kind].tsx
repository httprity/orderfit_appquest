import { useLocalSearchParams } from 'expo-router';
import { useState } from 'react';

import { AddBuyer } from '@/components/AddBuyer';
import { RegisterResults, RegisterSearch, useRegisterSearch } from '@/components/RegisterSearch';
import { Banner, Empty, List, Pill, QueryBoundary, Row, Screen } from '@/components/ui';
import { isFeatureAvailable } from '@/lib/api/availability';
import { canAudit, canWrite, useCustomerSearch, useRecords, useRole, type RecordKind } from '@/lib/api/hooks';
import { config } from '@/lib/config';
import { usePrefs } from '@/lib/i18n';
import { roleKey } from '@/lib/status';

const KINDS: RecordKind[] = ['customers', 'payees', 'offers', 'audit', 'members', 'notifications'];

type Rec = Record<string, unknown> & { id?: string };

export default function RecordsScreen() {
  const { kind } = useLocalSearchParams<{ kind: string }>();
  const k = (KINDS as string[]).includes(kind) ? (kind as RecordKind) : 'customers';
  const { t } = usePrefs();
  const role = useRole();
  if ((k === 'audit' && !canAudit(role)) || (k === 'members' && role !== 'owner')) return <Screen title={t(k)} back><Banner tone="warn">{t('riskOnly')}</Banner></Screen>;
  if (!isFeatureAvailable(k, config.dataMode)) return <Screen title={t(k)} back><Banner tone="soft">{t('registerUnavailable')}</Banner></Screen>;
  return k === 'customers' ? <CustomersScreen /> : <AvailableRecordsScreen k={k} />;
}

function CustomersScreen() {
  const { t } = usePrefs();
  const role = useRole();
  const [addingBuyer, setAddingBuyer] = useState(false);
  const search = useRegisterSearch();
  const query = useCustomerSearch(search.query);
  return (
    <Screen title={t('customers')} back>
      {canWrite(role) ? <AddBuyer open={addingBuyer} setOpen={setAddingBuyer} /> : null}
      <RegisterSearch label="searchCustomers" search={search} />
      <RegisterResults query={query} search={search} more="loadMoreCustomers" empty={<Empty title={t('emptyCustomers')} />}>
        {(items) => <List>{items.map(({ id, name }) => <Row key={id} icon="list" title={name} />)}</List>}
      </RegisterResults>
    </Screen>
  );
}

function AvailableRecordsScreen({ k }: { k: Exclude<RecordKind, 'customers'> }) {
  const { t } = usePrefs();
  const q = useRecords(k);

  const view = (r: Rec) => {
    const o = r as Record<string, any>;
    switch (k) {
      case 'payees':
        return { title: String(o.payee?.name ?? ''), sub: undefined, right: undefined };
      case 'offers':
        return { title: String(o.name ?? ''), sub: String(o.kind ?? ''), right: <Pill tone={o.supported ? 'good' : 'neutral'}>{String(o.status ?? '')}</Pill> };
      case 'members':
        return { title: String(o.full_name ?? o.email ?? ''), sub: String(o.email ?? ''), right: <Pill tone="neutral">{t(roleKey(String(o.role)))}</Pill> };
      case 'audit':
        return { title: String(o.canonical_text ?? ''), sub: `#${String(o.sequence ?? '')}`, right: undefined };
      case 'notifications':
        return { title: String(o.title ?? ''), sub: String(o.message ?? ''), right: <Pill tone={o.severity === 'critical' ? 'bad' : 'neutral'}>{String(o.severity ?? '')}</Pill> };
    }
  };

  return (
    <Screen title={t(k)} back>
      <QueryBoundary q={q}>
        {(p) =>
          p.items.length === 0 ? (
            <Empty title={t('emptyGeneric')} />
          ) : (
            <List>
              {p.items.map((r, i) => {
                const v = view(r as Rec);
                return <Row key={String((r as Rec).id ?? i)} icon="list" title={v.title} sub={v.sub} right={v.right} />;
              })}
            </List>
          )
        }
      </QueryBoundary>
    </Screen>
  );
}
