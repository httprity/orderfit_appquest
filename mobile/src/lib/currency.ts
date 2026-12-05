export const currencies = ['BDT', 'USD', 'EUR', 'GBP', 'INR', 'CNY'] as const;
export type Currency = (typeof currencies)[number];
export type FxQuote = {
  currency: Exclude<Currency, 'BDT'>;
  original_minor: string;
  units_per_bdt: string;
  updated_at: string;
};
export type Rates = { updated: number; rates: Record<Currency, number> };

export function toMinor(value: string): string | null {
  if (!/^(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?$/.test(value)) return null;
  const [whole, fraction = ''] = value.replace(/,/g, '').split('.');
  const minor = (whole + fraction.padEnd(2, '0')).replace(/^0+(?=\d)/, '');
  return minor.length <= 18 ? minor : null;
}
export function decimal(minor: string) {
  const digits = minor.padStart(3, '0');
  return digits.slice(0, -2) + '.' + digits.slice(-2);
}
export function validRates(value: unknown): value is Rates {
  const data = value as Rates | null;
  return (
    !!data &&
    Number.isSafeInteger(data.updated) &&
    data.updated > 0 &&
    data.updated <= Date.now() / 1000 + 300 &&
    data.rates?.BDT === 1 &&
    currencies.every(
      (c) =>
        Number.isFinite(data.rates[c]) &&
        data.rates[c] > 0 &&
        /^(0|[1-9]\d{0,6})(\.\d{1,15})?$/.test(String(data.rates[c])),
    )
  );
}
function ratio(rate: number | string) {
  const [whole, fraction = ''] = String(rate).split('.');
  return [BigInt(whole + fraction), BigInt(10) ** BigInt(fraction.length)];
}

function roundRatio(numerator: bigint, denominator: bigint) {
  return ((numerator * BigInt(2) + denominator) / (denominator * BigInt(2))).toString();
}

/** Bind a dated table once, then convert decimal major-unit amounts, rounding once to cents. */
export function converter(table?: Rates) {
  return function convert(amount: string, from: Currency, to: Currency): string | null {
    const minor = toMinor(amount);
    if (minor === null) return null;
    if (from === to) return decimal(minor);
    if (!table) return null;
    const [f, fd] = ratio(table.rates[from]);
    const [t, td] = ratio(table.rates[to]);
    const denominator = f * td;
    const numerator = BigInt(minor) * t * fd;
    const rounded = roundRatio(numerator, denominator);
    return rounded.length <= 18 ? decimal(rounded) : null;
  };
}

/** Existing orders retain their reviewed rate until a different currency is chosen. */
export function normalizeEntry(amount: string, currency: Currency, rates?: Rates, saved?: FxQuote | null) {
  const original = toMinor(amount);
  if (!original || original === '0') return null;
  if (currency === 'BDT') return { minor: original, quote: null };
  const useSaved = saved?.currency === currency;
  const rate = useSaved ? saved.units_per_bdt : rates?.rates[currency];
  if (!rate) return null;
  const [n, d] = ratio(rate);
  const minor = roundRatio(BigInt(original) * d, n);
  if (minor === '0' || minor.length > 18) return null;
  const quote: FxQuote = {
    currency,
    original_minor: original,
    units_per_bdt: String(rate),
    updated_at: useSaved ? saved.updated_at : new Date(rates!.updated * 1000).toISOString(),
  };
  return { minor, quote };
}
