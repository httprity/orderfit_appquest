import { Banner, Button } from '@/components/ui';
import { usePendingCashCommand, useResumeCashCommand } from '@/lib/api/cash-entries';
import { ApiError } from '@/lib/api/client';
import { formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

/**
 * Shows an unconfirmed cash write and lets the user recover its outcome by replaying it with
 * its original Idempotency-Key. The server returns the original record if it was committed,
 * so recovery never records the money twice. New cash writes are refused until this resolves.
 */
export function PendingCashCommandNotice() {
  const { lang } = usePrefs();
  const pending = usePendingCashCommand();
  const resume = useResumeCashCommand();
  const m = (en: string, bn: string) => (lang === 'bn' ? bn : en);

  if (resume.isSuccess && !pending.data) {
    return <Banner tone="good">{m(
      'The earlier cash entry is confirmed. It was recorded once.',
      'আগের নগদ এন্ট্রি নিশ্চিত হয়েছে। এটি একবারই রেকর্ড হয়েছে।',
    )}</Banner>;
  }
  if (resume.isError && !pending.data && resume.error instanceof ApiError) {
    return <Banner tone="warn">{m(
      'The earlier cash entry was not recorded. You can enter it again.',
      'আগের নগদ এন্ট্রি রেকর্ড হয়নি। আপনি আবার এন্ট্রি দিতে পারেন।',
    )}</Banner>;
  }
  const command = pending.data;
  if (!command) return null;
  const body = command.body as { amount_minor?: string } | null;
  const amount = body?.amount_minor ? ` (${formatMoney(body.amount_minor)})` : '';
  return (
    <>
      <Banner tone="warn">{m(
        `A cash entry${amount} has not been confirmed by the server. Check it before recording another entry.`,
        `একটি নগদ এন্ট্রি${amount} সার্ভারে নিশ্চিত হয়নি। আরেকটি এন্ট্রির আগে এটি যাচাই করুন।`,
      )}</Banner>
      {resume.isError ? (
        <Banner tone="bad">{m(
          'The server could not be reached. Try again when the connection recovers.',
          'সার্ভারে পৌঁছানো যায়নি। সংযোগ ফিরলে আবার চেষ্টা করুন।',
        )}</Banner>
      ) : null}
      <Button variant="outline" label={m('Check earlier entry', 'আগের এন্ট্রি যাচাই করুন')}
        busy={resume.isPending} onPress={() => { if (!resume.isPending) resume.mutate(); }} />
    </>
  );
}
