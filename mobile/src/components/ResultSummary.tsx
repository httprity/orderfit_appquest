import { ConsultButton } from "./ConsultButton";
import { useState } from 'react';
import { Share } from 'react-native';

import { Banner, Button, Card, Sheet, T } from '@/components/ui';
import { usePrefs } from '@/lib/i18n';

export function ResultSummary({ text, consult = true }: { text: string; consult?: boolean }) {
  const { t } = usePrefs();
  const [open, setOpen] = useState(false);
  const [shareFailed, setShareFailed] = useState(false);

  async function share() {
    setShareFailed(false);
    try {
      await Share.share({ title: t('shareSummary'), message: text });
    } catch {
      setShareFailed(true);
    }
  }

  return (
    <>
      {consult && <ConsultButton snapshot={text} />}
      <Button variant="outline" label={t('shareSummary')} onPress={() => { setShareFailed(false); setOpen(true); }} />
      <Sheet open={open} closeLabel={t('gotIt')} title={t('shareSummary')} icon="receipt" onClose={() => setOpen(false)}>
        <Card style={{ padding: 12 }}><T selectable>{text}</T></Card>
        {shareFailed && <Banner tone="warn">{t('errorGeneric')}</Banner>}
        <Button label={t('shareResult')} onPress={() => void share()} />
      </Sheet>
    </>
  );
}
