import { createContext, useContext, useState, type ReactNode } from 'react';

import type { AskResponse } from '@/lib/api/ask';
import type { PaymentDraft } from '@/lib/order-decision';

export type ChatTurn = { question: string; response: AskResponse };
/** Demo-mode turn: answer text plus engine figures for the original and what-if plans. */
export type MockTurn = {
  question: string;
  kind: 'answer' | 'missing' | 'unsupported';
  text: string;
  compare?: { label?: string; rows: readonly { label: string; original: string; whatIf: string; tone?: 'safe' | 'adjust' | 'risk'; originalTone?: 'safe' | 'adjust' | 'risk' }[] };
};
type Draft = { context: string; terms: PaymentDraft };
export type SavedProposal = { evaluationId: string; advanceMinor: string; bps?: number | null; advanceDate: string; remainingDate: string };
type Receipt = {
  customer: string; advance: string; remaining: string;
  pct?: number | null; advanceDate?: string | null; remainingDate?: string | null;
  /** Synthetic demo data: nothing was recorded or sent. */
  demo?: boolean;
};

function useStateForOrder() {
  const [draft, setDraft] = useState<Draft>();
  const [proposal, setProposal] = useState<SavedProposal>();
  const [receipt, setReceipt] = useState<Receipt>();
  const [chats, setChats] = useState<Record<string, ChatTurn[]>>({});
  const [mockChats, setMockChats] = useState<Record<string, MockTurn[]>>({});
  return { draft, setDraft, proposal, setProposal, receipt, setReceipt, chats, setChats, mockChats, setMockChats };
}

const DecisionContext = createContext<ReturnType<typeof useStateForOrder> | null>(null);

export function DecisionProvider({ children }: { children: ReactNode }) {
  const value = useStateForOrder();
  return <DecisionContext.Provider value={value}>{children}</DecisionContext.Provider>;
}

export function useDecisionState() {
  const value = useContext(DecisionContext);
  if (!value) throw new Error('Order decision state requires its route layout');
  return value;
}
