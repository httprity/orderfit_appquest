import { ConsultButton } from "./ConsultButton";
import { useState } from 'react';
import { Platform, Share } from 'react-native';

import { Banner, Button, Card, Sheet, T } from '@/components/ui';
import { usePrefs } from '@/lib/i18n';

export function ResultSummary({ text, consult = true }: { text: string; consult?: boolean }) {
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
      {consult && <ConsultButton snapshot={text} />}
      <Button variant="outline" label={t('shareSummary')} onPress={() => { setFeedback(null); setOpen(true); }} />
      <Sheet open={open} closeLabel={t('gotIt')} title={t('shareSummary')} icon="receipt" onClose={() => setOpen(false)}>
        <Card style={{ padding: 12 }}><T selectable>{text}</T></Card>
        {feedback ? <Banner tone={feedback === 'copied' ? 'good' : 'warn'}>{t(feedback === 'copied' ? 'summaryCopied' : 'errorGeneric')}</Banner> : null}
        <Button label={t(Platform.OS === 'web' ? 'copySummary' : 'shareResult')} onPress={() => void share()} />
      </Sheet>
    </>
  );
}
