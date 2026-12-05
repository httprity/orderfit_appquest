import catalog from '../../../backend/orderfit_mobile/catalog/sectors.json';

type Sector = {
  label: string;
  costHeads: string[];
  planning: string[];
  examples: string[];
  packaging: { name: string; units: number; price: string }[];
};
export const sectors = catalog as Record<string, Sector>;
export const mockSectorProfiles = new Map<string, string>();
export const defaultSector = Object.keys(sectors)[0];
