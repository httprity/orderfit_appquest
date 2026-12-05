import { cashForecastKey } from '@/lib/api/cash-query-keys';
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { CashChart } from '@/components/CashChart';
import { FactGrid, ValuePanel } from '@/components/FinancialSummary';
import { Banner, Card, Heading, QueryBoundary, Segmented } from '@/components/ui';
import { get, NetworkError } from '@/lib/api/client';
import { useBusinessId } from '@/lib/api/hooks';
import type { components, paths } from '@/lib/api/mobile-generated-api';
import { formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

type Forecast = paths['/api/v1/businesses/{business_id}/cash-forecast']['get']['responses'][200]['content']['application/json'];
type Scenario = components['schemas']['CashForecastScenario']['scenario'];

export function BusinessCashForecast() {
  const business = useBusinessId();
  const { lang } = usePrefs();
  const query = useQuery({
    queryKey: cashForecastKey(business),
    enabled: !!business,
    queryFn: ({ signal }) => get<Forecast>(`/businesses/${business}/cash-forecast`, signal),
  });

  return (
    <QueryBoundary q={query}>
      {(forecast) => (
        <>
          {query.error instanceof NetworkError ? (
            <Banner tone="warn">{lang === 'bn' ? 'সংরক্ষিত পূর্বাভাস দেখানো হচ্ছে।' : 'Showing the saved forecast.'}</Banner>
          ) : null}
          {forecast.status === 'blocked_data_conflict' ? (
            <Banner tone="warn">
              {lang === 'bn' ? 'নগদ রেকর্ডে অমিল বা তথ্যের ঘাটতি আছে। আগে নগদ সেটিংস ও রেকর্ড পর্যালোচনা করুন।' : 'Cash records conflict or are missing. Review cash settings and records to see the forecast.'}
            </Banner>
          ) : <ForecastSummary forecast={forecast} />}
        </>
      )}
    </QueryBoundary>
  );
}

function ForecastSummary({ forecast }: { forecast: components['schemas']['CalculatedCashForecast'] }) {
  const { lang, t } = usePrefs();
  const [selected, setSelected] = useState<Scenario>('base');
  const bn = lang === 'bn';
  const money = (minor: string) => formatMoney(minor, forecast.currency);
  const day = (date: string) => formatDay(date, lang, true);
  const headline = {
    no_breach_projected: bn ? 'রিজার্ভের নিচে নামার পূর্বাভাস নেই' : 'No reserve breach projected',
    no_breach_in_recorded_data: bn ? 'নথিভুক্ত তথ্যে রিজার্ভের ঘাটতি নেই' : 'No reserve breach in recorded data',
    reserve_breach_projected: bn ? 'রিজার্ভের নিচে নামার পূর্বাভাস' : 'Reserve breach projected',
    below_reserve_now: bn ? 'দিনের শুরুতে নগদ রিজার্ভের নিচে' : 'Starting cash is below reserve',
  }[forecast.outlook];
  const labels = {
    base: bn ? 'স্বাভাবিক' : 'Normal',
    downside: bn ? 'প্রতিকূল চাপ' : 'Downside stress',
    severe: bn ? 'তীব্র চাপ' : 'Severe stress',
  };
  const scenario = forecast.scenarios.find(({ scenario }) => scenario === selected);
  const reserveLabel = `${t('reserveLabel')} ${money(forecast.reserve_minor)}`;

  return (
    <>
      <ValuePanel icon="wallet" label={bn ? 'দিনের শুরুতে নগদ' : 'Cash at start of day'} value={money(forecast.cash_on_hand_minor)}
        context={`${t('asOf')} · ${day(forecast.as_of)} · ${forecast.currency}`}
        footer={<FactGrid items={[
          { label: t('minReserve'), value: money(forecast.reserve_minor) },
          { label: t('reserveHeadroom'), value: money(forecast.available_above_reserve_minor) },
          ...(forecast.buffer_minor !== null && forecast.available_above_buffer_minor !== null ? [
            { label: bn ? 'অতিরিক্ত রিজার্ভ' : 'Reserve buffer', value: money(forecast.buffer_minor) },
            { label: bn ? 'অতিরিক্ত রিজার্ভের পর নগদ' : 'Cash above buffer', value: money(forecast.available_above_buffer_minor) },
          ] : []),
        ]} />}
      />
      <Card>
        <Heading title={`${labels.base} · ${headline}`} subtitle={`${day(forecast.as_of)} – ${day(forecast.horizon_end)}`} />
        {forecast.claim_status === 'withheld' ? (
          <Banner tone="warn">{bn ? 'পূর্বাভাস শুধু নথিভুক্ত নগদ তথ্যের ওপর ভিত্তি করে।' : 'Forecast uses recorded cash data only.'}</Banner>
        ) : forecast.claim_status === 'qualified' ? (
          <Banner tone="warn">{bn ? 'নগদ রেকর্ডের সীমাবদ্ধতা এই পূর্বাভাসকে প্রভাবিত করতে পারে।' : 'Cash record limitations may affect this forecast.'}</Banner>
        ) : null}
        <Segmented value={selected} onChange={setSelected} items={forecast.scenarios.map(({ scenario }) => ({
          key: scenario, label: labels[scenario],
        }))} />
        {scenario ? (
          <>
            <CashChart points={scenario.days.map((point) => ({
              date: point.date,
              candidate_trough_minor: point.trough_minor,
              baseline_trough_minor: point.trough_minor,
              reserve_minor: forecast.reserve_minor,
            }))} breachDate={scenario.first_reserve_breach} unsafe={scenario.days_below_reserve > 0}
              minLabel={money(scenario.lowest_cash_minor)} reserveLabel={reserveLabel} markers={[]} showBaseline={false} />
            <FactGrid items={[
              { label: bn ? 'সর্বনিম্ন নগদ' : 'Lowest cash', value: money(scenario.lowest_cash_minor), note: day(scenario.lowest_cash_date) },
              { label: bn ? 'শেষ দিনের নগদ' : 'Closing cash', value: money(scenario.closing_minor) },
              { label: bn ? 'রিজার্ভের নিচে দিন' : 'Days below reserve', value: String(scenario.days_below_reserve),
                note: scenario.first_reserve_breach ? day(scenario.first_reserve_breach) : undefined },
              { label: bn ? 'সর্বোচ্চ রিজার্ভ ঘাটতি' : 'Largest reserve gap', value: money(scenario.max_gap_below_reserve_minor) },
            ]} />
          </>
        ) : null}
      </Card>
    </>
  );
}
