import { useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { View } from 'react-native';

import { CashChart, type ChartMarker } from '@/components/CashChart';
import { Banner, Button, Card, Empty, Field, IconTile, QueryBoundary, Screen, Segmented, Sheet, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { isFeatureAvailable } from '@/lib/api/availability';
import { canManageCash, useCashEvents, useCashFlow, useOverview, useRecordCashEvent, useRole } from '@/lib/api/hooks';
import { type CashEventView } from '@/lib/api/generated-api';
import { ApiError, newIdempotencyKey } from '@/lib/api/client';
import { config } from '@/lib/config';
import { asciiDigits, formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

export default function Cash() {
  const { t } = usePrefs();
  const router = useRouter();
  if (!isFeatureAvailable('cashFlow', config.dataMode)) {
    return (
      <Screen title={t('cash')}>
        <Banner tone="soft">{t('cashUnavailable')}</Banner>
        <Button variant="outline" label={t('openCashSettings')} onPress={() => router.push('/more/settings')} />
      </Screen>
    );
  }
  return <MockCash />;
}

function MockCash() {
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
            <Card style={{ flex: 1, gap: 4, minWidth: 0, backgroundColor: colors.heroTo, borderColor: colors.heroTo }}>
              <T style={{ color: '#fff', fontSize: 12 }}>{t('cashNow')}</T>
              <T fig style={{ fontFamily: fonts.figXBold, fontSize: 20, color: '#fff' }}>{formatMoney(o.kpis.total_balance_minor, o.primary_currency)}</T>
              <T style={{ color: '#fff', fontSize: 11 }}>{t('lastUpdated')} · {formatDay(o.as_of, lang)}</T>
            </Card>
            <Card style={{ flex: 1, gap: 4, minWidth: 0, borderStyle: 'dashed' }}>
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
            <View style={{ flexDirection: 'row', gap: 8, alignItems: 'center', marginBottom: 8 }}>
              <IconTile name="wallet" size={32} />
              <T style={{ fontFamily: fonts.textBold, fontSize: 15 }}>{t('events30')}</T>
            </View>
            <CashChart points={s.points} breachDate={null} unsafe={false} minLabel="—" reserveLabel={`${t('reserveLabel')} ${formatMoney(s.points[0]?.reserve_minor, s.currency)}`} markers={markers} showBaseline={false} />
            <Banner tone="warn">{t('rule2B')}</Banner>
          </Card>
        )}
      </QueryBoundary>

      <T style={{ fontFamily: fonts.textBold, fontSize: 17 }}>{t('cashEvents')}</T>
      <QueryBoundary q={events}>
        {({ items }) => {
          const visible = items.filter((event) => !event.voided_at).sort((a, b) => a.event.event_date.localeCompare(b.event.event_date));
          return visible.length === 0 ? <Empty title={t('emptyGeneric')} icon="cash" /> : (
            <View>
              {visible.map((event, i) => (
                <CashEvent key={event.id} event={event.event} currency={ov.data?.primary_currency} last={i === visible.length - 1} />
              ))}
            </View>
          );
        }}
      </QueryBoundary>

      {canManageCash(role) ? <Button variant="outline" label={t('recordPayment')} onPress={() => setOpen(true)} /> : <Banner tone="soft">{t('riskOnly')}</Banner>}
      {open && canManageCash(role) ? <RecordSheet open onClose={() => setOpen(false)} /> : null}
    </Screen>
  );
}

function CashEvent({ event, currency, last }: { event: CashEventView['event']; currency?: string; last: boolean }) {
  const { t, lang, colors } = usePrefs();
  const [day, month] = formatDay(event.event_date, lang).split(' ');
  const incoming = event.direction === 'in';
  const direction = t(incoming ? 'inflow' : 'outflow');
  return (
    <View style={{ flexDirection: 'row', gap: 10 }}>
      <View style={{ width: 48, alignItems: 'center' }}>
        <View accessibilityLabel={formatDay(event.event_date, lang, true)} style={{ width: 48, minHeight: 47, paddingVertical: 4, borderRadius: 11, backgroundColor: colors.tealSoft, alignItems: 'center', justifyContent: 'center' }}>
          <T fig style={{ color: colors.tealDark, fontFamily: fonts.figXBold, fontSize: 17 }}>{day}</T>
          <T style={{ color: colors.tealDark, fontFamily: fonts.textBold, fontSize: 10 }}>{month}</T>
        </View>
        {!last ? <View style={{ flex: 1, width: 2, backgroundColor: colors.line }} /> : null}
      </View>
      <Card style={{ flex: 1, marginBottom: last ? 0 : 8, minWidth: 0, padding: 11, gap: 3 }}>
        <T style={{ fontFamily: fonts.textBold, fontSize: 14 }}>{event.description ?? event.invoice_ref ?? direction}</T>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', columnGap: 8 }}>
          <T style={{ color: colors.muted, fontSize: 12 }}>{direction}</T>
          <T fig style={{ fontFamily: fonts.figXBold, color: incoming ? colors.green : colors.redInk, fontSize: 14 }}>{formatMoney(event.amount_minor, currency)}</T>
        </View>
      </Card>
    </View>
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
    <Sheet open={open} onClose={onClose} title={t('recordPayment')} closeLabel={t('cancel')} icon="wallet">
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
