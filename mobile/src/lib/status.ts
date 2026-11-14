import type { Tone } from '@/components/ui';
import type { DealView } from '@/lib/api/generated-api';
import type { StringKey } from '@/lib/i18n';

/** Presentation mapping of the server's business-workflow state. It is not a financial verdict. */
export function dealStatus(status: DealView['status']): { key: StringKey; tone: Tone } {
  switch (status) {
    case 'ingesting':
      return { key: 'statusDraft', tone: 'neutral' };
    case 'awaiting_confirm':
      return { key: 'statusConfirm', tone: 'warn' };
    case 'computing':
      return { key: 'statusComputing', tone: 'neutral' };
    case 'awaiting_approval':
      return { key: 'statusApproval', tone: 'warn' };
    case 'awaiting_reply':
      return { key: 'statusReply', tone: 'warn' };
    case 'committed':
      return { key: 'statusCommitted', tone: 'good' };
    case 'closed':
      return { key: 'statusClosed', tone: 'neutral' };
    case 'failed':
      return { key: 'statusFailed', tone: 'bad' };
  }
}

export const roleKey = (role: string): StringKey =>
  (({ owner: 'roleOwner', risk_officer: 'roleRisk', commercial_lead: 'roleCommercial', auditor: 'roleAuditor', viewer: 'roleViewer' }) as Record<string, StringKey>)[role] ?? 'roleViewer';
