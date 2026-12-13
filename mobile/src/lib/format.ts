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

/** Bangla digits in Bangla mode, unchanged in English. Display only: input parsing uses asciiDigits. */
export function localDigits(text: string, lang: 'bn' | 'en'): string {
  return lang === 'bn' ? text.replace(/[0-9]/g, (digit) => BENGALI_DIGITS[digit.charCodeAt(0) - 48]) : text;
}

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

/** Current business calendar date in Bangladesh (UTC+06:00) as YYYY-MM-DD. */
export function bangladeshToday(nowMs = Date.now()): string {
  return new Date(nowMs + 6 * 3600_000).toISOString().slice(0, 10);
}

/** Validates real ISO calendar dates within the engine's supported 2000..2100 window. */
export function isRealCalendarDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  if (value < '2000-01-01' || value > '2100-12-31') return false;
  const parsed = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

/** Validates actual cash dates: real calendar date on or before Bangladesh business today. */
export function isActualCashDate(value: string, today = bangladeshToday()): boolean {
  return isRealCalendarDate(value) && value <= today;
}
