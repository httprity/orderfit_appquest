import { useState } from 'react';
import { View } from 'react-native';

import { CashChart, type ChartMarker } from '@/components/CashChart';
import { Banner, Button, Card, Empty, Field, Pill, QueryBoundary, Row, Screen, Segmented, Sheet, T, List } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { canWrite, useCashEvents, useCashFlow, useOverview, useRecordCashEvent, useRole } from '@/lib/api/hooks';
import { formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

export default function Cash() {
  const { t, lang, colors } = usePrefs();
  const flow = useCashFlow();
  const events = useCashEvents();
  const ov = useOverview();
  const role = useRole();
  const [open, setOpen] = useState(false);

  const markers: ChartMarker[] = (events.data?.items ?? []).slice(0, 5).map((e) => ({ date: e.event.event_date, label: (e.event.description ?? e.event.kind).slice(0, 6), tone: e.event.direction === 'in' ? 'in' : 'out' }));

  return (
    <Screen title={t('cash')}>
      <QueryBoundary q={ov}>
        {(o) => (
          <View style={{ flexDirection: 'row', gap: 10 }}>
            <Card style={{ flex: 1 }}>
              <T style={{ color: colors.muted, fontSize: 12 }}>{t('verifiedCash')}</T>
              <T fig style={{ fontFamily: fonts.figXBold, fontSize: 20 }}>{formatMoney(o.kpis.total_balance_minor)}</T>
              <T style={{ color: colors.muted, fontSize: 11 }}>{t('lastUpdated')}: {formatDay(o.as_of, lang)}</T>
            </Card>
            <Card tone="soft" style={{ flex: 1 }}>
              <T style={{ color: colors.muted, fontSize: 12 }}>{t('netCashFlow')}</T>
              <T fig style={{ fontFamily: fonts.figXBold, fontSize: 20, color: colors.tealDark }}>{formatMoney(o.cashflow.total_net_minor)}</T>
              <T style={{ color: colors.muted, fontSize: 11 }}>{t('events30')}</T>
            </Card>
          </View>
        )}
      </QueryBoundary>

      <QueryBoundary q={flow}>
        {(s) => (
          <Card style={{ padding: 14, paddingBottom: 8, borderRadius: 18 }}>
            <CashChart points={s.points} breachDate={null} unsafe={false} minLabel={formatMoney(ov.data?.delay_sensitivity[0]?.projected_trough_minor)} reserveLabel={`${t('reserveLabel')} ${formatMoney(s.points[0]?.reserve_minor)}`} markers={markers} showBaseline={false} />
            <Banner tone="warn">{t('rule2B')}</Banner>
          </Card>
        )}
      </QueryBoundary>

      <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{t('cashEvents')}</T>
      <QueryBoundary q={events}>
        {(p) =>
          p.items.length === 0 ? (
            <Empty title={t('emptyGeneric')} icon="cash" />
          ) : (
            <List>
              {p.items.map((e) => (
                <Row key={e.id} icon="cash" title={e.event.description ?? e.event.kind} sub={`${formatDay(e.event.event_date, lang)} · ${formatMoney(e.event.amount_minor)}`} right={<Pill tone={e.event.direction === 'in' ? 'good' : 'bad'}>{t(e.event.direction === 'in' ? 'inflow' : 'outflow')}</Pill>} />
              ))}
            </List>
          )
        }
      </QueryBoundary>

      {canWrite(role) ? <Button variant="outline" label={t('recordPayment')} onPress={() => setOpen(true)} /> : <Banner tone="soft">{t('ownerOnly')}</Banner>}
      <RecordSheet open={open} onClose={() => setOpen(false)} />
    </Screen>
  );
}

function RecordSheet({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = usePrefs();
  const rec = useRecordCashEvent();
  const [amount, setAmount] = useState('');
  const [date, setDate] = useState('');
  const [dir, setDir] = useState<'in' | 'out'>('in');
  const [ref, setRef] = useState('');
  const valid = /^\d+$/.test(amount.replace(/,/g, '')) && /^\d{4}-\d{2}-\d{2}$/.test(date);
  return (
    <Sheet open={open} onClose={onClose} title={t('recordPayment')} closeLabel={t('cancel')}>
      <Banner tone="soft">{t('ownerOnlySub')}</Banner>
      <Segmented value={dir} onChange={setDir} items={[{ key: 'in', label: t('inflow') }, { key: 'out', label: t('outflow') }]} />
      <Field label={t('paymentAmount')} value={amount} onChangeText={setAmount} keyboardType="number-pad" suffix="৳" />
      <Field label={t('paymentDate')} placeholder="YYYY-MM-DD" value={date} onChangeText={setDate} autoCapitalize="none" />
      <Field label={t('trxId')} value={ref} onChangeText={setRef} autoCapitalize="characters" />
      {rec.isError ? <Banner tone="bad">{t('errorGeneric')}</Banner> : null}
      {rec.isSuccess ? <Banner tone="good">{t('saved')}</Banner> : null}
      <Button label={t('recordPayment')} busy={rec.isPending} disabled={!valid} onPress={() => rec.mutate({ dateIso: date, amountTaka: amount, direction: dir, kind: dir === 'in' ? 'ar_collection' : 'other', description: ref })} />
    </Sheet>
  );
}
