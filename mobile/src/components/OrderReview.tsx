import { useRef, useState } from 'react';
import { Pressable } from 'react-native';

import { ApiError, newIdempotencyKey } from '@/lib/api/client';
import type { DealView } from '@/lib/api/generated-api';
import { useConfirmEvaluation, useOrderReview } from '@/lib/api/hooks';
import { useCustomerNames } from '@/lib/api/names';
import { formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
import { Banner, Button, Card, QueryBoundary, SummaryRow, T } from '@/components/ui';

export function OrderReview({ deal, writable }: { deal: DealView; writable: boolean }) {
  const { t, lang, colors } = usePrefs();
  const customers = useCustomerNames();
  const review = useOrderReview(deal);
  const evaluate = useConfirmEvaluation(deal);
  const [acknowledged, setAcknowledged] = useState<string | null>(null);
  const commands = useRef<{ hash: string; confirmKey: string; evaluateKey: string } | null>(null);
  const input = deal.inputs;
  return (
    <QueryBoundary q={review}>
      {(r) => {
        const hash = r.snapshot_hash;
        const warnings = r.findings.some((finding) => !finding.blocking);
        const blocked = r.findings.some((finding) => finding.blocking);
        return (
          <>
            <T style={{ color: colors.accentInk }}>{t('reviewInputs')}</T>
            <Card style={{ padding: 0 }}>
              <SummaryRow label={t('buyer')} value={customers[input.customer_id ?? ''] ?? t('noBuyer')} />
              <SummaryRow label={t('orderValue')} value={formatMoney(input.order_value_minor, deal.currency)} />
              <SummaryRow label={t('dateOrder')} value={formatDay(input.order_date, lang, true)} />
              <SummaryRow label={t('deliveryDate')} value={formatDay(input.delivery_date, lang, true)} />
              <SummaryRow label={t('dueDate')} value={input.payment_days == null ? '—' : String(input.payment_days) + ' ' + t('day')} />
              <SummaryRow label={t('openingCash')} value={formatMoney(input.opening_cash_minor, deal.currency)} />
              <SummaryRow label={t('minReserve')} value={formatMoney(input.reserve_minor, deal.currency)} last />
              {input.costs.map((cost) => <SummaryRow key={cost.cost_key} label={formatDay(cost.event_date, lang)} value={formatMoney(cost.amount_minor, deal.currency)} />)}
            </Card>
            {r.findings.map((finding, index) => <Banner key={finding.code + index} tone={finding.blocking ? 'bad' : 'warn'}>{finding.message}</Banner>)}
            {!writable ? <Banner tone="soft">{t('riskOnly')}</Banner> : null}
            {writable && warnings && hash ? (
              <Pressable accessibilityRole="checkbox" aria-checked={acknowledged === hash} accessibilityState={{ checked: acknowledged === hash }} onPress={() => setAcknowledged(acknowledged === hash ? null : hash)} style={{ minHeight: 48, justifyContent: 'center' }}>
                <T style={{ color: colors.accentInk }}>{acknowledged === hash ? '☑' : '☐'} {t('confirmWarnings')}</T>
              </Pressable>
            ) : null}
            {evaluate.error ? <Banner tone="bad">{t(evaluate.error instanceof ApiError && evaluate.error.status === 409 ? 'conflict' : 'errorGeneric')}</Banner> : null}
            {writable ? <Button label={t('confirmEvaluate')} busy={evaluate.isPending} disabled={!hash || blocked || (warnings && acknowledged !== hash)} onPress={() => {
              if (!hash) return;
              if (commands.current?.hash !== hash) commands.current = { hash, confirmKey: newIdempotencyKey(), evaluateKey: newIdempotencyKey() };
              evaluate.mutate({ review: r, confirmKey: commands.current.confirmKey, evaluateKey: commands.current.evaluateKey });
            }} /> : null}
          </>
        );
      }}
    </QueryBoundary>
  );
}
