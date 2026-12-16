import { useRef, useState } from 'react';

import { Banner, Button, Card, Field } from '@/components/ui';
import { ApiError, NetworkError } from '@/lib/api/client';
import { useCreateCustomer } from '@/lib/api/hooks';
import type { MobileCustomerView } from '@/lib/api/orderfit';
import { usePrefs } from '@/lib/i18n';

export function AddBuyer({ open, setOpen, onCreated }: {
  open: boolean;
  setOpen: (open: boolean) => void;
  onCreated?: (buyer: MobileCustomerView) => void;
}) {
  const { t } = usePrefs();
  const [name, setName] = useState('');
  const saving = useRef(false);
  const create = useCreateCustomer();
  const trimmed = name.trim();
  const valid = trimmed.length > 0 && !/[\u0000-\u001f\u007f]/.test(trimmed);

  if (!open) {
    return <Button label={t('addBuyer')} variant="outline" onPress={() => setOpen(true)} />;
  }

  function close() {
    setName('');
    create.reset();
    setOpen(false);
  }

  return (
    <Card>
      <Field
        label={t('buyerName')}
        value={name}
        maxLength={120}
        editable={!create.isPending}
        onChangeText={(value) => { setName(value); create.reset(); }}
      />
      {create.isError ? (
        <Banner tone="bad">{create.error instanceof NetworkError
          ? t('errorNetwork')
          : create.error instanceof ApiError ? create.error.message : t('errorGeneric')}</Banner>
      ) : null}
      <Button label={t('saveBuyer')} busy={create.isPending} disabled={!valid} onPress={() => {
        if (!valid || saving.current) return;
        saving.current = true;
        void create.mutateAsync(trimmed).then(
          (buyer) => { onCreated?.(buyer); close(); },
          () => { /* The mutation state displays the error and preserves the input. */ },
        ).finally(() => { saving.current = false; });
      }} />
      <Button label={t('cancel')} variant="outline" disabled={create.isPending} onPress={close} />
    </Card>
  );
}
