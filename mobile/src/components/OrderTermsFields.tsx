import { View } from 'react-native';

import { Banner, Button, Field, T } from '@/components/ui';
import { newIdempotencyKey } from '@/lib/api/client';
import type { MobileCreateOrder, MobileOrderView } from '@/lib/api/orderfit';
import { asciiDigits } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

type CostLine = NonNullable<MobileCreateOrder['costs']>[number];
type CostKind = CostLine['kind'];
type CostDraft = Pick<CostLine, 'id' | 'kind' | 'date'> & { taka: string };

export type OrderTermsDraft = {
  mode: 'amount' | 'bps';
  advance: string;
  advanceDate: string;
  remainingDate: string;
  costs: CostDraft[];
};

export function emptyOrderTerms(): OrderTermsDraft {
  return {
    mode: 'amount', advance: '', advanceDate: '', remainingDate: '',
    costs: [{ id: 'supplier', kind: 'supplier_payment', date: '', taka: '' }],
  };
}

export function minorToTakaInput(minor: string): string {
  const padded = minor.padStart(3, '0');
  const whole = padded.slice(0, -2);
  const fraction = padded.slice(-2);
  return fraction === '00' ? whole : whole + '.' + fraction;
}

export function takaToMinor(value: string): string | null {
  if (!/^(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{1,2})?$/.test(value)) return null;
  const [whole, fraction = ''] = value.replace(/,/g, '').split('.');
  const minor = (whole + fraction.padEnd(2, '0')).replace(/^0+/, '') || '0';
  return minor.length <= 18 ? minor : null;
}

export function validDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = new Date(value + 'T00:00:00Z');
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

export function explicitDraftFromOrder(order: MobileOrderView): OrderTermsDraft {
  const terms = order.payment_terms;
  if (terms && order.costs) {
    return {
      mode: terms.advance_bps != null ? 'bps' : 'amount',
      advance: terms.advance_bps != null ? String(terms.advance_bps)
        : terms.advance_amount_minor != null ? minorToTakaInput(terms.advance_amount_minor) : '',
      advanceDate: terms.advance_date ?? '',
      remainingDate: terms.remaining_date ?? '',
      costs: order.costs.map((line) => ({
        id: line.id, kind: line.kind, date: line.date,
        taka: line.amount_minor == null ? '' : minorToTakaInput(line.amount_minor),
      })),
    };
  }
  const suggestedDate = new Date(order.order_date + 'T00:00:00Z');
  suggestedDate.setUTCDate(suggestedDate.getUTCDate() + (order.payment_days ?? 0));
  const remainingDate = suggestedDate.toISOString().slice(0, 10);
  return {
    ...emptyOrderTerms(),
    remainingDate: validDate(remainingDate) ? remainingDate : '',
    costs: [{
      id: 'supplier', kind: 'supplier_payment',
      date: order.supplier_cost?.event_date ?? '',
      taka: order.supplier_cost ? minorToTakaInput(order.supplier_cost.amount_minor) : '',
    }],
  };
}

/** The id of the order's only supplier payment line: the one apparel costing describes. */
export function costedSupplierId(terms: OrderTermsDraft): string | undefined {
  const lines = terms.costs.filter((cost) => cost.kind === 'supplier_payment');
  return lines.length === 1 ? lines[0].id : undefined;
}

/**
 * Write the apparel costing fields' supplier total (BDT minor, packaging and conversion
 * included) into that line. A typed 0 without packaging stays an explicit zero; blank
 * stays unknown.
 */
export function withCostedSupplier(
  terms: OrderTermsDraft, id: string | undefined, date: string, entered: string,
  costMinor: string | null, hasPackaging: boolean,
): OrderTermsDraft {
  if (!id) return terms;
  const zero = !hasPackaging && takaToMinor(entered) === '0';
  const taka = costMinor ? minorToTakaInput(costMinor) : zero ? '0' : '';
  return { ...terms, costs: terms.costs.map((cost) => cost.id === id ? { ...cost, date, taka } : cost) };
}

export function orderTermsPayload(terms: OrderTermsDraft, orderDate: string) {
  const dateIsValid = (day: string) => validDate(day) && day >= orderDate && day <= '2100-12-31';
  if ((terms.advanceDate && !dateIsValid(terms.advanceDate)) ||
      (terms.remainingDate && !dateIsValid(terms.remainingDate))) return null;
  const advanceAmount = terms.mode === 'amount' && terms.advance ? takaToMinor(terms.advance) : null;
  const bps = terms.mode === 'bps' && terms.advance ? Number(terms.advance) : null;
  if (terms.advance && terms.mode === 'amount' && advanceAmount === null) return null;
  if (bps !== null && (!/^\d{1,5}$/.test(terms.advance) || bps > 10_000)) return null;
  const costs: CostLine[] = [];
  for (const cost of terms.costs) {
    const amount = cost.taka ? takaToMinor(cost.taka) : null;
    if ((cost.taka && amount === null) || !dateIsValid(cost.date)) return null;
    costs.push({ id: cost.id, kind: cost.kind, date: cost.date, amount_minor: amount });
  }
  return {
    payment_terms: {
      advance_amount_minor: advanceAmount, advance_bps: bps,
      advance_date: terms.advanceDate || null, remaining_date: terms.remainingDate || null,
    },
    costs,
  } satisfies Pick<MobileCreateOrder, 'payment_terms' | 'costs'>;
}

const COST_KINDS: Record<CostKind, [string, string]> = {
  supplier_payment: ['Supplier payment', 'সরবরাহকারীর পেমেন্ট'],
  labour: ['Labour', 'শ্রম'],
  freight: ['Freight', 'পরিবহন'],
  subcontract: ['Subcontract', 'সাবকন্ট্রাক্ট'],
  existing_inventory: ['Existing inventory', 'বিদ্যমান মজুত'],
  production: ['Production', 'উৎপাদন'],
  other: ['Other cost', 'অন্যান্য খরচ'],
  supplier_charge: ['Supplier charge', 'সরবরাহকারীর চার্জ'],
};

export function orderCostLabel(kind: CostKind, lang: string): string {
  return COST_KINDS[kind][lang === 'bn' ? 1 : 0];
}

export function OrderTermsFields({ section, value, onChange, prefilled = false, externalCostId }: {
  section: 'payments' | 'costs';
  value: OrderTermsDraft;
  onChange: (next: OrderTermsDraft) => void;
  prefilled?: boolean;
  /** A cost line edited by the apparel costing fields instead, so it is not rendered here. */
  externalCostId?: string;
}) {
  const { t, lang } = usePrefs();
  const msg = (en: string, bn: string) => lang === 'bn' ? bn : en;
  const field = (key: 'advance' | 'advanceDate' | 'remainingDate') => (text: string) =>
    onChange({ ...value, [key]: asciiDigits(text) });
  const changeCost = (id: string, changes: Partial<CostDraft>) =>
    onChange({ ...value, costs: value.costs.map((cost) => cost.id === id ? { ...cost, ...changes } : cost) });

  if (section === 'payments') return (
    <>
      {prefilled ? <Banner tone="warn">{msg('Review the suggested dates and costs before saving.', 'সংরক্ষণের আগে প্রস্তাবিত তারিখ ও খরচ পর্যালোচনা করুন।')}</Banner> : null}
      <T>{msg('Advance', 'অগ্রিম')}</T>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        <Button variant={value.mode === 'amount' ? 'primary' : 'outline'} label={msg('Amount', 'পরিমাণ')}
          onPress={() => onChange({ ...value, mode: 'amount', advance: '' })} />
        <Button variant={value.mode === 'bps' ? 'primary' : 'outline'} label={msg('Basis points', 'বেসিস পয়েন্ট')}
          onPress={() => onChange({ ...value, mode: 'bps', advance: '' })} />
      </View>
      <Field label={value.mode === 'amount' ? msg('Advance amount', 'অগ্রিমের পরিমাণ') : msg('Advance (100 basis points = 1%)', 'অগ্রিম (১০০ বেসিস পয়েন্ট = ১%)')}
        value={value.advance} onChangeText={field('advance')} keyboardType={value.mode === 'amount' ? 'decimal-pad' : 'number-pad'} placeholder="0" />
      <Field label={msg('Advance date', 'অগ্রিমের তারিখ')} value={value.advanceDate} onChangeText={field('advanceDate')} placeholder="YYYY-MM-DD" />
      <Field label={msg('Remaining payment date', 'বাকি পেমেন্টের তারিখ')} value={value.remainingDate} onChangeText={field('remainingDate')} placeholder="YYYY-MM-DD" />
    </>
  );
  return (
    <>
      <T>{msg('Leave an unknown amount blank. Enter 0 when no cost applies.', 'অজানা পরিমাণ খালি রাখুন। খরচ না থাকলে ০ লিখুন।')}</T>
      {value.costs.filter((cost) => cost.id !== externalCostId).map((cost) => (
        <View key={cost.id} style={{ gap: 8 }}>
          <T>{orderCostLabel(cost.kind, lang)}</T>
          <Field label={t('costAmount')} value={cost.taka} onChangeText={(text) => changeCost(cost.id, { taka: asciiDigits(text) })} keyboardType="decimal-pad" suffix="৳" />
          <Field label={t('paymentDate')} value={cost.date} onChangeText={(text) => changeCost(cost.id, { date: asciiDigits(text) })} placeholder="YYYY-MM-DD" />
          {cost.kind !== 'supplier_payment' || value.costs.filter((line) => line.kind === 'supplier_payment').length > 1 ? (
            <Button variant="outline" label={msg('Remove cost', 'খরচ সরান')} onPress={() =>
              onChange({ ...value, costs: value.costs.filter((line) => line.id !== cost.id) })} />
          ) : null}
        </View>
      ))}
      <T>{msg('Add a cost', 'খরচ যোগ করুন')}</T>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {(Object.keys(COST_KINDS) as CostKind[]).map((kind) => (
          <Button key={kind} variant="outline" label={orderCostLabel(kind, lang)} disabled={value.costs.length >= 100}
            onPress={() => onChange({ ...value, costs: [...value.costs, { id: newIdempotencyKey(), kind, date: '', taka: '' }] })} />
        ))}
      </View>
    </>
  );
}
