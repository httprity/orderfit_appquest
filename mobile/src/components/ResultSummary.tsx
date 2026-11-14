import { useState } from 'react';
import { Platform, Share } from 'react-native';

import { Banner, Button, Sheet, T } from '@/components/ui';
import { usePrefs } from '@/lib/i18n';

export function ResultSummary({ text }: { text: string }) {
  const { t } = usePrefs();
  const [open, setOpen] = useState(false);
  const [feedback, setFeedback] = useState<'copied' | 'error' | null>(null);

  async function share() {
    setFeedback(null);
    try {
      if (Platform.OS === 'web') {
        await navigator.clipboard.writeText(text);
        setFeedback('copied');
      } else {
        await Share.share({ title: t('shareSummary'), message: text });
      }
    } catch {
      setFeedback('error');
    }
  }

  return (
    <>
      <Button variant="outline" label={t('shareSummary')} onPress={() => { setFeedback(null); setOpen(true); }} />
      <Sheet open={open} closeLabel={t('gotIt')} title={t('shareSummary')} onClose={() => setOpen(false)}>
        <T selectable>{text}</T>
        {feedback ? <Banner tone={feedback === 'copied' ? 'good' : 'warn'}>{t(feedback === 'copied' ? 'summaryCopied' : 'errorGeneric')}</Banner> : null}
        <Button label={t(Platform.OS === 'web' ? 'copySummary' : 'shareResult')} onPress={() => void share()} />
      </Sheet>
    </>
  );
}
