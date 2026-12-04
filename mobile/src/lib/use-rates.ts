import { useQuery } from '@tanstack/react-query';
import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';
import { get } from '@/lib/api/client';
import { config } from '@/lib/config';
import { converter, currencies, validRates, type Currency } from './currency';

const key = 'orderfit.reference-rates.v1';
const day = 86400;
async function load() {
  let cached: unknown;
  try {
    const raw = Platform.OS === 'web' ? localStorage.getItem(key) : await SecureStore.getItemAsync(key);
    cached = raw && JSON.parse(raw);
  } catch {
    /* Storage may be unavailable. */
  }
  if (validRates(cached) && cached.updated + day > Date.now() / 1000) return { ...cached, cached: true };
  try {
    let data: unknown;
    if (config.dataMode === 'mock') {
      const response = await fetch('https://open.er-api.com/v6/latest/BDT', {
        signal: AbortSignal.timeout(8000),
      });
      if (!response.ok) throw new Error();
      const body = await response.json();
      if (body.result !== 'success' || body.base_code !== 'BDT') throw new Error();
      data = { updated: body.time_last_update_unix, rates: body.rates };
    } else data = await get('/exchange-rates');
    if (!validRates(data)) throw new Error();
    const rates = data;
    const compact = { ...rates, rates: Object.fromEntries(currencies.map((c) => [c, rates.rates[c]])) };
    try {
      const raw = JSON.stringify(compact);
      if (Platform.OS === 'web') localStorage.setItem(key, raw);
      else await SecureStore.setItemAsync(key, raw);
    } catch {
      /* A live table still works for this session. */
    }
    return { ...rates, cached: rates.updated + day <= Date.now() / 1000 };
  } catch {
    if (validRates(cached)) return { ...cached, cached: true };
    throw new Error('Rates unavailable. Connect to the internet to download the first table.');
  }
}
/** Convert using the same validated local cache as the converter and order entry. */
export async function convert(amount: string, from: Currency, to: Currency) {
  return converter(from === to ? undefined : await load())(amount, from, to);
}

export function useRates(enabled = true) {
  return useQuery({ queryKey: ['reference-rates'], queryFn: load, enabled, staleTime: 60000, retry: false });
}
