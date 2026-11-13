/**
 * OrderFit API endpoints used by the app. Types come from generated-api.d.ts, which is a
 * copy of web/lib/generated-api.d.ts (regenerate with `python -m orderfit.contracts.export`
 * in backend/ and copy it here; do not edit by hand).
 *
 * Add endpoints here as screens need them. Money stays integer minor units as strings;
 * the app never does financial arithmetic or derives verdicts.
 */
import { get, mutate } from '@/lib/api/client';
import type { BusinessOverviewView, Page_DealView_, SessionView, SignIn } from '@/lib/api/generated-api';

/**
 * Proposed by task BE-01: a mobile sign-in that returns the session token in the body
 * instead of only a cookie. Shape to be confirmed by the Backend role.
 */
export type MobileSession = { readonly token: string; readonly session: SessionView };

export const orderfitApi = {
  signIn: (body: SignIn) => mutate<MobileSession>('/auth/mobile/signin', 'POST', body),
  me: () => get<SessionView>('/auth/me'),
  deals: (businessId: string) => get<Page_DealView_>(`/businesses/${businessId}/deals`),
  overview: (businessId: string) => get<BusinessOverviewView>(`/businesses/${businessId}/overview`),
};
