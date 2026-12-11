import { isFeatureAvailable } from '@/lib/api/availability';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocalSearchParams, useRouter, Redirect } from 'expo-router';
import { useRef, useState } from 'react';

import { Banner, Button, Card, CheckboxCard, Field, QueryBoundary, Screen, T } from '@/components/ui';
import { applinkApi, type ReportPurchase } from '@/lib/api/applink';
import { ApiError, newIdempotencyKey } from '@/lib/api/client';
import { useBusinessId, useRole } from '@/lib/api/hooks';
import { config } from '@/lib/config';
import { saveReportPdf } from '@/lib/report-file';

/** Not backed in production builds: redirect instead of showing simulated content. */
export default function PayRoute() {
  if (!isFeatureAvailable('reportPurchase', config.dataMode)) return <Redirect href="/" />;
  return <Pay />;
}

function Pay() {
  const { evaluationId } = useLocalSearchParams<{ evaluationId?: string }>();
  const business = useBusinessId();
  return (
    <Screen title="Decision report PDF" back>
      {config.dataMode === 'mock' ? (
        <Banner tone="soft">Connect to the OrderFit API to use test carrier billing.</Banner>
      ) : evaluationId ? (
        <RevisionPurchase key={business + ':' + evaluationId} business={business} evaluation={evaluationId} />
      ) : <PurchaseHistory business={business} />}
    </Screen>
  );
}

function PurchaseHistory({ business }: { business: string }) {
  const router = useRouter();
  const q = useQuery({
    queryKey: ['report-purchases', business],
    queryFn: ({ signal }) => applinkApi.reports(business, signal),
  });
  return <QueryBoundary q={q}>{(items) => (
    <Card style={{ gap: 10 }}>
      <T>Open a saved evaluation from Orders to buy a report.</T>
      {items.map((item) => (
        <Button key={item.charge_id} variant="outline"
          label={new Date(item.evaluated_at).toLocaleString() + ' · ' + statusText[item.state]}
          onPress={() => router.push({ pathname: '/plan/pay', params: { evaluationId: item.evaluation_id } })} />
      ))}
    </Card>
  )}</QueryBoundary>;
}

const statusText = {
  PENDING_OTP: 'Payment code sent',
  SUBMITTED: 'Awaiting carrier settlement',
  UNKNOWN: 'Payment outcome unknown',
  FAILED: 'Payment attempt closed',
  PAID: 'Paid',
} as const;

function RevisionPurchase({ business, evaluation }: { business: string; evaluation: string }) {
  const queryKey = ['report-purchase', business, evaluation];
  const q = useQuery({
    queryKey,
    queryFn: ({ signal }) => applinkApi.report(business, evaluation, signal),
    refetchInterval: ({ state }) => {
      const charge = state.data?.charge;
      return charge && ['UNKNOWN', 'SUBMITTED', 'FAILED'].includes(charge.state) ? 3000 : false;
    },
  });
  return <QueryBoundary q={q}>{(view) => (
    <PurchaseForm business={business} evaluation={evaluation} view={view} />
  )}</QueryBoundary>;
}

function PurchaseForm({ business, evaluation, view }: {
  business: string;
  evaluation: string;
  view: ReportPurchase;
}) {
  const owner = useRole() === 'owner';
  const qc = useQueryClient();
  const [consent, setConsent] = useState<string | null>(null);
  const [otp, setOtp] = useState('');
  const startKey = useRef<{ input: string; key: string } | null>(null);
  const verifyKey = useRef<{ input: string; key: string } | null>(null);
  const { charge, quote } = view;
  const refresh = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ['report-purchase', business, evaluation] }),
      qc.invalidateQueries({ queryKey: ['report-purchases', business] }),
    ]);
  };
  const start = useMutation({
    mutationFn: () => {
      if (!quote || consent !== quote.consent_version) throw new Error('Purchase consent is required.');
      if (startKey.current?.input !== quote.consent_version) {
        startKey.current = { input: quote.consent_version, key: newIdempotencyKey() };
      }
      return applinkApi.startCharge(business, evaluation, quote, startKey.current.key);
    },
    onSettled: refresh,
  });
  const verify = useMutation({
    gcTime: 0,
    mutationFn: () => {
      if (!charge) throw new Error('Payment attempt unavailable.');
      const input = charge.charge_id + ':' + otp;
      if (verifyKey.current?.input !== input) verifyKey.current = { input, key: newIdempotencyKey() };
      return applinkApi.confirmCharge(business, charge.charge_id, otp, verifyKey.current.key);
    },
    onSuccess: () => { setOtp(''); verifyKey.current = null; },
    onError: (error) => {
      if (error instanceof ApiError && error.code === 'INVALID_OTP') {
        setOtp('');
        verifyKey.current = null;
      }
    },
    onSettled: refresh,
  });
  const download = useMutation({
    mutationFn: async () => {
      const pdf = await applinkApi.reportPdf(business, evaluation);
      await saveReportPdf(evaluation, pdf);
    },
  });
  const error = download.error ?? verify.error ?? start.error;
  return (
    <Card style={{ gap: 12 }}>
      <T>Test carrier billing · No real money moves.</T>
      {charge && (!quote || charge.state !== 'FAILED') ? (
        <>
          <Banner tone={charge.state === 'PAID' ? 'good' : 'soft'}>
            {statusText[charge.state] + ' · BDT ' + charge.amount_bdt}
          </Banner>
          {charge.state === 'UNKNOWN' ? <T>This purchase is saved for reconciliation. Check back for the carrier outcome.</T> : null}
          {charge.state === 'PENDING_OTP' && owner ? (
            <>
              <Field label="Payment code" value={otp} onChangeText={(value) => setOtp(value.replace(/[^0-9]/g, ''))}
                keyboardType="number-pad" secureTextEntry maxLength={10} />
              <Button label="Submit payment code" busy={verify.isPending} disabled={otp.length < 4}
                onPress={() => { if (!verify.isPending) verify.mutate(); }} />
            </>
          ) : null}
          {charge.state === 'PAID' && download.isError ? <T>Paid · PDF pending. Retry this download.</T> : null}
          {charge.state === 'PAID' ? (
            <Button label={download.isError ? 'Retry PDF download' : 'Download PDF'} busy={download.isPending}
              onPress={() => { if (!download.isPending) download.mutate(); }} />
          ) : (
            <Button label="Refresh purchase" variant="outline" onPress={() => void refresh()} />
          )}
        </>
      ) : quote && owner ? (
        <>
          <T>{'One PDF for this evaluation revision · BDT ' + quote.amount_bdt + ' once'}</T>
          <CheckboxCard checked={consent === quote.consent_version}
            onPress={() => setConsent(consent === quote.consent_version ? null : quote.consent_version)}
            title={'I authorize this one-off test payment from ' + quote.msisdn_display + '.'} />
          <Button label="Send payment code" busy={start.isPending}
            disabled={consent !== quote.consent_version}
            onPress={() => { if (!start.isPending) start.mutate(); }} />
        </>
      ) : (
        <Banner tone="soft">An owner with an active Pro plan and verified billing number can buy a report when test billing is available.</Banner>
      )}
      {error ? <Banner tone="bad">{error instanceof ApiError ? error.message : 'The request did not complete. Refresh or try again.'}</Banner> : null}
    </Card>
  );
}
