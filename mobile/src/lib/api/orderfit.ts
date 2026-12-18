/**
 * Split between the standalone mobile contracts and legacy screen bindings.
 * See docs/appquest/MOBILE-API.md for the migration inventory.
 *
 * Add endpoints here as screens need them. Money stays integer minor units as strings;
 * the app never does financial arithmetic or derives verdicts.
 */
import { get, mutate, type WriteOptions } from '@/lib/api/client';
import { setWebCsrfToken } from '@/lib/api/client';
import { Platform } from 'react-native';
import type { components as MobileContract } from '@/lib/api/mobile-generated-api';
import type {
  ApprovalRequest,
  ApprovalView,
  BundleView,
  BusinessOverviewView,
  BusinessView,
  CashEventView,
  CashEventCreate,
  ConfirmInputs,
  CreateDeal,
  DealView,
  DealWrite,
  DraftPreparationRequest,
  EvaluateRequest,
  EvaluationResultV1,
  ExecuteRequest,
  ExecutionRun,
  ExpectedVersions,
  ForkRequest,
  ForkView,
  Operation,
  OperationAccepted,
  OptionCatalogue,
  Page_AuditRow_,
  Page_CashEventView_,
  Page_ConstraintsView_,
  Page_DealView_,
  Page_Member_,
  Page_Notification_,
  Page_OfferView_,
  Page_PayeeView_,
  Page_PreparedMessage_,
  PrepareBundle,
  PreparationReview,
  PreparationState,
  PreparedMessage,
  Review,
  ReplyDecision,
  ReplyIntake,
  ReasonCommand,
  Series,
  SnapshotConfirmed,
  StepUp,
  StepUpView,
} from '@/lib/api/screen-types';

type MobileSchema = MobileContract['schemas'];
export type MobileSession = MobileSchema['MobileSession'];
export type MobileSessionView = MobileSchema['SessionView'];
export type MobileCashSettingsInput = MobileSchema['CashSettingsInput'];
export type MobileCashSettingsUpdate = MobileSchema['CashSettingsUpdate'];
export type MobileCashSettingsView = MobileSchema['CashSettingsView'];
export type MobileSignUp = MobileSchema['SignUp'];
export type MobileCustomerView = MobileSchema['CustomerView'];
export type MobileCreateOrder = MobileSchema['CreateOrder'];
export type MobileUpdateOrder = MobileSchema['UpdateOrder'];
export type MobileReopenOrder = MobileSchema['ReopenOrder'];
export type MobileOrderView = MobileSchema['OrderView'];
export type MobileOrderReviewView = MobileSchema['OrderReviewView'];
export type MobileConfirmOrderInputs = MobileSchema['ConfirmOrderInputs'];
export type MobileConfirmedSnapshotView = MobileSchema['ConfirmedSnapshotView'];
export type MobileEvaluateOrderRequest = MobileSchema['EvaluateOrderRequest'];
export type MobileOperationView = MobileSchema['OperationView'];
export type MobileEvaluationView = MobileSchema['EvaluationView'];
export type MobileCashSeriesView = MobileSchema['CashSeriesView'];
export type MobileCounterTermOptionView = MobileSchema['CounterTermOptionView'];
export type MobilePrepareBundleRequest = MobileSchema['PrepareBundleRequest'];
export type MobileBundleView = MobileSchema['BundleView'];
export type MobileStepUpRequest = MobileSchema['StepUpRequest'];
export type MobileStepUpView = MobileSchema['StepUpView'];
export type MobileApproveBundleRequest = MobileSchema['ApproveBundleRequest'];
export type MobileApprovalView = MobileSchema['ApprovalView'];
export type MobileCashPostingView = MobileSchema['CashPostingView'];
export type MobileObligationSummaryView = MobileSchema['ObligationSummaryView'];
export type MobileSettlementView = MobileSchema['SettlementView'];
export type MobileSettlementReceiptView = MobileSchema['SettlementReceiptView'];
export type MobileRecordSettlement = MobileSchema['RecordSettlement'];
export type MobileRecordUnallocatedCash = MobileSchema['RecordUnallocatedCash'];
export type MobileCorrectSettlement = MobileSchema['CorrectSettlement'];
export type MobileExecuteBundleRequest = MobileSchema['ExecuteBundleRequest'];
export type MobileExecutionRunView = MobileSchema['ExecutionRunView'];
export type MobileOrderAcceptanceView = MobileSchema['OrderAcceptanceView'];
export type MobileOrderCancellationView = MobileSchema['OrderCancellationView'];
export type MobileRecordOrderCancellation = MobileSchema['RecordOrderCancellation'];
export type MobileCorrectOrderCancellation = MobileSchema['CorrectOrderCancellation'];
export type MobileCancellationFlowView = MobileSchema['CancellationFlowView'];
export type MobileRecordCancellationFlow = MobileSchema['RecordCancellationFlow'];
export type MobileRecordCancellationFlowPosting = MobileSchema['RecordCancellationFlowPosting'];
export type MobileCancellationFlowPostingReceiptView = MobileSchema['CancellationFlowPostingReceiptView'];
export type MobileCancellationCostStatus = MobileSchema['CancellationCostStatus'];
export type MobileSandboxReceiptView = MobileSchema['SandboxReceiptView'];

export type MobileWhatIfStatus = 'completed' | 'needs_clarification' | 'unsupported' | 'rejected' | 'failed';
export type MobileWhatIfProvenance = 'live' | 'recorded' | 'template' | 'mock';
export type MobileWhatIfScenarioName = 'base' | 'downside' | 'severe';

export interface MobileWhatIfRequest {
  question: string;
  snapshot_id: string;
  expected_input_version: number;
  expected_financial_revision: number;
}

export interface MobileWhatIfNotice {
  code: string;
  message: string;
}

export interface MobileWhatIfLanguageInfo {
  prompt_version: string;
  model?: string | null;
  response_id?: string | null;
  fallback_code?: string | null;
}

export interface MobileWhatIfChange {
  kind: string;
  value: number;
  description: string;
}

export interface MobileWhatIfAssessmentView {
  decision: 'accept_as_is' | 'accept_with_changes' | 'decline_or_renegotiate';
  risk_level: 'safe' | 'conditional' | 'unsafe';
  target_resilience_level: number;
  reason_codes: string[];
  recommended_option_key?: string | null;
  minimum_change?: MobileSchema['MinimumChangeView'] | null;
  baseline: MobileSchema['ScenarioSummaryView'][];
  as_is: MobileCounterTermOptionView;
  counter_terms: MobileCounterTermOptionView[];
  focus_option_key: string;
  focus_series: Partial<Record<MobileWhatIfScenarioName, MobileSchema['CashSeriesPointView'][]>>;
  alerts: MobileSchema['ReviewFinding'][];
  assumptions: string[];
}

export interface MobileWhatIfScenarioComparison {
  scenario: MobileWhatIfScenarioName;
  original_lowest_balance_minor: string;
  updated_lowest_balance_minor: string;
  lowest_balance_change_minor: string;
  original_max_funding_gap_minor: string;
  updated_max_funding_gap_minor: string;
  original_shortage_days: number;
  updated_shortage_days: number;
  original_hard_feasible: boolean;
  updated_hard_feasible: boolean;
}

export interface MobileWhatIfComparisonView {
  original_option_key: string;
  updated_option_key: string;
  original_risk_level: string;
  updated_risk_level: string;
  original_decision: string;
  updated_decision: string;
  original_profit_minor: string;
  updated_profit_minor: string;
  scenarios: MobileWhatIfScenarioComparison[];
}

export interface MobileWhatIfResponse {
  schema_version: 'agent.whatif.v1';
  status: MobileWhatIfStatus;
  provenance: MobileWhatIfProvenance;
  language: MobileWhatIfLanguageInfo;
  interpretation: string[];
  applied_changes: MobileWhatIfChange[];
  clarification?: string | null;
  unsupported_reason?: string | null;
  error?: MobileWhatIfNotice | null;
  engine_version?: string | null;
  original_snapshot_sha256?: string | null;
  scenario_snapshot_sha256?: string | null;
  original?: MobileWhatIfAssessmentView | null;
  updated?: MobileWhatIfAssessmentView | null;
  comparison?: MobileWhatIfComparisonView | null;
  explanation: string[];
  explanation_provenance: 'template';
  short_summary?: string | null;
  warnings: MobileWhatIfNotice[];
}

function registerPath(path: string, q: string, cursor: string | null) {
  const params = new URLSearchParams();
  if (q) params.set('q', q);
  if (cursor) params.set('cursor', cursor);
  const query = params.toString();
  return query ? `${path}?${query}` : path;
}

export const orderfitApi = {
  signUp: (body: MobileSignUp) => mutate<MobileSessionView>('/auth/mobile/signup', 'POST', body),
  signIn: async (body: MobileSchema['SignIn']): Promise<MobileSession | MobileSchema['WebSession']> => {
    setWebCsrfToken(null);
    if (Platform.OS !== 'web') return mutate<MobileSession>('/auth/mobile/signin', 'POST', body);
    const result = await mutate<MobileSchema['WebSession']>('/auth/web/signin', 'POST', body);
    setWebCsrfToken(result.csrf_token);
    return result;
  },
  me: async () => {
    if (Platform.OS !== 'web') return get<MobileSessionView>('/auth/me');
    const result = await get<MobileSchema['WebSession']>('/auth/web/session');
    setWebCsrfToken(result.csrf_token);
    return result.session;
  },
  signOut: (token?: string) => Platform.OS === 'web'
    ? mutate<void>('/auth/web/signout', 'POST', undefined)
    : mutate<void>(
        '/auth/signout',
        'POST',
        undefined,
        token ? { headers: { Authorization: `Bearer ${token}` } } : undefined,
      ),
  cashSettings: (b: string) => get<MobileCashSettingsView>(`/businesses/${b}/cash-settings`),
  saveCashSettings: (b: string, body: MobileCashSettingsUpdate) =>
    mutate<MobileCashSettingsView>(`/businesses/${b}/cash-settings`, 'PATCH', body),
  searchCustomers: (b: string, q: string, cursor: string | null, signal: AbortSignal) =>
    get<MobileSchema['CustomerPage']>(registerPath(`/businesses/${b}/customers/search`, q, cursor), signal),
  searchCashPostings: (b: string, q: string, cursor: string | null, signal: AbortSignal) =>
    get<MobileSchema['CashPostingPage']>(registerPath(`/businesses/${b}/cash-postings/search`, q, cursor), signal),
  createCustomer: (b: string, body: MobileSchema['CreateCustomer'], options?: WriteOptions) =>
    mutate<MobileCustomerView>(`/businesses/${b}/customers`, 'POST', body, options),
  createOrder: (b: string, body: MobileCreateOrder, o?: WriteOptions) => mutate<MobileOrderView>(`/businesses/${b}/orders`, 'POST', body, o),
  orders: (b: string, q: string, cursor: string | null, signal: AbortSignal) => get<MobileSchema['OrderPage']>(
    registerPath(`/businesses/${b}/orders`, q, cursor), signal,
  ),
  order: (b: string, id: string) => get<MobileOrderView>(`/businesses/${b}/orders/${id}`),
  updateOrder: (b: string, id: string, body: MobileUpdateOrder, o?: WriteOptions) =>
    mutate<MobileOrderView>(`/businesses/${b}/orders/${id}`, 'PATCH', body, o),
  reopenOrder: (b: string, id: string, body: MobileReopenOrder, o?: WriteOptions) =>
    mutate<MobileOrderView>(`/businesses/${b}/orders/${id}/reopen-for-review`, 'POST', body, o),
  acceptOrder: (b: string, id: string, body: MobileSchema['AcceptOrder'], o?: WriteOptions) =>
    mutate<MobileSchema['OrderAcceptanceView']>(`/businesses/${b}/orders/${id}/accept`, 'POST', body, o),
  orderCancellations: (b: string, id: string) =>
    get<MobileOrderCancellationView[]>(`/businesses/${b}/orders/${id}/cancellations`),
  recordOrderCancellation: (
    b: string,
    id: string,
    body: MobileRecordOrderCancellation,
    o?: WriteOptions,
  ) => mutate<MobileOrderCancellationView>(`/businesses/${b}/orders/${id}/cancellations`, 'POST', body, o),
  cheques: (b: string) => get<MobileSchema['ChequeView'][]>(`/businesses/${b}/cheques`),
  reconcileCheque: (
    b: string,
    chequeId: string,
    body: MobileSchema['ReconcileCheque'],
    o?: WriteOptions,
  ) => mutate<MobileSchema['ChequeView']>(`/businesses/${b}/cheques/${chequeId}/reconcile`, 'POST', body, o),
  correctOrderCancellation: (
    b: string,
    id: string,
    cancellationId: string,
    body: MobileCorrectOrderCancellation,
    o?: WriteOptions,
  ) =>
    mutate<MobileOrderCancellationView>(
      `/businesses/${b}/orders/${id}/cancellations/${cancellationId}/corrections`,
      'POST',
      body,
      o,
    ),
  cancellationFlows: (b: string) =>
    get<MobileCancellationFlowView[]>(`/businesses/${b}/cancellation-flows`),
  recordCancellationFlowPosting: (
    b: string,
    flowId: string,
    body: MobileRecordCancellationFlowPosting,
    o?: WriteOptions,
  ) => mutate<MobileCancellationFlowPostingReceiptView>(`/businesses/${b}/cancellation-flows/${flowId}/postings`, 'POST', body, o),
  orderCoverageRequirement: (b: string, id: string) =>
    get<MobileSchema['OrderCoverageRequirementView']>(`/businesses/${b}/orders/${id}/coverage-requirement`),
  orderReview: (b: string, id: string) => get<MobileOrderReviewView>(`/businesses/${b}/orders/${id}/review`),
  confirmOrder: (b: string, id: string, body: MobileConfirmOrderInputs, o?: WriteOptions) =>
    mutate<MobileConfirmedSnapshotView>(`/businesses/${b}/orders/${id}/confirm`, 'POST', body, o),
  evaluateOrder: (b: string, id: string, body: MobileEvaluateOrderRequest, o?: WriteOptions) =>
    mutate<MobileOperationView>(`/businesses/${b}/orders/${id}/evaluations`, 'POST', body, o),
  previewOrderWhatIf: (b: string, id: string, body: MobileWhatIfRequest) =>
    mutate<MobileWhatIfResponse>(`/businesses/${b}/orders/${id}/whatifs`, 'POST', body),
  orderOperations: (b: string, id: string) =>
    get<MobileOperationView[]>(`/businesses/${b}/orders/${id}/operations`),
  mobileOperation: (b: string, operationId: string, signal?: AbortSignal) =>
    get<MobileOperationView>(`/businesses/${b}/operations/${operationId}`, signal),
  resumeOperation: (b: string, operationId: string) =>
    mutate<MobileOperationView>(`/businesses/${b}/operations/${operationId}/resume`, 'POST', undefined),
  mobileEvaluation: (b: string, evaluationId: string) =>
    get<MobileEvaluationView>(`/businesses/${b}/evaluations/${evaluationId}`),
  mobileSeries: (b: string, evaluationId: string, optionKey: string, scenario: 'base' | 'downside' | 'severe' = 'base') =>
    get<MobileCashSeriesView>(`/businesses/${b}/evaluations/${evaluationId}/series?option_key=${encodeURIComponent(optionKey)}&scenario=${scenario}`),
  mobilePrepareBundle: (b: string, orderId: string, body: MobilePrepareBundleRequest, o?: WriteOptions) =>
    mutate<MobileBundleView>(`/businesses/${b}/orders/${orderId}/bundles`, 'POST', body, o),
  mobileOrderBundles: (b: string, orderId: string) =>
    get<MobileBundleView[]>(`/businesses/${b}/orders/${orderId}/bundles`),
  mobileBundle: (b: string, bundleId: string) =>
    get<MobileBundleView>(`/businesses/${b}/bundles/${bundleId}`),
  mobileStepUp: (body: MobileStepUpRequest) =>
    mutate<MobileStepUpView>('/auth/step-up', 'POST', body),
  mobileApproveBundle: (b: string, bundleId: string, body: MobileApproveBundleRequest, o?: WriteOptions) =>
    mutate<MobileApprovalView>(`/businesses/${b}/bundles/${bundleId}/approvals`, 'POST', body, o),
  mobileObligations: (b: string, cursor: string | null, orderId?: string, signal?: AbortSignal) => {
    const query = new URLSearchParams();
    if (cursor) query.set('cursor', cursor);
    if (orderId) query.set('order_id', orderId);
    const suffix = query.size ? `?${query}` : '';
    return get<MobileSchema['ObligationSummaryPage']>(`/businesses/${b}/obligations/search${suffix}`, signal);
  },
  cashObligationHistory: (b: string, cursor: string | null, signal?: AbortSignal) => {
    const suffix = cursor ? `?cursor=${encodeURIComponent(cursor)}` : '';
    return get<MobileSchema['CashObligationPage']>(`/businesses/${b}/cash-obligations/history${suffix}`, signal);
  },
  recordSettlement: (b: string, obligationId: string, body: MobileRecordSettlement, o?: WriteOptions) =>
    mutate<MobileSettlementReceiptView>(`/businesses/${b}/obligations/${obligationId}/settlements`, 'POST', body, o),
  recordUnallocatedCash: (b: string, body: MobileRecordUnallocatedCash, o?: WriteOptions) =>
    mutate<MobileCashPostingView>(`/businesses/${b}/cash-postings/unallocated`, 'POST', body, o),
  correctSettlement: (b: string, settlementId: string, body: MobileCorrectSettlement, o?: WriteOptions) =>
    mutate<MobileSettlementReceiptView>(`/businesses/${b}/settlements/${settlementId}/corrections`, 'POST', body, o),
  mobileExecuteBundle: (b: string, bundleId: string, body: MobileExecuteBundleRequest, o?: WriteOptions) =>
    mutate<MobileExecutionRunView>(`/businesses/${b}/bundles/${bundleId}/execute`, 'POST', body, o),
  mobileExecutionRun: (b: string, runId: string) =>
    get<MobileExecutionRunView>(`/businesses/${b}/execution-runs/${runId}`),
  deals: (businessId: string) => get<Page_DealView_>(`/businesses/${businessId}/deals`),
  business: (b: string) => get<BusinessView>(`/businesses/${b}/profile`),
  overview: (businessId: string) => get<BusinessOverviewView>(`/businesses/${businessId}/overview`),
  deal: (b: string, id: string) => get<DealView>(`/businesses/${b}/deals/${id}`),
  createDeal: (b: string, body: CreateDeal, o?: WriteOptions) => mutate<DealView>(`/businesses/${b}/deals`, 'POST', body, o),
  reopen: (b: string, id: string, body: ReasonCommand, o?: WriteOptions) => mutate<DealView>(`/businesses/${b}/deals/${id}/reopen-for-review`, 'POST', body, o),
  writeDeal: (b: string, id: string, body: DealWrite, o?: WriteOptions) =>
    mutate<DealView>(`/businesses/${b}/deals/${id}`, 'PATCH', body, o),
  confirm: (b: string, id: string, body: ConfirmInputs, o?: WriteOptions) =>
    mutate<SnapshotConfirmed>(`/businesses/${b}/deals/${id}/confirm`, 'POST', body, o),
  review: (b: string, id: string) =>
    get<Review>(`/businesses/${b}/deals/${id}/review`),
  evaluate: (b: string, id: string, body: EvaluateRequest, o?: WriteOptions) =>
    mutate<OperationAccepted>(`/businesses/${b}/deals/${id}/evaluations`, 'POST', body, o),
  evaluation: (b: string, evaluationId: string) => get<EvaluationResultV1>(`/businesses/${b}/evaluations/${evaluationId}`),
  catalogue: (b: string, evaluationId: string) => get<OptionCatalogue>(`/businesses/${b}/evaluations/${evaluationId}/catalogue`),
  series: (b: string, evaluationId: string, optionKey: string, scenario: string) =>
    get<Series>(`/businesses/${b}/evaluations/${evaluationId}/series?option_key=${encodeURIComponent(optionKey)}&scenario=${scenario}`),
  execution: (b: string, id: string) => get<ExecutionRun>(`/businesses/${b}/execution-runs/${id}`),
  operation: (b: string, id: string) => get<Operation>(`/businesses/${b}/operations/${id}`),
  fork: (b: string, id: string, body: ForkRequest, o?: WriteOptions) =>
    mutate<OperationAccepted>(`/businesses/${b}/deals/${id}/whatifs`, 'POST', body, o),
  whatif: (b: string, forkId: string) => get<ForkView>(`/businesses/${b}/whatifs/${forkId}`),
  applyWhatif: (b: string, forkId: string, body: ExpectedVersions, o?: WriteOptions) =>
    mutate<DealView>(`/businesses/${b}/whatifs/${forkId}/apply`, 'POST', body, o),
  prepareBundle: (b: string, id: string, body: PrepareBundle, o?: WriteOptions) =>
    mutate<BundleView>(`/businesses/${b}/deals/${id}/bundles`, 'POST', body, o),
  stepUp: (body: StepUp, o?: WriteOptions) => mutate<StepUpView>('/auth/step-up', 'POST', body, o),
  approve: (b: string, bundleId: string, body: ApprovalRequest, o?: WriteOptions) =>
    mutate<ApprovalView>(`/businesses/${b}/bundles/${bundleId}/approvals`, 'POST', body, o),
  execute: (b: string, bundleId: string, body: ExecuteRequest, o?: WriteOptions) =>
    mutate<OperationAccepted>(`/businesses/${b}/bundles/${bundleId}/execute`, 'POST', body, o),
  draft: (b: string, id: string, body: DraftPreparationRequest, o?: WriteOptions) => mutate<OperationAccepted>(`/businesses/${b}/deals/${id}/drafts`, 'POST', body, o),
  intakeReply: (b: string, id: string, body: ReplyIntake, o?: WriteOptions) => mutate<OperationAccepted>(`/businesses/${b}/deals/${id}/replies`, 'POST', body, o),
  reviewReply: (b: string, id: string, replyId: string, body: ReplyDecision, o?: WriteOptions) => mutate<Review>(`/businesses/${b}/deals/${id}/replies/${replyId}/review`, 'POST', body, o),
  preparation: (b: string, id: string) => get<PreparationState>(`/businesses/${b}/deals/${id}/preparation`),
  messages: (b: string, id: string) => get<Page_PreparedMessage_>(`/businesses/${b}/deals/${id}/messages`),
  reviewMessage: (b: string, messageId: string, body: PreparationReview, o?: WriteOptions) =>
    mutate<PreparedMessage>(`/businesses/${b}/messages/${messageId}/review`, 'POST', body, o),
  cashFlow: (b: string) => get<Series>(`/businesses/${b}/cash-flow`),
  cashEvents: (b: string) => get<Page_CashEventView_>(`/businesses/${b}/cash-events`),
  createCashEvent: (b: string, body: CashEventCreate, o?: WriteOptions) =>
    mutate<CashEventView>(`/businesses/${b}/cash-events`, 'POST', body, o),
  constraints: (b: string) => get<Page_ConstraintsView_>(`/businesses/${b}/constraints`),
  members: (b: string) => get<Page_Member_>(`/businesses/${b}/members`),
  payees: (b: string) => get<Page_PayeeView_>(`/businesses/${b}/payees`),
  offers: (b: string) => get<Page_OfferView_>(`/businesses/${b}/financing-offers`),
  audit: (b: string) => get<Page_AuditRow_>(`/businesses/${b}/audit`),
  notifications: (b: string) => get<Page_Notification_>(`/businesses/${b}/notifications`),
};
