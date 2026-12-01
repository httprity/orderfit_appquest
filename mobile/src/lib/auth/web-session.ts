/** Tab session for Expo web. Survives a reload and ends when the tab closes. */

export const WEB_SESSION_KEY = 'orderfit.session';

type WebSessionStorage = {
  getItem: (key: string) => string | null;
  setItem: (key: string, value: string) => void;
  removeItem: (key: string) => void;
};

export function readWebSessionToken(storage: Pick<WebSessionStorage, 'getItem'> | null): string | null {
  if (!storage) return null;
  try {
    const value = storage.getItem(WEB_SESSION_KEY);
    return value && value.length > 0 ? value : null;
  } catch {
    return null;
  }
}

export function writeWebSessionToken(storage: WebSessionStorage | null, token: string): void {
  if (!storage || token.length === 0) return;
  try {
    storage.setItem(WEB_SESSION_KEY, token);
  } catch {
    // A blocked storage API still leaves the in-memory token for this page load.
  }
}

export function clearWebSessionToken(storage: Pick<WebSessionStorage, 'removeItem'> | null): void {
  if (!storage) return;
  try {
    storage.removeItem(WEB_SESSION_KEY);
  } catch {
    // The in-memory token is cleared by the caller even if the browser refuses the write.
  }
}
