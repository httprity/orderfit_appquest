import { ConsultButton } from './ConsultButton';
import {useSectorProfile} from '@/lib/api/business-sector';
import { sectors } from '@/lib/sectors';
import { useState } from 'react';
import { View } from 'react-native';

import { ResultChart } from '@/components/CashResult';
import { Banner, Button, Card, Field, Pill, SummaryRow, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { ApiError } from '@/lib/api/client';
import { useOrderWhatIf } from '@/lib/api/hooks';
import type { MobileWhatIfProvenance, MobileWhatIfResponse } from '@/lib/api/orderfit';
import { formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

interface WhatIfPreviewProps {
  orderId: string;
  orderRef: string;
  snapshotId: string;
  inputVersion: number;
  financialRevision: number;
  currency: string;
  writable: boolean;
  stale: boolean;
  onRefresh: () => void;
}

function ProvenancePill({ provenance }: { provenance: MobileWhatIfProvenance }) {
  const { t } = usePrefs();
  if (provenance === 'live') return <Pill tone="good">{t('whatIfAiLive')}</Pill>;
  if (provenance === 'recorded') return <Pill tone="neutral">{t('whatIfAiRecorded')}</Pill>;
  if (provenance === 'template') return <Pill tone="warn">{t('whatIfTemplateBadge')}</Pill>;
  return <Pill tone="neutral">{t('whatIfMockBadge')}</Pill>;
}

function WhatIfResultView({
  result,
  currency,
}: {
  result: MobileWhatIfResponse;
  currency: string;
}) {
  const { t, colors } = usePrefs();
  const baseSeries = result.updated?.focus_series?.base ?? [];
  const baseScenario = result.updated?.as_is.scenarios.find((s) => s.scenario === 'base');
  const otherWarnings = result.warnings.filter((w) => w.code !== 'AI_FALLBACK');

  return (
    <View style={{ gap: 10 }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
        <ProvenancePill provenance={result.provenance} />
        {result.language.model ? (
          <T style={{ color: colors.muted, fontSize: 12 }}>{result.language.model}</T>
        ) : null}
      </View>

      {result.language.fallback_code ? (
        <Banner tone="soft">
          {t('whatIfFallbackNote').replace('{code}', result.language.fallback_code)}
        </Banner>
      ) : null}

      {result.status === 'needs_clarification' ? (
        <Banner tone="warn">
          {t('whatIfClarifyTitle')}
          {result.clarification ? `: ${result.clarification}` : ''}
        </Banner>
      ) : null}

      {result.status === 'unsupported' ? (
        <Banner tone="soft">
          {t('whatIfUnsupportedTitle')}
          {result.clarification ?? result.unsupported_reason
            ? `: ${result.clarification ?? result.unsupported_reason}`
            : ''}
        </Banner>
      ) : null}

      {result.status === 'rejected' || result.status === 'failed' ? (
        <Banner tone="bad">
          {t('whatIfFailedTitle')}
          {result.error?.message ? `: ${result.error.message}` : ''}
        </Banner>
      ) : null}

      {result.interpretation.length > 0 ? (
        <View style={{ gap: 4 }}>
          <T style={{ fontFamily: fonts.textSemi, color: colors.accentInk, fontSize: 13 }}>
            {t('whatIfChecked')}
          </T>
          {result.interpretation.map((item, idx) => (
            <T key={`${idx}-${item}`} style={{ color: colors.ink, fontSize: 13 }}>
              • {item}
            </T>
          ))}
        </View>
      ) : null}

      {result.applied_changes.length > 0 ? (
        <View style={{ gap: 6 }}>
          <T style={{ fontFamily: fonts.textSemi, color: colors.accentInk, fontSize: 13 }}>
            {t('whatIfAppliedChanges')}
          </T>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
            {result.applied_changes.map((c, idx) => (
              <Pill key={`${c.kind}-${idx}`} tone="neutral">
                {c.description}
              </Pill>
            ))}
          </View>
        </View>
      ) : null}

      {result.status === 'completed' && result.short_summary ? (
        <T style={{ fontFamily: fonts.textSemi, color: colors.ink, fontSize: 14 }}>
          {result.short_summary}
        </T>
      ) : null}

      {result.comparison ? (
        <Card style={{ padding: 0, overflow: 'hidden' }}>
          <View style={{ paddingHorizontal: 14, paddingVertical: 10, borderBottomWidth: 1, borderColor: colors.line }}>
            <T style={{ fontFamily: fonts.textSemi, color: colors.accentInk }}>{t('whatIfComparison')}</T>
          </View>
          <SummaryRow
            label={t('whatIfBefore')}
            value={`${result.comparison.original_risk_level} · ${result.comparison.original_decision}`}
          />
          <SummaryRow
            label={t('whatIfAfter')}
            value={`${result.comparison.updated_risk_level} · ${result.comparison.updated_decision}`}
          />
          <SummaryRow
            label={t('whatIfProfit')}
            value={`${formatMoney(result.comparison.original_profit_minor, currency)} → ${formatMoney(result.comparison.updated_profit_minor, currency)}`}
          />
          {result.comparison.scenarios.map((sc, idx) => (
            <SummaryRow
              key={sc.scenario}
              label={`${sc.scenario} (${sc.updated_hard_feasible ? t('safe') : t('unsafe')})`}
              value={`${formatMoney(sc.original_lowest_balance_minor, currency)} → ${formatMoney(sc.updated_lowest_balance_minor, currency)}`}
              last={idx === result.comparison!.scenarios.length - 1}
            />
          ))}
        </Card>
      ) : null}

      {result.status === 'completed' && baseSeries.length > 0 && baseScenario ? (
        <ResultChart
          points={baseSeries}
          firstBreach={baseScenario.first_breach_date}
          minimum={baseScenario.lowest_balance_minor}
          unsafe={!baseScenario.hard_feasible}
          currency={currency}
          markers={[]}
        />
      ) : null}

      {result.explanation.map((line, idx) => (
        <T key={`${idx}-${line}`} style={{ color: colors.muted, fontSize: 13 }}>
          {line}
        </T>
      ))}

      {otherWarnings.map((w, idx) => (
        <Banner key={`${w.code}-${idx}`} tone="warn">
          {w.message}
        </Banner>
      ))}

      {result.status === 'completed' ? (
        <Banner tone="soft">{t('whatIfAdoptHint')}</Banner>
      ) : null}
    </View>
  );
}

export function WhatIfPreview({
  orderId,
  orderRef,
  snapshotId,
  inputVersion,
  financialRevision,
  currency,
  writable,
  stale,
  onRefresh,
}: WhatIfPreviewProps) {
  const { t, colors } = usePrefs();
  const profile = useSectorProfile();
  const sector = profile.data && sectors[profile.data.sector];
  const whatIf = useOrderWhatIf(orderId);
  const [question, setQuestion] = useState('');

  const isStaleConflict = whatIf.error instanceof ApiError && whatIf.error.status === 409;
  const canSubmit = writable && !stale && question.trim().length > 0 && !whatIf.isPending;

  return (
    <Card style={{ gap: 10 }}>
      <T style={{ fontFamily: fonts.textBold, color: colors.accentInk, fontSize: 16 }}>
        {t('whatIfTitle')}
      </T>
      <T style={{ color: colors.muted, fontSize: 12, lineHeight: 17 }}>
        {t('whatIfPrivacyNotice')}
      </T>

      {sector && <T>{sector.label} scenarios · choose an example and edit the value.</T>}
      <View style={{flexDirection:'row', flexWrap:'wrap', gap:6}}>
        {sector?.examples.map(q => <Button key={q} variant="outline" label={q} disabled={!writable || whatIf.isPending} onPress={()=>setQuestion(q)} />)}
      </View>
      <Field
        label={t('whatIfQuestionLabel')}
        placeholder={t('whatIfPlaceholder')}
        value={question}
        onChangeText={setQuestion}
        editable={writable && !whatIf.isPending}
      />

      {isStaleConflict || stale ? (
        <View style={{ gap: 8 }}>
          <Banner tone="warn">{t('whatIfRefresh')}</Banner>
          <Button label={t('whatIfRefreshBtn')} variant="outline" onPress={onRefresh} />
        </View>
      ) : whatIf.error ? (
        <Banner tone="bad">{t('errorGeneric')}</Banner>
      ) : null}

      <Button
        label={t('whatIfRun')}
        busy={whatIf.isPending}
        disabled={!canSubmit}
        onPress={() =>
          whatIf.mutate({
            question: question.trim(),
            snapshot_id: snapshotId,
            expected_input_version: inputVersion,
            expected_financial_revision: financialRevision,
          })
        }
      />

      {whatIf.data?.status === 'completed' && whatIf.data.comparison && <ConsultButton snapshot={[
        'What-If · '+orderRef, whatIf.variables?.question, whatIf.data.short_summary,
        whatIf.data.comparison.updated_decision, 'Projected profit · '+formatMoney(whatIf.data.comparison.updated_profit_minor,currency),
      ].filter(Boolean).join('\n')} />}
      {whatIf.data ? <WhatIfResultView result={whatIf.data} currency={currency} /> : null}
    </Card>
  );
}
