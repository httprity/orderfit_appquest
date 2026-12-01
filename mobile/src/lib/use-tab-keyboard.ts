import { useState } from 'react';
import { Platform, type ViewProps } from 'react-native';

const moveFocus: NonNullable<ViewProps['onKeyDown']> = (event) => {
  const keyEvent = event.nativeEvent;
  if (!(keyEvent instanceof KeyboardEvent) || !(event.currentTarget instanceof HTMLElement) || !(event.target instanceof HTMLElement)) return;
  if (keyEvent.altKey || keyEvent.ctrlKey || keyEvent.metaKey || keyEvent.shiftKey) return;
  if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(keyEvent.key)) return;
  const tabs = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('[role="tab"]:not([aria-disabled="true"])'));
  const index = tabs.indexOf(event.target);
  if (index < 0) return;
  let next = 0;
  if (keyEvent.key === 'End') next = tabs.length - 1;
  if (keyEvent.key === 'ArrowRight') next = (index + 1) % tabs.length;
  if (keyEvent.key === 'ArrowLeft') next = (index + tabs.length - 1) % tabs.length;
  event.preventDefault();
  tabs[next].focus();
};

/** Tab enters the selected item. Arrows move focus without changing routes or preferences. */
export function useTabKeyboard() {
  const [focused, setFocused] = useState<string | null>(null);
  const listProps = Platform.OS === 'web' ? { onKeyDown: moveFocus } : {};
  function itemProps(key: string, selected: boolean) {
    if (Platform.OS !== 'web') return {};
    return {
      tabIndex: ((focused === null ? selected : focused === key) ? 0 : -1) as 0 | -1,
      onFocus: () => setFocused(key),
      onBlur: () => setFocused(null),
    };
  }
  return { listProps, itemProps };
}
