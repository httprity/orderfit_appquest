/**
 * Presentation-only formatting of server values. These are string operations, not
 * arithmetic: the server sends integer minor units as strings and the app only inserts the
 * decimal point and digit grouping (lakh/crore style, as in the design).
 */
export function formatMoney(minor: string | null | undefined, currency = 'BDT'): string {
  if (minor == null || !/^-?\d+$/.test(minor)) return '—';
  const negative = minor.startsWith('-');
  const digits = (negative ? minor.slice(1) : minor).padStart(3, '0');
  const whole = digits.slice(0, -2).replace(/^0+(?=\d)/, '');
  const paise = digits.slice(-2);
  const last3 = whole.slice(-3);
  const rest = whole.slice(0, -3);
  const grouped = rest ? `${rest.replace(/\B(?=(\d{2})+(?!\d))/g, ',')},${last3}` : last3;
  const symbol = currency === 'BDT' ? '৳' : `${currency} `;
  return `${negative ? '−' : ''}${symbol}${grouped}${paise === '00' ? '' : `.${paise}`}`;
}

/** "2025-06-18" -> "18 Jun" without Date arithmetic. */
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const MONTHS_BN = ['জানু', 'ফেব', 'মার্চ', 'এপ্রিল', 'মে', 'জুন', 'জুলাই', 'আগ', 'সেপ্টে', 'অক্টো', 'নভে', 'ডিসে'];
const BENGALI_DIGITS = '০১২৩৪৫৬৭৮৯';

export function asciiDigits(value: string): string {
  return value.replace(/[০-৯]/g, (digit) => String(BENGALI_DIGITS.indexOf(digit)));
}

export function formatDay(iso: string | null | undefined, lang: 'bn' | 'en', year = false): string {
  const m = iso?.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!m) return '—';
  const month = (lang === 'bn' ? MONTHS_BN : MONTHS)[parseInt(m[2], 10) - 1];
  if (!month) return '—';
  const day = m[3].replace(/^0(?=\d)/, '');
  const date = `${day} ${month}${year ? ` ${m[1]}` : ''}`;
  return lang === 'bn' ? date.replace(/\d/g, (digit) => BENGALI_DIGITS[parseInt(digit, 10)]) : date;
}

export function formatPercent(value: number): string {
  return `${value}%`;
}
