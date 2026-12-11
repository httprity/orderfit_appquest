import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

import { featureAvailability, isFeatureAvailable } from '../src/lib/api/availability.ts';

const live = featureAvailability('live');
const mock = featureAvailability('mock');

// Live mode can read the mounted Applink plan; the API response gates carrier writes.
for (const feature of ['orders', 'customers', 'cashSettings', 'orderReview', 'orderEvaluation', 'orderAcceptance', 'bundleApproval', 'applinkPlan']) {
  assert.equal(live[feature], true, `live should support ${feature}`);
  assert.equal(isFeatureAvailable(feature, 'live'), true, `isFeatureAvailable(${feature}, live)`);
}

for (const feature of [
  'documentExtraction',
  'orderFitting',
  'advancePolicy',
  'buyerReplies',
  'messageThreads',
  'overview',
  'cashFlow',
  'cashEvents',
  'payees',
  'offers',
  'members',
  'audit',
  'notifications',
  'consultations',
  'reportPurchase',
  'designShowcase',
]) {
  assert.equal(live[feature], false, `live should mark ${feature} unavailable`);
  assert.equal(isFeatureAvailable(feature, 'live'), false, `isFeatureAvailable(${feature}, live)`);
}

for (const feature of [
  'orderFitting',
  'advancePolicy',
  'buyerReplies',
  'messageThreads',
  'overview',
  'cashFlow',
  'cashEvents',
  'payees',
  'offers',
  'members',
  'audit',
  'notifications',
  'applinkPlan',
  'consultations',
  'reportPurchase',
  'designShowcase',
]) {
  assert.equal(mock[feature], true, `mock should keep ${feature} enabled`);
}
assert.equal(mock.documentExtraction, false, 'documentExtraction is not in mobile');

// Verify unmigrated screens guard on availability/dataMode rather than calling unmounted endpoints in live mode.
const appDir = path.resolve(import.meta.dirname, '../src/app/(app)');
const mustGate = [
  '(tabs)/cash.tsx',
  '(tabs)/index.tsx',
  'more/messages.tsx',
  'more/[kind].tsx',
  'deals/[id]/thread.tsx',
];

for (const rel of mustGate) {
  const src = fs.readFileSync(path.join(appDir, rel), 'utf8');
  assert.ok(
    src.includes('isFeatureAvailable') || src.includes("config.dataMode === 'mock'") || src.includes("config.dataMode !== 'mock'"),
    `${rel} must gate unavailable release features on dataMode/availability`,
  );
}

console.log('Release feature availability and mock/live gating checks passed.');
