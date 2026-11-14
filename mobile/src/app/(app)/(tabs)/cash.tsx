import { useRef, useState } from 'react';
import { View } from 'react-native';

import { CashChart, type ChartMarker } from '@/components/CashChart';
import { Banner, Button, Card, Empty, Field, Pill, QueryBoundary, Row, Screen, Segmented, Sheet, T, List } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { canManageCash, useCashEvents, useCashFlow, useOverview, useRecordCashEvent, useRole } from '@/lib/api/hooks';
import { config } from '@/lib/config';
import { ApiError, newIdempotencyKey } from '@/lib/api/client';
import { asciiDigits, formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

export default function Cash() {
  const { t, lang, colors } = usePrefs();
  const flow = useCashFlow();
  const events = useCashEvents();
  const ov = useOverview();
  const role = useRole();
  const [open, setOpen] = useState(false);

  const markers: ChartMarker[] = (events.data?.items ?? []).filter((e) => !e.voided_at).map((e) => ({ date: e.event.event_date, tone: e.event.direction === 'in' ? 'in' : 'out' }));

  return (
    <Screen title={t('cash')}>
      <QueryBoundary q={ov}>
        {(o) => (
          <View style={{ flexDirection: 'row', gap: 10 }}>
            <Card style={{ flex: 1 }}>
              <T style={{ color: colors.muted, fontSize: 12 }}>{t('cashNow')}</T>
              <T fig style={{ fontFamily: fonts.figXBold, fontSize: 20 }}>{formatMoney(o.kpis.total_balance_minor, o.primary_currency)}</T>
              <T style={{ color: colors.muted, fontSize: 11 }}>{t('lastUpdated')}: {formatDay(o.as_of, lang)}</T>
            </Card>
            <Card tone="soft" style={{ flex: 1 }}>
              <T style={{ color: colors.muted, fontSize: 12 }}>{t('netCashFlow')}</T>
              <T fig style={{ fontFamily: fonts.figXBold, fontSize: 20, color: colors.tealDark }}>{formatMoney(o.cashflow.total_net_minor, o.primary_currency)}</T>
              <T style={{ color: colors.muted, fontSize: 11 }}>{t('events30')} · {o.primary_currency}</T>
            </Card>
          </View>
        )}
      </QueryBoundary>

      <QueryBoundary q={flow}>
        {(s) => (
          <Card style={{ padding: 14, paddingBottom: 8, borderRadius: 18 }}>
            <CashChart points={s.points} breachDate={null} unsafe={false} minLabel={config.dataMode === 'mock' ? formatMoney(ov.data?.delay_sensitivity[0]?.projected_trough_minor, s.currency) : '—'} reserveLabel={`${t('reserveLabel')} ${formatMoney(s.points[0]?.reserve_minor, s.currency)}`} markers={markers} showBaseline={false} />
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
              {p.items.filter((e) => !e.voided_at).map((e) => (
                <Row key={e.id} icon="cash" title={e.event.description ?? e.event.invoice_ref ?? t(e.event.direction === 'in' ? 'inflow' : 'outflow')} sub={`${formatDay(e.event.event_date, lang)} · ${formatMoney(e.event.amount_minor, ov.data?.primary_currency)}`} right={<Pill tone={e.event.direction === 'in' ? 'good' : 'bad'}>{t(e.event.direction === 'in' ? 'inflow' : 'outflow')}</Pill>} />
              ))}
            </List>
          )
        }
      </QueryBoundary>

      {canManageCash(role) ? <Button variant="outline" label={t('recordPayment')} onPress={() => setOpen(true)} /> : <Banner tone="soft">{t('riskOnly')}</Banner>}
      {open && canManageCash(role) ? <RecordSheet open onClose={() => setOpen(false)} /> : null}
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
  const previous = useRef<{ body: string; key: string } | null>(null);
  const parsed = new Date(date + 'T00:00:00Z');
  const valid = /^\d+$/.test(amount.replace(/,/g, '')) && /[1-9]/.test(amount) && /^\d{4}-\d{2}-\d{2}$/.test(date) && !isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === date;
  return (
    <Sheet open={open} onClose={onClose} title={t('recordPayment')} closeLabel={t('cancel')}>
      <Banner tone="soft">{t('ownerOnlySub')}</Banner>
      <Segmented value={dir} onChange={setDir} items={[{ key: 'in', label: t('inflow') }, { key: 'out', label: t('outflow') }]} />
      <Field label={t('paymentAmount')} value={amount} onChangeText={(value) => setAmount(asciiDigits(value))} keyboardType="number-pad" suffix="৳" />
      <Field label={t('paymentDate')} placeholder="YYYY-MM-DD" value={date} onChangeText={(value) => setDate(asciiDigits(value))} autoCapitalize="none" />
      <Field label={t('trxId')} value={ref} onChangeText={setRef} autoCapitalize="characters" />
      {rec.isError ? <Banner tone="bad">{t(rec.error instanceof ApiError && rec.error.status === 409 ? 'conflict' : 'errorGeneric')}</Banner> : null}
      {rec.isSuccess ? <Banner tone="good">{t('saved')}</Banner> : null}
      <Button label={t('recordPayment')} busy={rec.isPending} disabled={!valid || rec.isSuccess} onPress={() => {
        const payload = { dateIso: date, amountTaka: amount, direction: dir, description: ref.trim() };
        const body = JSON.stringify(payload);
        if (previous.current?.body !== body) previous.current = { body, key: newIdempotencyKey() };
        rec.mutate({ ...payload, key: previous.current.key });
      }} />
    </Sheet>
  );
}
