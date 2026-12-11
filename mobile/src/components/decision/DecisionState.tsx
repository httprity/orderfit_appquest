import { createContext, useContext, useState, type ReactNode } from 'react';

import type { AskResponse } from '@/lib/api/ask';
import type { PaymentDraft } from '@/lib/order-decision';

export type ChatTurn = { question: string; response: AskResponse };
type Draft = { context: string; terms: PaymentDraft };
export type SavedProposal = { evaluationId: string; advanceMinor: string; bps?: number | null; advanceDate: string; remainingDate: string };
type Receipt = { customer: string; advance: string; remaining: string };

function useStateForOrder() {
  const [draft, setDraft] = useState<Draft>();
  const [proposal, setProposal] = useState<SavedProposal>();
  const [receipt, setReceipt] = useState<Receipt>();
  const [chats, setChats] = useState<Record<string, ChatTurn[]>>({});
  return { draft, setDraft, proposal, setProposal, receipt, setReceipt, chats, setChats };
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
