import { View } from 'react-native';

import { RegisterResults, RegisterSearch, useRegisterSearch } from '@/components/RegisterSearch';
import { Banner, Button } from '@/components/ui';
import { useCustomerSearch } from '@/lib/api/hooks';
import type { MobileCustomerView } from '@/lib/api/orderfit';
import { usePrefs } from '@/lib/i18n';

export function CustomerPicker({ selectedId, onSelect }: {
  selectedId?: string;
  onSelect: (buyer: MobileCustomerView) => void;
}) {
  const { t } = usePrefs();
  const search = useRegisterSearch();
  const query = useCustomerSearch(search.query);
  return (
    <>
      <RegisterSearch label="searchCustomers" search={search} />
      <RegisterResults query={query} search={search} more="loadMoreCustomers"
        empty={<Banner tone="soft">{t('emptyCustomers')}</Banner>}>
        {(items) => (
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            {items.map((buyer) => <Button key={buyer.id} label={buyer.name}
              variant={buyer.id === selectedId ? 'primary' : 'outline'} onPress={() => onSelect(buyer)} />)}
          </View>
        )}
      </RegisterResults>
    </>
  );
}
