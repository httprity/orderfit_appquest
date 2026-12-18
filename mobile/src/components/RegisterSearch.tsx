import { useEffect, useRef, useState, type ReactNode } from 'react';
import { View, type TextInputInstance } from 'react-native';

import { Banner, Button, Empty, Field, Loading, QueryBoundary } from '@/components/ui';
import { usePrefs, type StringKey } from '@/lib/i18n';

export function useRegisterSearch() {
  const [text, setText] = useState('');
  const [settled, setSettled] = useState('');
  const normalized = text.normalize('NFC').trim();
  const query = normalized ? settled : '';
  const pending = normalized !== query;

  useEffect(() => {
    if (!normalized) return;
    const timer = setTimeout(() => setSettled(normalized), 300);
    return () => clearTimeout(timer);
  }, [normalized]);

  return {
    text,
    query,
    pending,
    setText: (value: string) => {
      if (!value.trim()) setSettled('');
      setText(value);
    },
  };
}

export function RegisterSearch({ label, search }: {
  label: StringKey;
  search: ReturnType<typeof useRegisterSearch>;
}) {
  const { t } = usePrefs();
  const input = useRef<TextInputInstance>(null);
  return (
    <>
      <Field ref={input} label={t(label)} value={search.text} onChangeText={search.setText} autoCapitalize="none"
        autoCorrect={false} returnKeyType="search" maxLength={120} />
      {search.text ? <Button label={t('clearSearch')} variant="outline" onPress={() => {
        search.setText('');
        input.current?.focus();
      }} /> : null}
    </>
  );
}

type RegisterQuery<T> = {
  data: { pages: { items: T[] }[] } | undefined;
  error: unknown;
  isLoading: boolean;
  isFetching: boolean;
  isFetchNextPageError: boolean;
  isFetchingNextPage: boolean;
  hasNextPage: boolean;
  refetch: () => unknown;
  fetchNextPage: () => unknown;
};

export function RegisterResults<T>({ query, search, empty, more, preview, children }: {
  query: RegisterQuery<T>;
  search: ReturnType<typeof useRegisterSearch>;
  empty: ReactNode;
  more: StringKey;
  preview?: number;
  children: (items: T[]) => ReactNode;
}) {
  const { t } = usePrefs();
  if (search.pending || query.isLoading) return <View aria-live="polite"><Loading /></View>;
  return (
    <QueryBoundary q={{ ...query, error: query.isFetchNextPageError ? null : query.error }}>
      {({ pages }) => {
        const items = preview ? pages[0].items.slice(0, preview) : pages.flatMap((page) => page.items);
        if (!items.length) {
          return search.query ? <View aria-live="polite"><Empty title={t('noSearchResults')} /></View> : empty;
        }
        return (
          <>
            {children(items)}
            {!preview && query.isFetchNextPageError ? <Banner tone="warn">{t('errorGeneric')}</Banner> : null}
            {!preview && query.hasNextPage ? (
              <Button label={t(query.isFetchNextPageError ? 'retry' : more)} busy={query.isFetchingNextPage}
                disabled={query.isFetching} onPress={() => void query.fetchNextPage()} />
            ) : null}
          </>
        );
      }}
    </QueryBoundary>
  );
}
