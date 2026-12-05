import { toMinor, type normalizeEntry } from './currency';

export type PackagingItem = { name: string; units: number; unit_minor: string };
export type PackagingEstimate = { items: PackagingItem[]; amount_minor: string };
type Entry = ReturnType<typeof normalizeEntry>;

export function orderCosting(
  revenue: Entry,
  supplier: Entry,
  fabric: string,
  quantity: string,
  packaging: PackagingEstimate | null,
) {
  const other = supplier?.minor ?? '0';
  const sum = (BigInt(other) + BigInt(packaging?.amount_minor ?? 0)).toString();
  const fabricMinor = fabric ? toMinor(fabric) : null;
  const valid =
    sum.length <= 18 &&
    (!quantity || (/^[1-9]\d{0,8}$/.test(quantity) && Number(quantity) <= 100000000)) &&
    (!fabric || (!!fabricMinor && fabricMinor !== '0' && BigInt(fabricMinor) <= BigInt(other)));
  const costing =
    packaging || fabricMinor || quantity || revenue?.quote || supplier?.quote
      ? {
          fabric_minor: fabricMinor,
          quantity: quantity ? Number(quantity) : null,
          revenue_fx: revenue?.quote,
          cost_fx: supplier?.quote,
          ...(packaging ? { packaging: { items: packaging.items, other_supplier_minor: other } } : {}),
        }
      : null;
  return { costMinor: sum === '0' ? null : sum, costing, valid };
}
