/**
 * Release feature availability against the standalone mobile API.
 *
 * In "mock" mode, preview-only features (Order Fitting, Advance Policy, legacy registers,
 * buyer reply threads, and Applink Plan previews) remain enabled for development.
 * In "live" mode, only capabilities backed by mounted standalone endpoints are available;
 * unmounted capabilities explicitly report unavailability instead of calling legacy routes
 * or substituting mock data.
 */
export type FeatureKey =
  | 'orders'
  | 'customers'
  | 'cashSettings'
  | 'orderReview'
  | 'orderEvaluation'
  | 'orderAcceptance'
  | 'settlements'
  | 'bundleApproval'
  | 'documentExtraction'
  | 'orderFitting'
  | 'advancePolicy'
  | 'buyerReplies'
  | 'messageThreads'
  | 'overview'
  | 'cashFlow'
  | 'cashEvents'
  | 'payees'
  | 'offers'
  | 'members'
  | 'audit'
  | 'notifications'
  | 'applinkPlan'
  | 'consultations'
  | 'reportPurchase'
  | 'designShowcase';

const LIVE_AVAILABLE: Record<FeatureKey, boolean> = {
  orders: true,
  customers: true,
  cashSettings: true,
  orderReview: true,
  orderEvaluation: true,
  orderAcceptance: true,
  settlements: true,
  bundleApproval: true,
  documentExtraction: false,
  orderFitting: false,
  advancePolicy: false,
  buyerReplies: false,
  messageThreads: false,
  overview: false,
  cashFlow: false,
  cashEvents: false,
  payees: false,
  offers: false,
  members: false,
  audit: false,
  notifications: false,
  applinkPlan: true,
  // Simulated consultant service, mock-only CaaS report billing and the design showcase have no
  // production backing; they stay available to development builds only.
  consultations: false,
  reportPurchase: false,
  designShowcase: false,
};

export function featureAvailability(mode: 'mock' | 'live'): Record<FeatureKey, boolean> {
  if (mode === 'live') return { ...LIVE_AVAILABLE };
  return {
    orders: true,
    customers: true,
    cashSettings: true,
    orderReview: true,
    orderEvaluation: true,
    orderAcceptance: true,
    settlements: true,
    bundleApproval: true,
    documentExtraction: false,
    orderFitting: true,
    advancePolicy: true,
    buyerReplies: true,
    messageThreads: true,
    overview: true,
    cashFlow: true,
    cashEvents: true,
    payees: true,
    offers: true,
    members: true,
    audit: true,
    notifications: true,
    applinkPlan: true,
    consultations: true,
    reportPurchase: true,
    designShowcase: true,
  };
}

export function isFeatureAvailable(feature: FeatureKey, mode: 'mock' | 'live'): boolean {
  return featureAvailability(mode)[feature];
}
