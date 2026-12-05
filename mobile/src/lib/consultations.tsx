import { createContext, useContext, useState, type ReactNode } from 'react';

export const consultants = [
  { name: 'Nila Rahman', initials: 'NR', specialty: 'Apparel costing', rating: '4.9', hours: [10, 14] },
  { name: 'Arif Sen', initials: 'AS', specialty: 'Export cash flow and FX', rating: '4.8', hours: [11, 15] },
  { name: 'Maya Das', initials: 'MD', specialty: 'Buyer payment terms', rating: '4.9', hours: [9, 13] },
];
export type RequestInput = { snapshot: string; reason: string; consultant: string; slot: string };
type Consultation = RequestInput & { id: string; created: number; outcome: 'Verified' | 'Adjusted' };
interface ConsultationService {
  list(): Consultation[];
  submit(input: RequestInput): Promise<Consultation>;
}
function mockService(): ConsultationService {
  const entries: Consultation[] = [];
  return {
    list: () => [...entries],
    async submit(input) {
      if (
        Date.parse(input.slot) <= Date.now() ||
        entries.some((row) => row.consultant === input.consultant && row.slot === input.slot)
      )
        throw new Error('This slot is unavailable.');
      const record: Consultation = {
        ...input,
        id: String(entries.length + 1),
        created: Date.now(),
        outcome: entries.length % 2 ? 'Adjusted' : 'Verified',
      };
      entries.unshift(record);
      return record;
    },
  };
}
export function status(row: Consultation, now: number) {
  const age = now - row.created;
  return age < 15000 ? 'Pending' : age < 30000 ? 'Under Review' : row.outcome;
}
export function slots(hours: number[], now = new Date()) {
  return [1, 2, 3].flatMap((offset) =>
    hours.map((hour) => {
      const date = new Date(now);
      date.setDate(now.getDate() + offset);
      date.setHours(hour, 0, 0, 0);
      return date.toISOString();
    }),
  );
}
const Context = createContext<{
  service: ConsultationService;
  snapshot: string;
  begin: (s: string) => void;
} | null>(null);
export function ConsultationProvider({ children }: { children: ReactNode }) {
  const [service] = useState(mockService);
  const [snapshot, begin] = useState('');
  return <Context.Provider value={{ service, snapshot, begin }}>{children}</Context.Provider>;
}
export function useConsultations() {
  const context = useContext(Context);
  if (!context) throw new Error('Consultation provider missing');
  return context;
}
